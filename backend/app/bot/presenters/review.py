from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot import texts
from app.bot.callbacks import ReviewCb
from app.config.settings import settings
from app.services.dto.checking import ReviewItemDTO

TITLE_LIMIT = 80


def present_review_item(item: ReviewItemDTO) -> dict[str, Any]:
    """
    Present a task waiting for the parent with decision buttons.

    :param item: the review queue item.
    :return: keyword arguments for ``message.answer``.
    """
    answer = _answer(item)
    title = " ".join(str(item.exercise.body.get("question", "")).split())
    if len(title) > TITLE_LIMIT:
        title = title[: TITLE_LIMIT - 1] + "…"
    text = texts.REVIEW_ITEM.format(
        child=item.child_name,
        subject=item.subject_code,
        title=title,
        answer=answer,
        ai=_ai_line(item),
    )
    rows = [
        [
            InlineKeyboardButton(
                text=texts.REVIEW_DONE_BUTTON,
                callback_data=ReviewCb(action="done", id=item.assignment_id.hex).pack(),
            ),
            InlineKeyboardButton(
                text=texts.REVIEW_NOT_DONE_BUTTON,
                callback_data=ReviewCb(action="no", id=item.assignment_id.hex).pack(),
            ),
        ],
        [
            InlineKeyboardButton(
                text=texts.REVIEW_OPEN_PANEL,
                url=f"{settings.public_url.rstrip('/')}/review",
            )
        ],
    ]
    return {"text": text, "reply_markup": InlineKeyboardMarkup(inline_keyboard=rows)}


def _answer(item: ReviewItemDTO) -> str:
    answer = item.exercise.answer
    if not answer:
        return "—"
    value = answer.get("value")
    return str(value) if value is not None else ", ".join(
        str(part) for part in answer.values() if part not in (None, False)
    ) or "—"


def _ai_line(item: ReviewItemDTO) -> str:
    if item.ai is None:
        return texts.REVIEW_AI_NONE
    confidence = (
        f" ({round(item.ai.confidence * 100)}%)" if item.ai.confidence is not None else ""
    )
    where = item.ai.details.get("error_location")
    return texts.REVIEW_AI.format(
        result=texts.REVIEW_RESULTS.get(item.ai.result.value, item.ai.result.value),
        confidence=confidence,
        where=f"; {where}" if where else "",
    )
