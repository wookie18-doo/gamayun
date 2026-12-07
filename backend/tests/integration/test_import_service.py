import io
import uuid
from typing import Any

import pytest
from PIL import Image
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config.settings import settings
from app.dal.book_query import BookQuery
from app.dal.exercise_query import ExerciseQuery
from app.db.sql.models.book import Book
from app.db.sql.models.enums import (
    BookStatus,
    ExerciseOrigin,
    ExerciseStatus,
    PageKind,
)
from app.db.sql.models.exercise import Exercise
from app.libs.documents.errors import PdfRenderError
from app.libs.llm.errors import LLMError
from app.services.actor import Actor
from app.services.after_commit import run_after_commit
from app.services.content.extraction import (
    ExtractedAnswer,
    ExtractedExercise,
    FigureBox,
    PageExtraction,
    SolveResult,
)
from app.services.content.import_service import ImportService
from app.services.errors import PermissionDenied
from tests.fakes import FakeJobDispatcher, FakeLLM, FakePdfRenderer, FakeStorage
from tests.integration.content_factories import PDF_BYTES, make_book, make_png
from tests.integration.family_factories import FamilyFixture, actor_for, make_family

_SYSTEM = Actor.system()
_PAGE_PURPOSE = "content.import_page"
_SOLVE_PURPOSE = "content.solve_check"


class _BrokenRenderer:
    async def render(self, pdf_bytes: bytes, dpi: int = 200) -> list[bytes]:
        raise PdfRenderError("broken")


class _Env:
    """An import service with its fakes and a book to import."""

    def __init__(
        self,
        session: AsyncSession,
        llm: FakeLLM,
        renderer: Any,
        book: Book,
        fam: FamilyFixture,
    ) -> None:
        self.session = session
        self.llm = llm
        self.storage = FakeStorage()
        self.jobs = FakeJobDispatcher()
        self.book = book
        self.fam = fam
        self.service = ImportService(
            session, self.storage, llm, renderer=renderer, jobs=self.jobs
        )

    async def pages(self) -> list[Any]:
        return await BookQuery(self.session).pages.list_by_book(self.book.id)

    async def exercises(self) -> list[Exercise]:
        return await ExerciseQuery(self.session).list_book_exercises(
            self.book.id, self.book.family_id
        )

    async def by_number(self) -> dict[str | None, Exercise]:
        return {e.number_in_book: e for e in await self.exercises()}

    async def solve_jobs(self) -> list[uuid.UUID]:
        """Deliver after-commit jobs and return the queued solve targets."""
        await run_after_commit(self.session)
        return [
            uuid.UUID(args[0])
            for name, args, _ in self.jobs.calls
            if name == "content.solve_exercise"
        ]

    async def start(self) -> list[Any]:
        """Run import_book, deliver the page jobs and return the pages."""
        await self.service.import_book(_SYSTEM, self.book.id)
        await run_after_commit(self.session)
        return await self.pages()


async def _env(
    session: AsyncSession,
    *,
    llm: FakeLLM | None = None,
    renderer: Any = None,
    data: bytes = PDF_BYTES,
    key: str = "source.pdf",
) -> _Env:
    fam = await make_family(session)
    book = await make_book(
        session, fam.family.id, fam.parent.id, file_key=f"books/x/{key}"
    )
    env = _Env(
        session,
        llm or FakeLLM(),
        renderer or FakePdfRenderer([make_png(), make_png()]),
        book,
        fam,
    )
    await env.storage.put(book.file_key, data, "application/octet-stream")
    return env


def _exercises_page() -> PageExtraction:
    return PageExtraction(
        page_kind=PageKind.EXERCISES,
        markdown_text="# Tasks",
        exercises=[
            ExtractedExercise(
                number_in_book="1",
                text="Anna had 2 apples and got 2 more.",
                figure=FigureBox(x0=0, y0=0, x1=0.5, y1=0.5),
                task_type_code="numeric",
                topic_code="word_problems",
                level=2,
            ),
            ExtractedExercise(
                number_in_book="2", text="3 + 4", task_type_code="expression"
            ),
            ExtractedExercise(
                number_in_book="3", text="Third task", task_type_code="numeric"
            ),
            ExtractedExercise(
                number_in_book="4", text="Cut the grid", task_type_code="partition"
            ),
            ExtractedExercise(
                number_in_book="5", text="Unknown kind", task_type_code="nonsense"
            ),
        ],
    )


