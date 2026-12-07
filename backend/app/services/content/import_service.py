import asyncio
import io
import re
import uuid
from functools import partial
from typing import Any

from loguru import logger
from PIL import Image, ImageOps
from pydantic import ValidationError as PydanticValidationError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config.settings import settings
from app.dal.book_query import BookQuery
from app.dal.exercise_query import ExerciseQuery
from app.dal.subject_query import SubjectQuery
from app.db.sql.models.book import Book, BookPage
from app.db.sql.models.enums import (
    BookStatus,
    ExerciseOrigin,
    ExerciseStatus,
    PageKind,
)
from app.db.sql.models.exercise import Exercise
from app.libs.documents.errors import PdfRenderError
from app.libs.documents.protocol import PdfRenderer
from app.libs.jobs.dispatcher import JobDispatcher
from app.libs.llm.errors import LLMError
from app.libs.llm.protocol import LLMClient
from app.libs.storage.errors import StorageError, StorageNotFoundError
from app.libs.storage.protocol import Storage
from app.services.actor import Actor
from app.services.after_commit import register_after_commit
from app.services.content.extraction import (
    ExtractedExercise,
    FigureBox,
    PageExtraction,
    SolveResult,
)
from app.services.content.files import FileKind, detect_file_kind
from app.services.dto.exercise import NEEDS_ANSWER_KEY
from app.services.errors import PermissionDenied
from app.services.subjects.base import SubjectModule
from app.services.subjects.prompts import render_prompt
from app.services.subjects.registry import (
    SubjectDeps,
    SubjectRegistry,
    build_default_registry,
)

_RENDER_DPI = 200
_NUMBER_MAX = 32
_ANSWER_LINE = re.compile(r"^- \*\*(.+?)\*\*: (.*)$", re.MULTILINE)
_UNKNOWN_SUBJECT_NOTE = "no subject module, page text only"


