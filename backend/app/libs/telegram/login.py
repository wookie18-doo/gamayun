import hashlib
import hmac
import time

_FUTURE_SKEW_SECONDS = 60


def verify_telegram_login(
    data: dict[str, str],
    bot_token: str,
    max_age_seconds: int = 86400,
    now: float | None = None,
) -> bool:
    """
    Check the signature and freshness of a Telegram Login Widget payload.

    :param data: widget fields including ``hash`` and ``auth_date``.
    :param bot_token: bot token the widget is bound to.
    :param max_age_seconds: how old ``auth_date`` may be.
    :param now: current unix time; defaults to the system clock.
    :return: True if the payload is authentic and fresh.
    """
    received = data.get("hash")
    if not bot_token or not received:
        return False
    check_string = "\n".join(
        f"{key}={value}" for key, value in sorted(data.items()) if key != "hash"
    )
    secret = hashlib.sha256(bot_token.encode()).digest()
    expected = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected.encode(), received.lower().encode()):
        return False
    try:
        auth_date = int(data["auth_date"])
    except KeyError, ValueError:
        return False
    age = (time.time() if now is None else now) - auth_date
    return -_FUTURE_SKEW_SECONDS <= age <= max_age_seconds