def _answers_page() -> PageExtraction:
    return PageExtraction(
        page_kind=PageKind.ANSWERS,
        markdown_text="raw answers",
        answers=[
            ExtractedAnswer(number="1", text="4"),
            ExtractedAnswer(number="2.", text="7"),
        ],
    )


def _solve_both(answer: str) -> Any:
    def handler(call: dict[str, Any]) -> SolveResult:
        return SolveResult(answer=answer, solution=f"solved to {answer}")

    return handler


async def test_import_book_renders_pages_and_dispatches_after_commit(
    dbsession: AsyncSession,
) -> None:
    """A PDF becomes pages with images; page jobs wait for the commit."""
    env = await _env(dbsession)

    await env.service.import_book(_SYSTEM, env.book.id)

    pages = await env.pages()
    assert [p.page_no for p in pages] == [1, 2]
    assert all(p.kind is None for p in pages)
    assert env.book.status == BookStatus.IMPORTING
    assert env.book.pages_count == 2
    assert await env.storage.exists(pages[0].image_key)
    assert env.storage.content_types[pages[0].image_key] == "image/png"
    assert env.service.renderer.calls[0][0] == PDF_BYTES  # type: ignore[attr-defined]
    assert env.jobs.calls == []

    await run_after_commit(dbsession)

    assert env.jobs.calls == [("content.import_page", (str(p.id),), {}) for p in pages]


async def test_import_book_is_idempotent(dbsession: AsyncSession) -> None:
    """A repeated job adds no pages and re-queues only the pending ones."""
    env = await _env(dbsession)
    pages = await env.start()

    await env.service.import_book(_SYSTEM, env.book.id)
    await run_after_commit(dbsession)

    assert [p.id for p in await env.pages()] == [p.id for p in pages]
    expected = [("content.import_page", (str(p.id),), {}) for p in pages]
    assert env.jobs.calls == expected + expected


async def test_image_upload_is_a_single_page(dbsession: AsyncSession) -> None:
    """A PNG or JPEG upload skips the PDF renderer and gives one page."""
    jpeg = io.BytesIO()
    Image.new("RGB", (20, 10), "white").save(jpeg, format="JPEG")
    for data in (make_png(30, 20), jpeg.getvalue()):
        env = await _env(dbsession, data=data, key="source.img")

        pages = await env.start()

        assert len(pages) == 1
        assert env.service.renderer.calls == []  # type: ignore[attr-defined]
        stored = await env.storage.get(pages[0].image_key)
        assert stored.startswith(b"\x89PNG")


@pytest.mark.parametrize("failure", ["render", "garbage", "missing"])
async def test_unreadable_file_fails_the_book(
    dbsession: AsyncSession, failure: str
) -> None:
    """A file that cannot be turned into pages marks the book failed."""
    env = await _env(
        dbsession,
        renderer=_BrokenRenderer() if failure == "render" else None,
        data=b"garbage" if failure == "garbage" else PDF_BYTES,
    )
    if failure == "missing":
        await env.storage.delete(env.book.file_key)

    await env.start()

    assert env.book.status == BookStatus.FAILED
    assert await env.pages() == []
    assert env.jobs.calls == []


async def test_only_the_system_may_import(dbsession: AsyncSession) -> None:
    """Users cannot run the import methods."""
    env = await _env(dbsession)
    user = actor_for(env.fam.owner)

    with pytest.raises(PermissionDenied):
        await env.service.import_book(user, env.book.id)
    with pytest.raises(PermissionDenied):
        await env.service.extract_page(user, env.book.id)


