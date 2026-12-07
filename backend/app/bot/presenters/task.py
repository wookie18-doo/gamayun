import uuid
from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot import texts
from app.bot.callbacks import SubmitCb, TaskCb, WeekCb
from app.services.dto.child_view import TODO, HintDTO, TaskViewDTO


def present_task(task: TaskViewDTO) -> dict[str, Any]:
    """
    Present a task card with its hand-in button.

    :param task: the task as the child sees it.
    :return: keyword arguments for ``message.answer``.
    """
    lines = [task.text]
    if task.carried:
        lines.append(texts.CARRIED_MARK)
    if task.state == "checking":
        lines.append(texts.TASK_CHECKING)
    if task.result is not None:
        lines.append(texts.TASK_RESULT_DONE if task.result.done else texts.TASK_RESULT_NOT_DONE)
        if task.result.comment:
            lines.append(task.result.comment)
    rows: list[list[InlineKeyboardButton]] = []
    if task.state == TODO:
        label = (
            texts.SUBMIT_VOICE_BUTTON
            if task.kind.value == "voice"
            else texts.SUBMIT_BUTTON
        )
        rows.append(
            [
                InlineKeyboardButton(
                    text=label,
                    callback_data=TaskCb(action="sub", id=task.assignment_id.hex).pack(),
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text=texts.BACK_TO_SUBJECT,
                callback_data=WeekCb(action="subject", subject=task.subject_code).pack(),
            )
        ]
    )
    return {
        "text": "\n\n".join(lines),
        "reply_markup": InlineKeyboardMarkup(inline_keyboard=rows),
    }


def present_hint(assignment_id: uuid.UUID, hint: HintDTO) -> dict[str, Any]:
    """
    Present one hint and a button for the next one, if any.

    :param assignment_id: the task the hint belongs to.
    :param hint: the hint.
    :return: keyword arguments for ``message.answer``.
    """
    result: dict[str, Any] = {"text": f"💡 {hint.text}"}
    if hint.has_more:
        result["reply_markup"] = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=texts.HINT_MORE,
                        callback_data=TaskCb(
                            action="hint", id=assignment_id.hex, n=hint.index + 1
                        ).pack(),
                    )
                ]
            ]
        )
    return result


def present_submit_prompt(task: TaskViewDTO, count: int) -> dict[str, Any]:
    """
    Present the step of collecting photos or a voice message.

    :param task: the first task being handed in.
    :param count: files collected so far.
    :return: keyword arguments for ``message.answer``.
    """
    if task.kind.value == "voice":
        return {
            "text": texts.SUBMIT_VOICE_PROMPT,
            "reply_markup": InlineKeyboardMarkup(
                inline_keyboard=[[_cancel_button()]]
            ),
        }
    return present_collected(count)


def present_collected(count: int) -> dict[str, Any]:
    """
    Present the photo collecting step with its finish buttons.

    :param count: photos collected so far.
    :return: keyword arguments for ``message.answer``.
    """
    text = texts.SUBMIT_PROMPT if not count else texts.SUBMIT_FILES.format(count=count)
    return {
        "text": text,
        "reply_markup": InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=texts.SUBMIT_ADD_BUTTON,
                        callback_data=SubmitCb(action="add").pack(),
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=texts.SUBMIT_DONE_BUTTON,
                        callback_data=SubmitCb(action="done").pack(),
                    ),
                    _cancel_button(),
                ],
            ]
        ),
    }


def _cancel_button() -> InlineKeyboardButton:
    return InlineKeyboardButton(
        text=texts.SUBMIT_CANCEL_BUTTON, callback_data=SubmitCb(action="cancel").pack()
    )

