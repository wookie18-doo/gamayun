import uuid
from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot import texts
from app.bot.callbacks import SubmitCb, TaskCb, WeekCb
from app.services.dto.child_view import ChildWeekDTO, TaskItemDTO


def present_week(week: ChildWeekDTO | None) -> dict[str, Any]:
    """
    Present the week overview with a button per subject.

    :param week: the child's week, or ``None`` if nothing was sent.
    :return: keyword arguments for ``message.answer`` / ``edit_text``.
    """
    if week is None or not week.subjects:
        return {"text": texts.WEEK_EMPTY}
    rows = [
        [
            InlineKeyboardButton(
                text=f"{item.subject_name}  {item.handed_in}/{item.total}",
                callback_data=WeekCb(action="subject", subject=item.subject_code).pack(),
            )
        ]
        for item in week.subjects
    ]
    return {
        "text": texts.WEEK_TITLE.format(done=week.handed_in, total=week.total),
        "reply_markup": InlineKeyboardMarkup(inline_keyboard=rows),
    }


def present_subject(
    subject_name: str, tasks: list[TaskItemDTO]
) -> dict[str, Any]:
    """
    Present the tasks of one subject, one button per task.

    :param subject_name: display name of the subject.
    :param tasks: the subject's tasks in order.
    :return: keyword arguments for ``message.answer`` / ``edit_text``.
    """
    done = sum(item.state != "todo" for item in tasks)
    rows = [
        [
            InlineKeyboardButton(
                text=_task_label(item),
                callback_data=TaskCb(action="open", id=item.assignment_id.hex).pack(),
            )
        ]
        for item in tasks
    ]
    rows.append(
        [
            InlineKeyboardButton(
                text=texts.BACK_TO_WEEK, callback_data=WeekCb(action="open").pack()
            )
        ]
    )
    return {
        "text": texts.SUBJECT_TITLE.format(
            name=subject_name, done=done, total=len(tasks)
        ),
        "reply_markup": InlineKeyboardMarkup(inline_keyboard=rows),
    }


def _task_label(item: TaskItemDTO) -> str:
    marks = [texts.TASK_STATE.get(item.state, "")]
    if item.carried:
        marks.append(texts.CARRIED_MARK)
    mark = " ".join(part for part in marks if part)
    label = f"{item.number}. {item.title}"
    return f"{label} · {mark}" if mark else label


def pick_keyboard(
    tasks: list[TaskItemDTO], selected: set[uuid.UUID]
) -> InlineKeyboardMarkup:
    """
    Build the keyboard for picking the tasks of one sheet.

    :param tasks: tasks still to hand in.
    :param selected: tasks already picked.
    :return: one toggle button per task and a finish row.
    """
    rows = [
        [
            InlineKeyboardButton(
                text=("✅ " if item.assignment_id in selected else "") + _task_label(item),
                callback_data=SubmitCb(action="pick", id=item.assignment_id.hex).pack(),
            )
        ]
        for item in tasks
    ]
    rows.append(
        [
            InlineKeyboardButton(
                text=texts.SUBMIT_DONE_BUTTON,
                callback_data=SubmitCb(action="back").pack(),
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)
