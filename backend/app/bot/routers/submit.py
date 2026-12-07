import asyncio
import uuid
from collections import defaultdict
from typing import Any

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot import texts
from app.bot.callbacks import SubmitCb
from app.bot.presenters.task import present_collected
from app.bot.presenters.week import pick_keyboard
from app.bot.routers.week import is_child
from app.bot.states import SubmitFlow
from app.services.actor import Actor
from app.services.checking.submission_service import SubmissionService
from app.services.dto.checking import FileRef, SubmitInput
from app.db.sql.models.enums import SubmissionKind
from app.services.errors import ValidationError
from app.services.media_service import MediaService
from app.services.planning.child_view_service import ChildViewService

# album photos arrive as concurrent updates; serialize the read-modify-write
_CHAT_LOCKS: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)

router = Router(name="submit")
router.message.filter(is_child)
router.callback_query.filter(is_child)


@router.message(SubmitFlow.collecting, F.photo)
async def collect_photo(
    message: Message,
    bot: Bot,
    state: FSMContext,
    actor: Actor,
    media: MediaService,
) -> None:
    """
    Store a photo the child sent while handing in work.

    :param message: message with the photo.
    :param bot: the bot, to download the file.
    :param state: FSM context holding the collected files.
    :param actor: the child.
    :param media: media service.
    """
    assert message.photo is not None
    content = await _download(bot, message.photo[-1].file_id)
    ref = await media.store_submission_file(actor, content, "image/jpeg")
    async with _CHAT_LOCKS[message.chat.id]:
        data = await state.get_data()
        files = [*data.get("files", []), ref.model_dump()]
        group = message.media_group_id
        first_of_album = group is None or data.get("group") != group
        await state.update_data(files=files, group=group)
    if first_of_album:
        await message.answer(**present_collected(len(files)))


@router.message(SubmitFlow.voice, F.voice)
async def collect_voice(
    message: Message,
    bot: Bot,
    state: FSMContext,
    actor: Actor,
    media: MediaService,
    submissions: SubmissionService,
) -> None:
    """
    Take the voice retelling and hand it in at once.

    :param message: message with the voice recording.
    :param bot: the bot, to download the file.
    :param state: FSM context holding the task.
    :param actor: the child.
    :param media: media service.
    :param submissions: submission service.
    """
    assert message.voice is not None
    content = await _download(bot, message.voice.file_id)
    ref = await media.store_submission_file(
        actor, content, message.voice.mime_type or "audio/ogg"
    )
    data = await state.get_data()
    await _submit(actor, submissions, data["assignment_ids"], [ref], data["kind"])
    await state.clear()
    await message.answer(texts.SUBMIT_SENT)


@router.callback_query(SubmitCb.filter(F.action == "add"), SubmitFlow.collecting)
async def add_task(
    query: CallbackQuery,
    state: FSMContext,
    actor: Actor,
    child_view: ChildViewService,
) -> None:
    """
    Let the child pick more tasks that are on the same sheet.

    :param query: pressed button.
    :param state: FSM context holding the picked tasks.
    :param actor: the child.
    :param child_view: child view service.
    """
    data = await state.get_data()
    selected = {uuid.UUID(hex=item) for item in data.get("assignment_ids", [])}
    tasks = await child_view.open_tasks(actor)
    if isinstance(query.message, Message):
        await query.message.answer(
            texts.SUBMIT_PICK, reply_markup=pick_keyboard(tasks, selected)
        )
    await query.answer()