async def test_extract_page_creates_candidates_with_book_refs(
    dbsession: AsyncSession,
) -> None:
    """Tasks become candidates of the book's family with page references."""
    llm = FakeLLM({_PAGE_PURPOSE: [_exercises_page()]})
    env = await _env(dbsession, llm=llm)
    page, _ = await env.start()

    await env.service.extract_page(_SYSTEM, page.id)

    assert page.kind == PageKind.EXERCISES
    assert page.text == "# Tasks"
    exercises = await env.by_number()
    assert set(exercises) == {"1", "2", "3"}
    first = exercises["1"]
    assert first.family_id == env.book.family_id
    assert (first.book_id, first.book_page_id) == (env.book.id, page.id)
    assert first.status == ExerciseStatus.CANDIDATE
    assert first.origin == ExerciseOrigin.BOOK
    assert first.body == {"question": "Anna had 2 apples and got 2 more."}
    assert first.level == 2
    assert (first.grade, first.language) == (env.book.grade, env.book.language)
    assert exercises["2"].body == {"expression": "3 + 4"}
    assert all(e.answer is None for e in exercises.values())
    assert env.book.status == BookStatus.IMPORTING
    call = llm.calls[0]
    assert call["purpose"] == _PAGE_PURPOSE
    assert call["model"] == settings.llm_model_check
    assert call["family_id"] == env.book.family_id
    assert call["ref_id"] == page.id
    assert call["images"] == [await env.storage.get(page.image_key)]
    assert "numeric" in call["system"]
    assert "word_problems" in call["system"]


async def test_figure_is_cropped_into_exercise_media(
    dbsession: AsyncSession,
) -> None:
    """The figure box is cut from the page and stored as media."""
    llm = FakeLLM({_PAGE_PURPOSE: [_exercises_page()]})
    env = await _env(dbsession, llm=llm)
    page, _ = await env.start()

    await env.service.extract_page(_SYSTEM, page.id)

    exercises = await env.by_number()
    media = await ExerciseQuery(dbsession).media.list_by_exercises(
        [e.id for e in exercises.values()]
    )
    assert [m.exercise_id for m in media] == [exercises["1"].id]
    assert media[0].mime == "image/png"
    cropped = Image.open(io.BytesIO(await env.storage.get(media[0].storage_key)))
    assert cropped.size == (50, 50)


async def test_answers_are_matched_by_number_and_solves_are_queued(
    dbsession: AsyncSession,
) -> None:
    """Answers fill tasks 1 and 2; task 3 gets a solve job after commit."""
    llm = FakeLLM({_PAGE_PURPOSE: [_exercises_page(), _answers_page()]})
    env = await _env(dbsession, llm=llm)
    page1, page2 = await env.start()

    await env.service.extract_page(_SYSTEM, page1.id)
    await env.service.extract_page(_SYSTEM, page2.id)

    assert page2.kind == PageKind.ANSWERS
    assert page2.text == "- **1**: 4\n- **2.**: 7"
    exercises = await env.by_number()
    assert exercises["1"].answer == {"value": "4"}
    assert exercises["2"].answer == {"value": "7"}
    assert exercises["3"].answer is None
    assert [c for c in llm.calls if c["purpose"] == _SOLVE_PURPOSE] == []
    assert not any(n == "content.solve_exercise" for n, _, _ in env.jobs.calls)
    assert await env.solve_jobs() == [exercises["3"].id]
    assert env.book.status == BookStatus.IMPORTING


async def test_solve_exercise_stores_agreed_answer(
    dbsession: AsyncSession,
) -> None:
    """Two independent solutions with the same answer are stored."""
    llm = FakeLLM(
        {_PAGE_PURPOSE: [_exercises_page(), _answers_page()]},
        handler=_solve_both("9"),
    )
    env = await _env(dbsession, llm=llm)
    page1, page2 = await env.start()
    await env.service.extract_page(_SYSTEM, page1.id)
    await env.service.extract_page(_SYSTEM, page2.id)
    [target] = await env.solve_jobs()

    await env.service.solve_exercise(_SYSTEM, target)

    third = (await env.by_number())["3"]
    assert third.answer == {"value": "9"}
    assert third.solution == "solved to 9"
    solves = [c for c in llm.calls if c["purpose"] == _SOLVE_PURPOSE]
    assert {c["model"] for c in solves} == {
        settings.llm_model_check,
        settings.llm_model_generate,
    }
    assert all("Third task" in c["system"] for c in solves)
    assert {c["ref_id"] for c in solves} == {target}
    page_image = await env.storage.get(page1.image_key)
    assert all(c["images"] == [page_image] for c in solves)


