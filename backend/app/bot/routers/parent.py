import uuid

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import TelegramObject, BufferedInputFile, CallbackQuery, Message

from app.bot import texts
from app.bot.callbacks import ReviewCb
from app.bot.presenters.review import present_review_item
from app.config.settings import settings
from app.db.sql.models.enums import VerdictResult
from app.services.actor import Actor
from app.services.checking.review_service import ReviewService
from app.services.dto.checking import ResultInput
from app.services.media_service import MediaService

QUEUE_LIMIT = 5

router = Router(name="parent")


async def is_parent(
    event: TelegramObject, role: str | None = None
) -> bool:
    """
    Tell whether the sender is an owner or a parent.

    :param event: the incoming update; aiogram passes it first to every filter.
    :param role: primary role set by the identity middleware.
    :return: True for an owner or a parent.
    """
    return role in ("owner", "parent")


router.message.filter(is_parent)
router.callback_query.filter(is_parent)


@router.message(CommandStart())
async def parent_start(message: Message) -> None:
    """
    Greet a parent and point at the panel.

    :param message: incoming message.
    """
    await message.answer(texts.PARENT_HELP.format(url=settings.public_url))


@router.message(Command("review"))
async def show_queue(
    message: Message, actor: Actor, reviews: ReviewService, media: MediaService
) -> None:
    """
    Show the first tasks that wait for the parent, with their photos.

    :param message: incoming message.
    :param actor: the parent.
    :param reviews: review service.
    :param media: media service, for the photos.
    """
    items = await reviews.queue(actor)
    if not items:
        await message.answer(texts.REVIEW_EMPTY)
        return
    for item in items[:QUEUE_LIMIT]:
        if item.file_keys and item.kind is not None and item.kind.value == "photo":
            content = await media.read(actor, item.file_keys[0])
            await message.answer_photo(
                BufferedInputFile(content, filename="work.jpg"),
                caption=texts.REVIEW_PHOTO_CAPTION,
            )
        await message.answer(**present_review_item(item))


@router.callback_query(ReviewCb.filter(F.action == "ok"))
async def confirm_submission(
    query: CallbackQuery,
    callback_data: ReviewCb,
    actor: Actor,
    reviews: ReviewService,
) -> None:
    """
    Trust the AI on a whole submission.

    :param query: pressed button.
    :param callback_data: unpacked button data with the submission id.
    :param actor: the parent.
    :param reviews: review service.
    """
    results = await reviews.confirm_submission(actor, uuid.UUID(hex=callback_data.id))
    await query.answer(
        texts.REVIEW_CONFIRMED if results else texts.REVIEW_NOTHING_TO_CONFIRM,
        show_alert=True,
    )


@router.callback_query(ReviewCb.filter(F.action.in_({"done", "no"})))
async def decide_task(
    query: CallbackQuery,
    callback_data: ReviewCb,
    actor: Actor,
    reviews: ReviewService,
) -> None:
    """
    Record the parent's result for one task.

    :param query: pressed button.
    :param callback_data: unpacked button data with the task id and the action.
    :param actor: the parent.
    :param reviews: review service.
    """
    result = VerdictResult.DONE if callback_data.action == "done" else VerdictResult.NOT_DONE
    await reviews.set_result(
        actor, uuid.UUID(hex=callback_data.id), ResultInput(result=result)
    )
    await query.answer(
        texts.REVIEW_DECIDED.format(
            result=texts.REVIEW_DONE_BUTTON
            if result == VerdictResult.DONE
            else texts.REVIEW_NOT_DONE_BUTTON
        ),
        show_alert=False,
    )