class ImportService:
    """
    Turns an uploaded book into pages and candidate exercises.

    Runs as the system actor from background tasks. A book goes
    ``uploaded`` -> ``importing`` (pages are extracted, then reviewed by a
    parent) -> ``ready`` (see ``BookQuery.settle_ready``) or ``failed`` when
    the file cannot be rendered. A page with ``kind IS NULL`` is not
    extracted yet; that is what makes every step idempotent.
    """

    def __init__(
        self,
        session: AsyncSession,
        storage: Storage,
        llm: LLMClient,
        *,
        renderer: PdfRenderer,
        jobs: JobDispatcher,
        registry: SubjectRegistry | None = None,
    ) -> None:
        self.session = session
        self.storage = storage
        self.llm = llm
        self.renderer = renderer
        self.jobs = jobs
        self.registry = registry or build_default_registry(SubjectDeps(llm=llm))
        self.books = BookQuery(session)
        self.exercises = ExerciseQuery(session)
        self.catalog = SubjectQuery(session)

    async def import_book(self, actor: Actor, book_id: uuid.UUID) -> None:
        """
        Render the uploaded file to page images and queue page extraction.

        An ``uploaded`` book is rendered and its pages are queued. An
        ``importing`` book gets its still pending pages queued again, which
        recovers lost jobs. Other states, and a missing book, are ignored.
        An unreadable file marks the book ``failed``. Jobs are dispatched
        after commit.

        :param actor: must be the system actor.
        :param book_id: book to import.
        :raises PermissionDenied: if the actor is not the system.
        """
        self._require_system(actor)
        book = await self.books.get_for_update(book_id)
        if book is None:
            logger.warning("import_book: book {} not found", book_id)
            return
        if book.status == BookStatus.IMPORTING:
            pages = [
                p
                for p in await self.books.pages.list_by_book(book.id)
                if p.kind is None
            ]
            self._dispatch_pages(pages)
            return
        if book.status != BookStatus.UPLOADED:
            return
        images = await self._render_pages(book)
        if not images:
            book.status = BookStatus.FAILED
            await self.session.flush()
            return
        pages = [
            await self._ensure_page(book, number, image)
            for number, image in enumerate(images, start=1)
        ]
        book.pages_count = len(pages)
        book.status = BookStatus.IMPORTING
        await self.session.flush()
        self._dispatch_pages(pages)

    async def extract_page(self, actor: Actor, page_id: uuid.UUID) -> None:
        """
        Recognize one page, store its tasks and match answers if it is last.

        Does nothing for a missing page, a page that was already extracted or
        a book that is no longer importing. The read transaction is closed
        before the model call so no DB connection is held while waiting. The
        write phase runs under the book row lock so that concurrent pages see
        each other's results and exactly one of them finalizes the book.
        Exercises that still have no answer get a ``content.solve_exercise``
        job after commit.

        :param actor: must be the system actor.
        :param page_id: page to extract.
        :raises PermissionDenied: if the actor is not the system.
        :raises LLMError: if the vision call fails; the task is retried.
        """
        self._require_system(actor)
        page = await self.books.pages.get(page_id)
        if page is None:
            logger.warning("extract_page: page {} not found", page_id)
            return
        book = await self.books.get(page.book_id)
        if page.kind is not None or book is None:
            return
        if book.status != BookStatus.IMPORTING:
            return
        book_id, family_id, image_key = book.id, book.family_id, page.image_key
        system = await self._import_prompt(book)
        image = await self.storage.get(image_key)
        # a commit, not a rollback: it ends the read transaction and the test
        # session shares an outer transaction that a rollback would discard
        await self.session.commit()
        extraction = await self.llm.complete_json(
            model=settings.llm_model_check,
            system=system,
            user="Extract this page.",
            schema=PageExtraction,
            images=[image],
            purpose="content.import_page",
            family_id=family_id,
            ref_id=page_id,
        )
        locked_book = await self.books.get_for_update(book_id)
        locked_page = await self.books.pages.get_for_update(page_id)
        if locked_book is None or locked_page is None or locked_page.kind is not None:
            return
        locked_page.kind = extraction.page_kind
        locked_page.text = self._page_text(extraction)
        await self.session.flush()
        if extraction.page_kind == PageKind.EXERCISES:
            await self._store_exercises(locked_book, locked_page, image, extraction)
        if await self.books.pages.count_pending(locked_book.id) == 0:
            await self._finalize(locked_book)

    async def solve_exercise(self, actor: Actor, exercise_id: uuid.UUID) -> None:
        """
        Solve a candidate without an answer twice, independently.

        Equal valid answers are stored with the first solution; otherwise the
        card is flagged ``needs_answer``. Does nothing if the exercise is
        gone, is not a candidate or already has an answer. Reads happen in a
        short transaction, the model calls hold no connection, and the result
        is written in a second short transaction under the book lock.

        :param actor: must be the system actor.
        :param exercise_id: exercise to solve.
        :raises PermissionDenied: if the actor is not the system.
        """
        self._require_system(actor)
        exercise = await self.exercises.get(exercise_id)
        if not self._needs_solving(exercise) or exercise is None:
            return
        book = await self.books.get(exercise.book_id) if exercise.book_id else None
        if book is None:
            return
        subject_code = (await self.catalog.subject_codes())[book.subject_id]
        code = (await self.catalog.task_type_codes())[exercise.task_type_id]
        module = self._module(subject_code)
        if module is None:
            return
        system = render_prompt(
            "solve_check.md.j2",
            grade=exercise.grade.value,
            task_type=f"{subject_code}/{code}",
            language=exercise.language.value,
            text=exercise.body.get("question") or exercise.body.get("expression", ""),
        )
        images = await self._solve_images(exercise)
        book_id, family_id = book.id, book.family_id
        await self.session.commit()
        first, second = await asyncio.gather(
            self._solve_once(
                settings.llm_model_check, family_id, exercise_id, system, images
            ),
            self._solve_once(
                settings.llm_model_generate, family_id, exercise_id, system, images
            ),
        )
        outcome = self._agreed(module, code, first, second)
        locked_book = await self.books.get_for_update(book_id)
        locked = await self.exercises.get_for_update(exercise_id)
        if locked_book is None or not self._needs_solving(locked) or locked is None:
            return
        locked.answer, locked.solution = outcome
        await self.session.flush()
        await self.books.settle_ready(locked_book)

    @staticmethod
    def _require_system(actor: Actor) -> None:
        if not actor.is_system:
            raise PermissionDenied("system only")

    async def _render_pages(self, book: Book) -> list[bytes]:
        try:
            data = await self.storage.get(book.file_key)
        except StorageNotFoundError:
            logger.warning("book {} file is missing", book.id)
            return []
        kind = detect_file_kind(data)
        if kind is None:
            logger.warning("book {} has an unsupported file", book.id)
            return []
        try:
            return await self._images_of(kind, data)
        except PdfRenderError, OSError, Image.DecompressionBombError:
            logger.warning("book {} file cannot be rendered", book.id)
            return []

    async def _images_of(self, kind: FileKind, data: bytes) -> list[bytes]:
        if kind.is_pdf:
            return await self.renderer.render(data, dpi=_RENDER_DPI)
        return [await asyncio.to_thread(_to_png, data)]

    async def _ensure_page(self, book: Book, number: int, image: bytes) -> BookPage:
        key = f"books/{book.family_id}/{book.id}/pages/{number}.png"
        await self.storage.put(key, image, "image/png")
        existing = await self.books.pages.get_by_no(book.id, number)
        if existing is not None:
            return existing
        return await self.books.pages.create(
            book_id=book.id, page_no=number, image_key=key
        )

    async def _import_prompt(self, book: Book) -> str:
        subject_code = (await self.catalog.subject_codes())[book.subject_id]
        module = self._module(subject_code)
        topics = await self.catalog.topic_ids(book.subject_id)
        return render_prompt(
            "import_page.md.j2",
            subject=subject_code,
            grade=book.grade.value,
            track=book.track.value,
            language=book.language.value,
            task_types=sorted(module.kinds) if module is not None else [],
            topics=sorted(topics),
        )

    def _dispatch_pages(self, pages: list[BookPage]) -> None:
        for page in pages:
            register_after_commit(
                self.session,
                partial(self.jobs.dispatch, "content.import_page", str(page.id)),
            )

    @staticmethod
    def _needs_solving(exercise: Exercise | None) -> bool:
        return (
            exercise is not None
            and exercise.status == ExerciseStatus.CANDIDATE
            and exercise.answer is None
        )

    async def _solve_images(self, exercise: Exercise) -> list[bytes]:
        media = await self.exercises.media.list_by_exercises([exercise.id])
        keys = [m.storage_key for m in media]
        if not keys and exercise.book_page_id is not None:
            page = await self.books.pages.get(exercise.book_page_id)
            keys = [page.image_key] if page is not None else []
        for key in keys[:1]:
            try:
                return [await self.storage.get(key)]
            except StorageError:
                logger.warning("exercise {}: image {} unreadable", exercise.id, key)
        return []

    def _module(self, subject_code: str) -> SubjectModule | None:
        try:
            return self.registry.get(subject_code)
        except KeyError:
            return None

    @staticmethod
    def _page_text(extraction: PageExtraction) -> str:
        if extraction.page_kind == PageKind.ANSWERS and extraction.answers:
            return "\n".join(
                f"- **{_one_line(a.number).replace('*', '')}**: {_one_line(a.text)}"
                for a in extraction.answers
            )
        return extraction.markdown_text

    async def _store_exercises(
        self,
        book: Book,
        page: BookPage,
        image: bytes,
        extraction: PageExtraction,
    ) -> None:
        subject_code = (await self.catalog.subject_codes())[book.subject_id]
        module = self._module(subject_code)
        if module is None:
            logger.info("book {}: {}", book.id, _UNKNOWN_SUBJECT_NOTE)
            return
        task_types = await self.catalog.task_type_ids(book.subject_id)
        topics = await self.catalog.topic_ids(book.subject_id)
        for item in extraction.exercises:
            body = _build_body(module, item)
            task_type_id = task_types.get(item.task_type_code)
            if body is None or task_type_id is None:
                logger.warning(
                    "book {} page {}: skipped task {!r} of type {!r}",
                    book.id,
                    page.page_no,
                    item.number_in_book,
                    item.task_type_code,
                )
                continue
            exercise = await self.exercises.create(
                family_id=book.family_id,
                book_id=book.id,
                book_page_id=page.id,
                number_in_book=_number(item.number_in_book),
                subject_id=book.subject_id,
                task_type_id=task_type_id,
                topic_id=topics.get(item.topic_code) if item.topic_code else None,
                grade=item.grade or book.grade,
                track=item.track or book.track,
                level=item.level,
                language=item.language or book.language,
                status=ExerciseStatus.CANDIDATE,
                origin=ExerciseOrigin.BOOK,
                body=body,
                answer=None,
                hints=[],
            )
            if item.figure is not None:
                await self._store_figure(book, exercise, image, item.figure)

    async def _store_figure(
        self, book: Book, exercise: Exercise, image: bytes, box: FigureBox
    ) -> None:
        try:
            png = await asyncio.to_thread(_crop_png, image, box)
        except OSError, ValueError:
            logger.warning("book {}: cannot crop a figure", book.id)
            return
        key = f"books/{book.family_id}/{book.id}/figures/{exercise.id}.png"
        await self.storage.put(key, png, "image/png")
        await self.exercises.media.create(
            exercise_id=exercise.id, position=0, storage_key=key, mime="image/png"
        )

    async def _finalize(self, book: Book) -> None:
        subject_code = (await self.catalog.subject_codes())[book.subject_id]
        module = self._module(subject_code)
        if module is not None:
            task_types = await self.catalog.task_type_codes()
            await self._match_answers(book, module, task_types)
            pending = await self.exercises.list_book_exercises(
                book.id, book.family_id, ExerciseStatus.CANDIDATE, without_answer=True
            )
            for exercise in pending:
                register_after_commit(
                    self.session,
                    partial(
                        self.jobs.dispatch, "content.solve_exercise", str(exercise.id)
                    ),
                )
        await self.books.settle_ready(book)

    async def _match_answers(
        self, book: Book, module: SubjectModule, task_types: dict[int, str]
    ) -> None:
        answers: dict[str, str] = {}
        for page in await self.books.pages.list_by_book(book.id, PageKind.ANSWERS):
            for number, text in _ANSWER_LINE.findall(page.text or ""):
                answers.setdefault(_norm_number(number), text)
        pending = await self.exercises.list_book_exercises(
            book.id, book.family_id, ExerciseStatus.CANDIDATE, without_answer=True
        )
        for exercise in pending:
            if exercise.number_in_book is None:
                continue
            text = answers.get(_norm_number(exercise.number_in_book))
            if text is None:
                continue
            payload = _answer_payload(module, task_types[exercise.task_type_id], text)
            if payload is not None:
                exercise.answer = payload
        await self.session.flush()

    @staticmethod
    def _agreed(
        module: SubjectModule,
        code: str,
        first: SolveResult | None,
        second: SolveResult | None,
    ) -> tuple[dict[str, Any], str | None]:
        if first is not None and second is not None:
            payload = _answer_payload(module, code, first.answer)
            other = _answer_payload(module, code, second.answer)
            if (
                payload is not None
                and other is not None
                and _canon(payload) == _canon(other)
            ):
                return payload, first.solution
        return {NEEDS_ANSWER_KEY: True}, None

    async def _solve_once(
        self,
        model: str,
        family_id: uuid.UUID,
        exercise_id: uuid.UUID,
        system: str,
        images: list[bytes],
    ) -> SolveResult | None:
        try:
            return await self.llm.complete_json(
                model=model,
                system=system,
                user="Solve the task.",
                schema=SolveResult,
                images=images,
                purpose="content.solve_check",
                family_id=family_id,
                ref_id=exercise_id,
            )
        except LLMError:
            logger.warning("exercise {}: solving call failed", exercise_id)
            return None


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _number(value: str | None) -> str | None:
    if value is None:
        return None
    return _one_line(value)[:_NUMBER_MAX] or None