async def test_solve_exercise_sends_the_figure_when_there_is_one(
    dbsession: AsyncSession,
) -> None:
    """The cropped figure, not the page, goes to the solving calls."""
    llm = FakeLLM({_PAGE_PURPOSE: [_exercises_page()]}, handler=_solve_both("4"))
    env = await _env(dbsession, llm=llm, renderer=FakePdfRenderer([make_png()]))
    [page] = await env.start()
    await env.service.extract_page(_SYSTEM, page.id)
    first = (await env.by_number())["1"]
    media = await ExerciseQuery(dbsession).media.list_by_exercises([first.id])

    await env.service.solve_exercise(_SYSTEM, first.id)

    figure = await env.storage.get(media[0].storage_key)
    solves = [c for c in llm.calls if c["purpose"] == _SOLVE_PURPOSE]
    assert len(solves) == 2
    assert all(c["images"] == [figure] for c in solves)
    assert first.answer == {"value": "4"}


async def test_answers_page_may_be_extracted_before_exercises(
    dbsession: AsyncSession,
) -> None:
    """The order the pages finish in does not matter for matching."""
    llm = FakeLLM({_PAGE_PURPOSE: [_answers_page(), _exercises_page()]})
    env = await _env(dbsession, llm=llm)
    page1, page2 = await env.start()

    await env.service.extract_page(_SYSTEM, page2.id)
    assert await env.exercises() == []
    await env.service.extract_page(_SYSTEM, page1.id)

    exercises = await env.by_number()
    assert exercises["1"].answer == {"value": "4"}
    assert exercises["2"].answer == {"value": "7"}


async def _solved_third(dbsession: AsyncSession, llm: FakeLLM) -> tuple[_Env, Exercise]:
    env = await _env(dbsession, llm=llm)
    page1, page2 = await env.start()
    await env.service.extract_page(_SYSTEM, page1.id)
    await env.service.extract_page(_SYSTEM, page2.id)
    [target] = await env.solve_jobs()
    await env.service.solve_exercise(_SYSTEM, target)
    return env, (await env.by_number())["3"]


async def test_disagreeing_solutions_flag_the_exercise(
    dbsession: AsyncSession,
) -> None:
    """Two different solutions leave the card marked as without an answer."""

    def handler(call: dict[str, Any]) -> SolveResult:
        same = call["model"] == settings.llm_model_check
        return SolveResult(answer="9" if same else "10")

    llm = FakeLLM(
        {_PAGE_PURPOSE: [_exercises_page(), _answers_page()]}, handler=handler
    )

    env, third = await _solved_third(dbsession, llm)

    assert third.answer == {"needs_answer": True}
    assert third.solution is None
    assert (await env.by_number())["1"].answer == {"value": "4"}


async def test_failed_solving_call_flags_the_exercise(
    dbsession: AsyncSession,
) -> None:
    """A failing solving call flags the card."""
    llm = FakeLLM(
        {
            _PAGE_PURPOSE: [_exercises_page(), _answers_page()],
            _SOLVE_PURPOSE: [LLMError("down"), SolveResult(answer="9")],
        }
    )

    _, third = await _solved_third(dbsession, llm)

    assert third.answer == {"needs_answer": True}


async def test_unparsable_solutions_flag_the_exercise(
    dbsession: AsyncSession,
) -> None:
    """Two equal answers that are no number still flag the card."""
    llm = FakeLLM(
        {_PAGE_PURPOSE: [_exercises_page(), _answers_page()]},
        handler=_solve_both("many"),
    )

    _, third = await _solved_third(dbsession, llm)

    assert third.answer == {"needs_answer": True}


