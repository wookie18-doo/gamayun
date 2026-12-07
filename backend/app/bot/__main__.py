import asyncio

from aiogram import Bot, Dispatcher
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web
from loguru import logger

from app.bot.container import build_container
from app.bot.dispatcher import build_dispatcher
from app.config.settings import Settings, settings

WEB_HOST = "0.0.0.0"  # noqa: S104
WEB_PORT = 8080


def build_web_app(
    bot: Bot,
    dispatcher: Dispatcher,
    settings: Settings,
) -> web.Application:
    """
    Build the aiohttp application serving the Telegram webhook.

    :param bot: bot instance.
    :param dispatcher: dispatcher receiving updates.
    :param settings: application settings.
    :return: aiohttp application.
    """
    app = web.Application()
    SimpleRequestHandler(
        dispatcher=dispatcher,
        bot=bot,
        secret_token=settings.tg_webhook_secret,
    ).register(app, path=f"/tg/{settings.tg_webhook_path}")
    setup_application(app, dispatcher, bot=bot)
    return app


async def run_webhook(bot: Bot, dispatcher: Dispatcher) -> None:
    """
    Register the webhook and serve it until cancelled.

    :param bot: bot instance.
    :param dispatcher: dispatcher receiving updates.
    """
    settings.validate_webhook()
    url = f"{settings.tg_webhook_base_url.rstrip('/')}/tg/{settings.tg_webhook_path}"
    await bot.set_webhook(
        url,
        secret_token=settings.tg_webhook_secret,
        allowed_updates=dispatcher.resolve_used_update_types(),
    )
    runner = web.AppRunner(build_web_app(bot, dispatcher, settings))
    await runner.setup()
    try:
        await web.TCPSite(runner, WEB_HOST, WEB_PORT).start()
        logger.info("Webhook server listening on {}:{}", WEB_HOST, WEB_PORT)
        await asyncio.Event().wait()
    finally:
        await runner.cleanup()


async def main() -> None:
    """Run the bot in the mode chosen by settings."""
    container = build_container()
    bot = Bot(token=settings.tg_bot_token)
    dispatcher: Dispatcher | None = None
    try:
        await container.start()
        dispatcher = build_dispatcher(container, str(settings.redis_url))
        if settings.tg_mode == "webhook":
            await run_webhook(bot, dispatcher)
        else:
            await bot.delete_webhook()
            await dispatcher.start_polling(bot)
    finally:
        if dispatcher is not None:
            await dispatcher.storage.close()
        await bot.session.close()
        await container.close()


if __name__ == "__main__":
    asyncio.run(main())
