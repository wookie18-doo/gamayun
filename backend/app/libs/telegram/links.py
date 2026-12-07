_BASE_URL = "https://t.me"


def build_start_link(bot_username: str, payload: str) -> str:
    """
    Build a deep link that opens the bot with a ``/start`` payload.

    :param bot_username: bot username without the leading ``@``.
    :param payload: start parameter passed to the bot.
    :return: the ``https://t.me`` link.
    """
    return f"{_BASE_URL}/{bot_username.lstrip('@')}?start={payload}"
