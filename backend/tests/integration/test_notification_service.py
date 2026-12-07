from sqlmodel.ext.asyncio.session import AsyncSession

from app.dal.checking_query import CheckingQuery
from app.db.sql.models.enums import AssignmentStatus, VerdictResult, VerdictSource
from app.services.actor import Actor
from app.services.checking.submission_service import SubmissionService
from app.services.notification_service import SEND_JOB, NotificationService
from tests.fakes import FakeJobDispatcher, FakeLLM, FakeStorage
from tests.integration.checking_helpers import (
    PHOTO_FILE,
    check_service,
    child_with_week,
    submit_input,
    vision,
)
from tests.integration.family_factories import actor_for

MATH = ("math", "numeric")


async def _family(session: AsyncSession, count: int = 2):  # noqa: ANN202
    fam, assignments = await child_with_week(session, [MATH] * count)
    fam.owner.telegram_id = 1001
    fam.parent.telegram_id = 1002
    fam.child.telegram_id = 1003
    await session.flush()
    return fam, assignments


def _sent(jobs: FakeJobDispatcher) -> list[tuple[int, str, object]]:
    assert all(call[0] == SEND_JOB for call in jobs.calls)
    return [(call[1][0], call[1][1], call[1][2]) for call in jobs.calls]


async def test_draft_ready_goes_to_parents_who_want_it(
    dbsession: AsyncSession,
) -> None:
    """Parents with Telegram and the weekly flag on get the draft message."""
    fam, assignments = await _family(dbsession)
    fam.owner.notify_weekly = False
    await dbsession.flush()
    jobs = FakeJobDispatcher()
    await NotificationService(dbsession, jobs).draft_ready(assignments[0].week_id)
    sent = _sent(jobs)
    assert [chat for chat, _, _ in sent] == [1002]
    assert "2 задач" in sent[0][1]
    assert sent[0][2][0][0]["url"].endswith(f"/weeks/{assignments[0].week_id}")  # type: ignore[index]


async def test_unbound_accounts_are_skipped(dbsession: AsyncSession) -> None:
    """Nobody without a Telegram account is messaged."""
    fam, assignments = await child_with_week(dbsession, [MATH])
    jobs = FakeJobDispatcher()
    service = NotificationService(dbsession, jobs)
    await service.draft_ready(assignments[0].week_id)
    await service.week_sent(assignments[0].week_id)
    assert jobs.calls == []


async def test_week_sent_goes_to_the_child(dbsession: AsyncSession) -> None:
    """The child gets the task count and a button that opens the list."""
    fam, assignments = await _family(dbsession, 3)
    jobs = FakeJobDispatcher()
    await NotificationService(dbsession, jobs).week_sent(assignments[0].week_id)
    [(chat, text, buttons)] = _sent(jobs)
    assert chat == 1003
    assert "3" in text
    assert buttons == [[{"text": "Открыть задания", "callback_data": "wk:open:"}]]


async def test_week_closed_summarises_for_everyone(dbsession: AsyncSession) -> None:
    """Child and parents get stars and the number of carried tasks."""
    fam, assignments = await _family(dbsession, 3)
    assignments[0].status = AssignmentStatus.DONE
    assignments[1].status = AssignmentStatus.CARRIED_OVER
    assignments[2].status = AssignmentStatus.NOT_DONE
    await dbsession.flush()
    jobs = FakeJobDispatcher()
    await NotificationService(dbsession, jobs).week_closed(assignments[0].week_id)
    sent = _sent(jobs)
    assert {chat for chat, _, _ in sent} == {1001, 1002, 1003}
    child_text = next(text for chat, text, _ in sent if chat == 1003)
    assert "1 из 3" in child_text
    assert "перенесено: 1" in child_text


async def test_awaiting_review_offers_confirmation_when_ai_is_usable(
    dbsession: AsyncSession,
) -> None:
    """The confirm button appears only when every waiting task has an AI verdict."""
    fam, assignments = await _family(dbsession, 1)
    submission = await SubmissionService(dbsession, FakeJobDispatcher()).submit(
        actor_for(fam.child), submit_input(*assignments)
    )
    llm = FakeLLM()
    llm.queue("check.submission", vision((assignments[0].id, True, "4", 0.9)))
    storage = FakeStorage()
    await storage.put(PHOTO_FILE.storage_key, b"x", "image/jpeg")
    await check_service(dbsession, llm, storage).run(Actor.system(), submission.id)
    jobs = FakeJobDispatcher()
    await NotificationService(dbsession, jobs).awaiting_review(submission.id)
    sent = _sent(jobs)
    assert {chat for chat, _, _ in sent} == {1001, 1002}
    buttons = sent[0][2]
    assert buttons[1] == [  # type: ignore[index]
        {"text": "Подтвердить ИИ", "callback_data": f"rv:ok:{submission.id.hex}"}
    ]
    assert len(f"rv:ok:{submission.id.hex}".encode()) <= 64


