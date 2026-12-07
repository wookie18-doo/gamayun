from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import TelegramObject, CallbackQuery, Message

from app.bot.callbacks import WeekCb
from app.bot.presenters.week import present_subject, present_week
from app.services.actor import Actor
from app.services.errors import NotFoundError
from app.services.planning.child_view_service import ChildViewService

router = Router(name="week")


async def is_child(
    event: TelegramObject, role: str | None = None
) -> bool:
    """
    Tell whether the sender is a child.

    :param event: the incoming update; aiogram passes it first to every filter.
    :param role: primary role set by the identity middleware.
    :return: True for a child.
    """
    return role == "child"


router.message.filter(is_child)
router.callback_query.filter(is_child)


@router.message(CommandStart())
@router.message(Command("week"))
async def show_week(
    message: Message, actor: Actor, child_view: ChildViewService
) -> None:
    """
    Show the week overview to the child.

    :param message: incoming message.
    :param actor: the child.
    :param child_view: child view service.
    """
    await message.answer(**present_week(await child_view.current_week(actor)))


@router.callback_query(WeekCb.filter(F.action == "open"))
async def open_week(
    query: CallbackQuery, actor: Actor, child_view: ChildViewService
) -> None:
    """
    Show the week overview again from a button.

    :param query: pressed button.
    :param actor: the child.
    :param child_view: child view service.
    """
    shown = present_week(await child_view.current_week(actor))
    if isinstance(query.message, Message):
        await query.message.edit_text(**shown)
    await query.answer()


@router.callback_query(WeekCb.filter(F.action == "subject"))
async def open_subject(
    query: CallbackQuery,
    callback_data: WeekCb,
    actor: Actor,
    child_view: ChildViewService,
) -> None:
    """
    Show the tasks of a subject.

    :param query: pressed button.
    :param callback_data: unpacked button data with the subject code.
    :param actor: the child.
    :param child_view: child view service.
    :raises NotFoundError: when there is no sent week; shown as a message.
    """
    week = await child_view.current_week(actor)
    if week is None:
        raise NotFoundError("week")
    tasks = await child_view.subject_tasks(actor, week.week_id, callback_data.subject)
    name = next(
        (
            item.subject_name
            for item in week.subjects
            if item.subject_code == callback_data.subject
        ),
        callback_data.subject,
    )
    if isinstance(query.message, Message):
        await query.message.edit_text(**present_subject(name, tasks))
    await query.answer()