@router.callback_query(SubmitCb.filter(F.action == "pick"), SubmitFlow.collecting)
async def pick_task(
    query: CallbackQuery,
    callback_data: SubmitCb,
    state: FSMContext,
    actor: Actor,
    child_view: ChildViewService,
) -> None:
    """
    Toggle a task on the sheet being handed in.

    :param query: pressed button.
    :param callback_data: unpacked button data with the task id.
    :param state: FSM context holding the picked tasks.
    :param actor: the child.
    :param child_view: child view service.
    """
    data = await state.get_data()
    chosen: list[str] = list(data.get("assignment_ids", []))
    if callback_data.id in chosen:
        if len(chosen) > 1:
            chosen.remove(callback_data.id)
    else:
        chosen.append(callback_data.id)
    await state.update_data(assignment_ids=chosen)
    tasks = await child_view.open_tasks(actor)
    selected = {uuid.UUID(hex=item) for item in chosen}
    if isinstance(query.message, Message):
        await query.message.edit_reply_markup(
            reply_markup=pick_keyboard(tasks, selected)
        )
    await query.answer(texts.SUBMIT_SELECTED.format(count=len(chosen)))


@router.callback_query(SubmitCb.filter(F.action == "back"), SubmitFlow.collecting)
async def back_to_photos(query: CallbackQuery, state: FSMContext) -> None:
    """
    Return from the task picker to the photo step.

    :param query: pressed button.
    :param state: FSM context holding the collected files.
    """
    data = await state.get_data()
    if isinstance(query.message, Message):
        await query.message.answer(**present_collected(len(data.get("files", []))))
    await query.answer()


@router.callback_query(SubmitCb.filter(F.action == "done"), SubmitFlow.collecting)
async def finish_submit(
    query: CallbackQuery,
    state: FSMContext,
    actor: Actor,
    submissions: SubmissionService,
) -> None:
    """
    Hand in the collected photos for the picked tasks.

    :param query: pressed button.
    :param state: FSM context holding the tasks and files.
    :param actor: the child.
    :param submissions: submission service.
    """
    data = await state.get_data()
    files = [FileRef.model_validate(item) for item in data.get("files", [])]
    if not files:
        await query.answer(texts.SUBMIT_NO_FILES, show_alert=True)
        return
    await _submit(actor, submissions, data["assignment_ids"], files, data["kind"])
    await state.clear()
    if isinstance(query.message, Message):
        await query.message.answer(texts.SUBMIT_SENT)
    await query.answer()


@router.callback_query(SubmitCb.filter(F.action == "cancel"))
async def cancel_submit(query: CallbackQuery, state: FSMContext) -> None:
    """
    Drop the work in progress without handing anything in.

    :param query: pressed button.
    :param state: FSM context to clear.
    """
    await state.clear()
    if isinstance(query.message, Message):
        await query.message.answer(texts.SUBMIT_CANCELLED)
    await query.answer()


@router.message(F.photo | F.voice)
async def no_active_submit(message: Message) -> None:
    """
    Explain what to do first when a file arrives outside a hand-in.

    :param message: message with a photo or a voice recording.
    """
    await message.answer(texts.NO_ACTIVE_SUBMIT)


@router.message(SubmitFlow.collecting, ~F.text.startswith("/"))
@router.message(SubmitFlow.voice, ~F.text.startswith("/"))
async def remind_submit(message: Message, state: FSMContext) -> None:
    """
    Remind the child what is expected in the current step.

    :param message: any other message during a hand-in.
    :param state: FSM context.
    """
    data = await state.get_data()
    if await state.get_state() == SubmitFlow.voice.state:
        await message.answer(texts.SUBMIT_VOICE_PROMPT)
    else:
        await message.answer(**present_collected(len(data.get("files", []))))


async def _download(bot: Bot, file_id: str) -> bytes:
    buffer = await bot.download(file_id)
    if buffer is None:
        raise ValidationError("the file could not be downloaded")
    return buffer.getvalue()


async def _submit(
    actor: Actor,
    submissions: SubmissionService,
    assignment_ids: list[str],
    files: list[FileRef],
    kind: str,
) -> Any:
    return await submissions.submit(
        actor,
        SubmitInput(
            assignment_ids=[uuid.UUID(hex=item) for item in assignment_ids],
            files=files,
            kind=SubmissionKind(kind),
        ),
    )