async def test_awaiting_review_says_how_many_tasks_the_ai_could_not_handle(
    dbsession: AsyncSession,
) -> None:
    """The parent is told to check those themselves; there is no confirm button."""
    fam, assignments = await _family(dbsession, 2)
    submission = await SubmissionService(dbsession, FakeJobDispatcher()).submit(
        actor_for(fam.child), submit_input(*assignments)
    )
    llm = FakeLLM()
    llm.queue(
        "check.submission",
        vision(
            (assignments[0].id, True, "4", 0.9),
            (assignments[1].id, False, None, 0.1),
        ),
    )
    storage = FakeStorage()
    await storage.put(PHOTO_FILE.storage_key, b"x", "image/jpeg")
    await check_service(dbsession, llm, storage).run(Actor.system(), submission.id)
    jobs = FakeJobDispatcher()

    await NotificationService(dbsession, jobs).awaiting_review(submission.id)

    sent = _sent(jobs)
    parent_text = next(text for chat, text, _ in sent if chat == 1002)
    assert "ИИ не смог проверить 1" in parent_text
    assert all(len(buttons) == 1 for _, _, buttons in sent)  # type: ignore[arg-type]


async def test_awaiting_review_without_ai_has_no_confirm_button(
    dbsession: AsyncSession,
) -> None:
    """Tasks the AI does not judge are opened in the panel only."""
    fam, assignments = await child_with_week(dbsession, [("copybook", "letter")])
    fam.parent.telegram_id = 1002
    await dbsession.flush()
    submission = await SubmissionService(dbsession, FakeJobDispatcher()).submit(
        actor_for(fam.child), submit_input(*assignments)
    )
    await check_service(dbsession, FakeLLM(), FakeStorage()).run(
        Actor.system(), submission.id
    )
    jobs = FakeJobDispatcher()
    await NotificationService(dbsession, jobs).awaiting_review(submission.id)
    [(chat, _, buttons)] = _sent(jobs)
    assert chat == 1002
    assert len(buttons) == 1  # type: ignore[arg-type]


async def test_result_ready_sends_each_task_with_its_number_and_an_open_button(
    dbsession: AsyncSession,
) -> None:
    """Done is a star; not done carries the comment or the AI hint; each has a button."""
    fam, assignments = await _family(dbsession, 3)
    queries = CheckingQuery(dbsession)
    assignments[0].status = AssignmentStatus.DONE
    assignments[1].status = AssignmentStatus.NOT_DONE
    assignments[2].status = AssignmentStatus.NOT_DONE
    await queries.add_verdict(
        assignment_id=assignments[1].id,
        source=VerdictSource.PARENT,
        result=VerdictResult.NOT_DONE,
        is_final=True,
        comment="Проверь вычитание",
    )
    await queries.add_verdict(
        assignment_id=assignments[2].id,
        source=VerdictSource.AI,
        result=VerdictResult.INCORRECT,
        is_final=False,
        details={"error_location": "второй шаг"},
    )
    jobs = FakeJobDispatcher()

    await NotificationService(dbsession, jobs).result_ready(
        [item.id for item in assignments]
    )

    sent = _sent(jobs)
    assert {chat for chat, _, _ in sent} == {1003}
    assert [text for _, text, _ in sent] == [
        "Математика, задание 1\n⭐ Верно!",
        "Математика, задание 2\nНе получилось. Проверь вычитание",
        "Математика, задание 3\nНе получилось. Ошибка: второй шаг",
    ]
    for number, (assignment, (_, _, buttons)) in enumerate(
        zip(assignments, sent, strict=True), start=1
    ):
        assert buttons == [  # type: ignore[comparison-overlap]
            [
                {
                    "text": f"Показать задание {number}",
                    "callback_data": f"tk:open:{assignment.id.hex}:0",
                }
            ]
        ]


async def test_result_numbers_are_the_ones_of_the_subject_list_in_the_bot(
    dbsession: AsyncSession,
) -> None:
    """Numbering is per subject, in the order the bot lists the tasks."""
    fam, assignments = await child_with_week(
        dbsession, [MATH, ("spelling", "missing_letter"), MATH]
    )
    fam.child.telegram_id = 1003
    for assignment in assignments:
        assignment.status = AssignmentStatus.DONE
    await dbsession.flush()
    jobs = FakeJobDispatcher()

    await NotificationService(dbsession, jobs).result_ready(
        [item.id for item in assignments]
    )

    headers = [text.split("\n")[0] for _, text, _ in _sent(jobs)]
    assert headers == [
        "Математика, задание 1",
        "Правописание, задание 1",
        "Математика, задание 2",
    ]


async def test_result_for_a_task_that_is_not_finished_is_skipped(
    dbsession: AsyncSession,
) -> None:
    """Only tasks with a final result are announced."""
    fam, assignments = await _family(dbsession, 2)
    assignments[0].status = AssignmentStatus.DONE
    jobs = FakeJobDispatcher()

    await NotificationService(dbsession, jobs).result_ready(
        [item.id for item in assignments]
    )

    assert len(_sent(jobs)) == 1


async def test_remind_only_when_tasks_are_left(dbsession: AsyncSession) -> None:
    """A reminder names the number of open tasks and is skipped at zero."""
    fam, _ = await _family(dbsession)
    jobs = FakeJobDispatcher()
    service = NotificationService(dbsession, jobs)
    await service.remind(fam.child.id, 0)
    assert jobs.calls == []
    await service.remind(fam.child.id, 2)
    [(chat, text, _)] = _sent(jobs)
    assert chat == 1003
    assert "2" in text