def _norm_number(value: str) -> str:
    return "".join(value.split()).rstrip(".)").casefold()


def _canon(payload: dict[str, Any]) -> dict[str, str]:
    return {
        key: str(value).strip().casefold().replace(",", ".")
        for key, value in payload.items()
    }


def _build_body(
    module: SubjectModule, item: ExtractedExercise
) -> dict[str, Any] | None:
    schema = module.kinds.get(item.task_type_code)
    if schema is None:
        return None
    field = "expression" if item.task_type_code == "expression" else "question"
    body = {field: item.text.strip()}
    try:
        schema.model_validate(body)
    except PydanticValidationError:
        return None
    return body


def _answer_payload(
    module: SubjectModule, task_type_code: str, text: str
) -> dict[str, Any] | None:
    schema = getattr(module, "answers", {}).get(task_type_code)
    if schema is None:
        return None
    text = text.strip()
    if task_type_code == "combinatorics":
        raw: dict[str, Any] = {"value": int(text)} if text.isdigit() else {}
    elif task_type_code == "logic":
        raw = {"text": text}
    else:
        raw = {"value": text}
    try:
        return dict(schema.model_validate(raw).model_dump(exclude_none=True))
    except PydanticValidationError:
        return None


def _to_png(data: bytes) -> bytes:
    with Image.open(io.BytesIO(data)) as image:
        upright = ImageOps.exif_transpose(image) or image
        buffer = io.BytesIO()
        upright.convert("RGB").save(buffer, format="PNG")
    return buffer.getvalue()


def _crop_png(data: bytes, box: FigureBox) -> bytes:
    with Image.open(io.BytesIO(data)) as image:
        width, height = image.size
        left, top = int(box.x0 * width), int(box.y0 * height)
        right, bottom = int(box.x1 * width), int(box.y1 * height)
        if right <= left or bottom <= top:
            raise ValueError("empty figure box")
        buffer = io.BytesIO()
        image.crop((left, top, right, bottom)).save(buffer, format="PNG")
    return buffer.getvalue()
