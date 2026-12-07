import uuid
from collections.abc import Sequence
from typing import Any

from loguru import logger
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config.settings import settings
from app.dal.checking_query import CheckingQuery
from app.dal.exercise_query import ExerciseQuery
from app.dal.notify_query import NotifyQuery
from app.dal.subject_query import SubjectQuery
from app.dal.week_query import WeekQuery
from app.db.sql.models.enums import AssignmentStatus, VerdictResult
from app.db.sql.models.users import User
from app.libs.jobs.dispatcher import JobDispatcher
from app.services.planning.child_view_service import COUNTED_STATUSES

SEND_JOB = "notify.send"
SOLUTION_LIMIT = 500
_FINISHED = (AssignmentStatus.DONE, AssignmentStatus.NOT_DONE)

Button = dict[str, str]


class NotificationService:
    """
    Composes the messages people get and queues them as ``notify.send`` jobs.

    Its methods are the notifier callbacks the week, checking and review
    services register to run after their commit. A person without a bound
    Telegram account, or with that kind of message switched off, is skipped.
    """

    def __init__(self, session: AsyncSession, jobs: JobDispatcher) -> None:
        self.jobs = jobs
        self.weeks = WeekQuery(session)
        self.checking = CheckingQuery(session)
        self.exercises = ExerciseQuery(session)
        self.who = NotifyQuery(session)
        self.catalog = SubjectQuery(session)

    async def draft_ready(self, week_id: uuid.UUID) -> None:
        """
        Tell the parents a draft waits for approval.

        :param week_id: draft week.
        """
        week = await self.weeks.get(week_id)
        if week is None:
            return
        total = len(await self.weeks.list_assignments(week.id))
        name = await self._name(week.child_id)
        text = (
            f"Черновик недели для {name} готов: {total} задач. "
            "Проверь список и утверди его."
        )
        button = _link("Открыть неделю", f"/weeks/{week.id}")
        for parent in await self.who.parents(week.family_id, flag="notify_weekly"):
            await self._send(parent, text, [[button]])

    async def week_sent(self, week_id: uuid.UUID) -> None:
        """
        Send the child the list of the new week.

        :param week_id: sent week.
        """
        week = await self.weeks.get(week_id)
        if week is None:
            return
        child = await self.who.child(week.child_id)
        if child is None:
            return
        total = len(await self.weeks.list_assignments(week.id))
        await self._send(
            child,
            f"Задания на неделю: {total}. Решай, когда удобно, и присылай фото.",
            [[{"text": "Открыть задания", "callback_data": "wk:open:"}]],
        )

    async def week_closed(self, week_id: uuid.UUID) -> None:
        """
        Send the child and the parents the summary of a closed week.

        :param week_id: closed week.
        """
        week = await self.weeks.get(week_id)
        if week is None:
            return
        rows = await self.weeks.list_assignments(week.id)
        done = sum(item.status == AssignmentStatus.DONE for item in rows)
        carried = sum(item.status == AssignmentStatus.CARRIED_OVER for item in rows)
        text = f"Итоги недели: ⭐ {done} из {len(rows)}."
        if carried:
            text += f" Не сделано и перенесено: {carried}."
        child = await self.who.child(week.child_id)
        if child is not None:
            await self._send(child, text)
        name = await self._name(week.child_id)
        for parent in await self.who.parents(week.family_id, flag="notify_weekly"):
            await self._send(parent, f"{name}: {text}")

    async def awaiting_review(self, submission_id: uuid.UUID) -> None:
        """
        Tell the parents a submission waits for their decision.

        :param submission_id: the submission.
        """
        submission = await self.checking.get(submission_id)
        if submission is None:
            return
        ids = await self.checking.assignment_ids(submission_id)
        waiting: list[uuid.UUID] = []
        for assignment_id in ids:
            assignment = await self.weeks.get_assignment(assignment_id)
            if assignment is not None and (
                assignment.status == AssignmentStatus.AWAITING_PARENT
            ):
                waiting.append(assignment_id)
        if not waiting:
            return
        verdicts = await self.checking.latest_ai_verdicts(waiting)
        confirmable = all(
            waiting_id in verdicts
            and verdicts[waiting_id].result
            in (VerdictResult.CORRECT, VerdictResult.INCORRECT)
            for waiting_id in waiting
        )
        unhandled = sum(
            1
            for waiting_id in waiting
            if waiting_id in verdicts
            and verdicts[waiting_id].result
            in (VerdictResult.UNREADABLE, VerdictResult.NEEDS_PARENT)
        )
        name = await self._name(submission.child_id)
        text = f"{name} сдал(а) {len(ids)} зад., {len(waiting)} ждут твоей проверки."
        if unhandled:
            text += f" ИИ не смог проверить {unhandled}: проверь их сам(а)."
        buttons = [[_link("Открыть проверку", "/review")]]
        if confirmable:
            buttons.append(
                [{"text": "Подтвердить ИИ", "callback_data": f"rv:ok:{submission_id.hex}"}]
            )
        for parent in await self.who.parents(
            submission.family_id, flag="notify_submissions"
        ):
            await self._send(parent, text, buttons)

    async def result_ready(self, assignment_ids: Sequence[uuid.UUID]) -> None:
        """
        Tell the child how the parent judged the tasks, one message per task.

        Each message names the subject and the number the task has in the bot's
        list, and carries a button that opens the task card; a finished card
        cannot be handed in again.

        :param assignment_ids: tasks that got a final result.
        """
        enabled = await self.catalog.list_enabled_subjects()
        names = {item.id: item.name for item in enabled}
        codes = await self.catalog.subject_codes()
        for assignment_id in assignment_ids:
            assignment = await self.weeks.get_assignment(assignment_id)
            if assignment is None or assignment.status not in _FINISHED:
                continue
            child = await self.who.child(assignment.child_id)
            if child is None:
                continue
            number = await self._number(assignment)
            fallback = codes.get(assignment.subject_id, "")
            subject = names.get(assignment.subject_id, fallback)
            text = "\n".join(
                (
                    task_header(subject, number),
                    await self._result_line(assignment_id, assignment),
                )
            )
            await self._send(child, text, [[open_task_button(assignment_id, number)]])

    async def remind(self, child_id: uuid.UUID, left: int) -> None:
        """
        Remind the child of the tasks still open this week.

        :param child_id: child user id.
        :param left: number of tasks still to do.
        """
        child = await self.who.child(child_id)
        if child is None or left <= 0:
            return
        await self._send(
            child,
            f"Напоминание: осталось заданий — {left}. Загляни в список недели.",
            [[{"text": "Открыть задания", "callback_data": "wk:open:"}]],
        )

    async def _number(self, assignment: Any) -> int:
        rows = [
            item
            for item in await self.weeks.list_assignments(assignment.week_id)
            if item.status in COUNTED_STATUSES
            and item.subject_id == assignment.subject_id
        ]
        ids = [item.id for item in rows]
        return ids.index(assignment.id) + 1 if assignment.id in ids else 1

    async def _result_line(self, assignment_id: uuid.UUID, assignment: Any) -> str:
        final = await self.checking.final_verdict(assignment_id)
        comment = final.comment if final is not None else None
        if assignment.status == AssignmentStatus.DONE:
            line = "⭐ Верно!"
            return f"{line} {comment}" if comment else line
        if comment:
            return f"Не получилось. {comment}"
        hint = await self._explanation(assignment_id, assignment.exercise_id)
        return f"Не получилось. {hint}" if hint else "Не получилось."

    async def _explanation(self, assignment_id: uuid.UUID, exercise_id: uuid.UUID) -> str:
        ai = (await self.checking.latest_ai_verdicts([assignment_id])).get(assignment_id)
        where = ai.details.get("error_location") if ai is not None else None
        if where:
            return f"Ошибка: {where}"
        exercise = await self.exercises.get(exercise_id)
        if exercise is not None and exercise.solution:
            return exercise.solution[:SOLUTION_LIMIT]
        return ""

    async def _name(self, user_id: uuid.UUID) -> str:
        names = await self.checking.first_names([user_id])
        return names.get(user_id, "Ребёнок")

    async def _send(
        self, user: User, text: str, buttons: list[list[Button]] | None = None
    ) -> None:
        if user.telegram_id is None:
            return
        logger.debug("notify {}", user.id)
        await self.jobs.dispatch(SEND_JOB, user.telegram_id, text, buttons)


def _link(text: str, path: str) -> Button:
    return {"text": text, "url": f"{settings.public_url.rstrip('/')}{path}"}


def task_header(subject_name: str, number: int) -> str:
    """
    Name a task the way the bot's subject list numbers it.

    :param subject_name: display name of the subject.
    :param number: position of the task among the subject's tasks of the week.
    :return: e.g. ``"Математика, задание 3"``.
    """
    return f"{subject_name}, задание {number}" if subject_name else f"Задание {number}"


def open_task_button(assignment_id: uuid.UUID, number: int) -> Button:
    """
    Build the button that shows a task card in the bot.

    The data is what the bot's ``TaskCb(action="open")`` packs, so the bot opens
    the card read-only: a finished task offers no hand-in button.

    :param assignment_id: the task.
    :param number: its number, shown on the button.
    :return: an inline callback button.
    """
    return {
        "text": f"Показать задание {number}",
        "callback_data": f"tk:open:{assignment_id.hex}:0",
    }