async def test_solve_exercise_is_idempotent(dbsession: AsyncSession) -> None:
    """A solved or already answered exercise causes no further model calls."""
    llm = FakeLLM(
        {_PAGE_PURPOSE: [_exercises_page(), _answers_page()]},
        handler=_solve_both("9"),
    )
    env, third = await _solved_third(dbsession, llm)
    calls = len(llm.calls)
    answered = (await env.by_number())["1"]

    await env.service.solve_exercise(_SYSTEM, third.id)
    await env.service.solve_exercise(_SYSTEM, answered.id)
    await env.service.solve_exercise(_SYSTEM, uuid.uuid4())

    assert len(llm.calls) == calls
    assert third.answer == {"value": "9"}
    with pytest.raises(PermissionDenied):
        await env.service.solve_exercise(actor_for(env.fam.owner), third.id)


async def test_import_book_requeues_pending_pages_of_importing_book(
    dbsession: AsyncSession,
) -> None:
    """A repeated import job re-dispatches only the pages still pending."""
    theory = PageExtraction(page_kind=PageKind.THEORY, markdown_text="Rules")
    env = await _env(dbsession, llm=FakeLLM({_PAGE_PURPOSE: [theory]}))
    page1, page2 = await env.start()
    await env.service.extract_page(_SYSTEM, page1.id)

    await env.service.import_book(_SYSTEM, env.book.id)
    await run_after_commit(dbsession)

    assert len(await env.pages()) == 2
    assert env.jobs.calls[2:] == [("content.import_page", (str(page2.id),), {})]


async def test_missing_book_or_page_is_ignored(dbsession: AsyncSession) -> None:
    """Jobs for rows that no longer exist return quietly."""
    env = await _env(dbsession)

    await env.service.import_book(_SYSTEM, uuid.uuid4())
    await env.service.extract_page(_SYSTEM, uuid.uuid4())

    assert env.llm.calls == []


async def test_extract_page_is_idempotent(dbsession: AsyncSession) -> None:
    """Running a finished page again adds nothing and calls no model."""
    llm = FakeLLM(
        {_PAGE_PURPOSE: [_exercises_page(), _answers_page()]},
        handler=_solve_both("9"),
    )
    env = await _env(dbsession, llm=llm)
    page1, page2 = await env.start()
    await env.service.extract_page(_SYSTEM, page1.id)
    await env.service.extract_page(_SYSTEM, page2.id)
    calls = len(llm.calls)
    before = {e.id for e in await env.exercises()}

    await env.service.extract_page(_SYSTEM, page1.id)
    await env.service.extract_page(_SYSTEM, page2.id)

    assert len(llm.calls) == calls
    assert {e.id for e in await env.exercises()} == before


async def test_book_without_candidates_becomes_ready(
    dbsession: AsyncSession,
) -> None:
    """When the last page is done and nothing needs review the book is ready."""
    theory = PageExtraction(page_kind=PageKind.THEORY, markdown_text="Rules")
    llm = FakeLLM({_PAGE_PURPOSE: [theory, theory]})
    env = await _env(dbsession, llm=llm)
    page1, page2 = await env.start()

    await env.service.extract_page(_SYSTEM, page1.id)
    assert env.book.status == BookStatus.IMPORTING
    await env.service.extract_page(_SYSTEM, page2.id)

    assert env.book.status == BookStatus.READY
    assert page2.text == "Rules"


async def test_extract_page_ignores_books_that_are_not_importing(
    dbsession: AsyncSession,
) -> None:
    """A page of a failed or deleted import is skipped without a model call."""
    llm = FakeLLM()
    env = await _env(dbsession, llm=llm)
    page, _ = await env.start()
    env.book.status = BookStatus.FAILED
    await dbsession.flush()

    await env.service.extract_page(_SYSTEM, page.id)

    assert llm.calls == []
    assert page.kind is None
