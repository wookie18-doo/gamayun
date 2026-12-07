from aiogram import Dispatcher
from aiogram.fsm.storage.base import BaseStorage
from aiogram.fsm.storage.redis import RedisStorage

from app.bot.container import BotContainer
from app.bot.middlewares.db_session import DbSessionMiddleware
from app.bot.middlewares.errors import ErrorMiddleware
from app.bot.middlewares.identity import IdentityMiddleware
from app.bot.middlewares.throttling import ThrottlingMiddleware
from app.bot.routers import onboarding, parent, submit, task, week


def build_dispatcher(
    container: BotContainer,
    redis_url: str,
    storage: BaseStorage | None = None,
) -> Dispatcher:
    """
    Build the dispatcher with FSM storage, middlewares and routers.

    :param container: composition root of the bot process.
    :param redis_url: redis URL for the FSM storage.
    :param storage: FSM storage overriding the Redis one, e.g. in tests.
    :return: configured dispatcher.
    """
    # outer: router filters need the actor, errors must cover filters too
    dispatcher = Dispatcher(storage=storage or RedisStorage.from_url(redis_url))
    for observer in (dispatcher.message, dispatcher.callback_query):
        observer.outer_middleware(ErrorMiddleware())
        observer.outer_middleware(DbSessionMiddleware(container.session_factory))
        observer.outer_middleware(IdentityMiddleware(container))
        observer.outer_middleware(ThrottlingMiddleware(container.redis))
    dispatcher.include_router(onboarding.router)
    dispatcher.include_router(parent.router)
    dispatcher.include_router(submit.router)
    dispatcher.include_router(task.router)
    dispatcher.include_router(week.router)
    return dispatcher
