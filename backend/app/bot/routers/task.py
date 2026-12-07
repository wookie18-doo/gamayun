import asyncio
import io
import uuid

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from PIL import Image, UnidentifiedImageError

from app.bot.callbacks import TaskCb
from app.bot.presenters.task import (
    present_hint,
    present_submit_prompt,
    present_task,
)
from app.bot.routers.week import is_child
from app.bot.states import SubmitFlow
from app.libs.imaging.photos import compress_photo
from app.services.actor import Actor
from app.services.media_service import MediaService
from app.services.planning.child_view_service import ChildViewService
from app.services.redis_service import RedisService

FILE_ID_PREFIX = "bot:fileid:"
# Bot API limits of sendPhoto
PHOTO_MAX_BYTES = 10 * 1024 * 1024
PHOTO_MAX_SIDES_SUM = 10000

router = Router(name="task")
router.message.filter(is_child)
router.callback_query.filter(is_child)


@router.callback_query(TaskCb.filter(F.action == "open"))
async def open_task(
    query: CallbackQuery,
    callback_data: TaskCb,
    actor: Actor,
    child_view: ChildViewService,
    media: MediaService,
    redis: RedisService,
) -> None:
    """
    Send the card of a task, with its pictures.

    :param query: pressed button.
    :param callback_data: unpacked button data with the task id.
    :param actor: the child.
    :param child_view: child view service.
    :param media: media service, for the pictures.
    :param redis: cache of Telegram file ids.
    """
    task = await child_view.task(actor, uuid.UUID(hex=callback_data.id))
    if isinstance(query.message, Message):
        for key in task.image_keys:
            await _send_picture(query.message, actor, media, redis, key)
        await query.message.answer(**present_task(task))
    await query.answer()


@router.callback_query(TaskCb.filter(F.action == "hint"))
async def give_hint(
    query: CallbackQuery,
    callback_data: TaskCb,
    actor: Actor,
    child_view: ChildViewService,
) -> None:
    """
    Show a hint on request.

    :param query: pressed button.
    :param callback_data: unpacked button data with the task id and hint number.
    :param actor: the child.
    :param child_view: child view service.
    """
    assignment_id = uuid.UUID(hex=callback_data.id)
    hint = await child_view.hint(actor, assignment_id, callback_data.n)
    if isinstance(query.message, Message):
        await query.message.answer(**present_hint(assignment_id, hint))
    await query.answer()


@router.callback_query(TaskCb.filter(F.action == "sub"))
async def start_submit(
    query: CallbackQuery,
    callback_data: TaskCb,
    state: FSMContext,
    actor: Actor,
    child_view: ChildViewService,
) -> None:
    """
    Begin handing in a task: ask for photos or a voice message.

    :param query: pressed button.
    :param callback_data: unpacked button data with the task id.
    :param state: FSM context of the chat.
    :param actor: the child.
    :param child_view: child view service.
    """
    task = await child_view.task(actor, uuid.UUID(hex=callback_data.id))
    await state.clear()
    await state.update_data(
        assignment_ids=[task.assignment_id.hex], files=[], kind=task.kind.value
    )
    await state.set_state(
        SubmitFlow.voice if task.kind.value == "voice" else SubmitFlow.collecting
    )
    if isinstance(query.message, Message):
        await query.message.answer(**present_submit_prompt(task, 0))
    await query.answer()


async def _send_picture(
    message: Message,
    actor: Actor,
    media: MediaService,
    redis: RedisService,
    key: str,
) -> None:
    cached = await redis.get_value(FILE_ID_PREFIX + key)
    if cached:
        await message.answer_photo(cached)
        return
    content = await asyncio.to_thread(_fit_photo, await media.read(actor, key))
    sent = await message.answer_photo(BufferedInputFile(content, filename="task.png"))
    if sent.photo:
        await redis.set_value(FILE_ID_PREFIX + key, sent.photo[-1].file_id)


def _fit_photo(content: bytes) -> bytes:
    try:
        with Image.open(io.BytesIO(content)) as image:
            sides = sum(image.size)
    except UnidentifiedImageError:
        return content
    if len(content) <= PHOTO_MAX_BYTES and sides <= PHOTO_MAX_SIDES_SUM:
        return content
    return compress_photo(content)
