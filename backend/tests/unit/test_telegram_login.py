import hashlib
import hmac

from app.libs.telegram.login import verify_telegram_login

_TOKEN = "123456:TEST-token"  # noqa: S105
_NOW = 1_700_000_000.0
_DAY = 86400


def _signed(token: str = _TOKEN, **overrides: str) -> dict[str, str]:
    data = {
        "id": "42",
        "first_name": "Ann",
        "username": "ann",
        "auth_date": str(int(_NOW) - 60),
    }
    data.update(overrides)
    check = "\n".join(f"{key}={data[key]}" for key in sorted(data))
    secret = hashlib.sha256(token.encode()).digest()
    data["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return data


def test_valid_signature_is_accepted() -> None:
    """A correctly signed, fresh payload passes."""
    assert verify_telegram_login(_signed(), _TOKEN, now=_NOW)


def test_tampered_field_is_rejected() -> None:
    """Changing a signed field invalidates the hash."""
    data = _signed()
    data["id"] = "43"
    assert not verify_telegram_login(data, _TOKEN, now=_NOW)


def test_wrong_bot_token_is_rejected() -> None:
    """A payload signed with another token fails."""
    assert not verify_telegram_login(_signed("999:other"), _TOKEN, now=_NOW)


def test_missing_hash_is_rejected() -> None:
    """A payload without a hash fails."""
    data = _signed()
    del data["hash"]
    assert not verify_telegram_login(data, _TOKEN, now=_NOW)


def test_empty_bot_token_is_rejected() -> None:
    """An unconfigured bot token never verifies anything."""
    assert not verify_telegram_login(_signed(""), "", now=_NOW)


def test_extra_unsigned_field_is_rejected() -> None:
    """A field added after signing breaks the data-check string."""
    data = _signed()
    data["photo_url"] = "https://example.com/x.png"
    assert not verify_telegram_login(data, _TOKEN, now=_NOW)


def test_stale_auth_date_is_rejected() -> None:
    """A correctly signed payload older than the limit fails."""
    data = _signed(auth_date=str(int(_NOW) - _DAY - 1))
    assert not verify_telegram_login(data, _TOKEN, now=_NOW)


def test_auth_date_at_the_limit_is_accepted() -> None:
    """The age limit is inclusive."""
    data = _signed(auth_date=str(int(_NOW) - _DAY))
    assert verify_telegram_login(data, _TOKEN, now=_NOW)


def test_max_age_is_configurable() -> None:
    """A short limit rejects a payload the default would accept."""
    data = _signed(auth_date=str(int(_NOW) - 120))
    assert verify_telegram_login(data, _TOKEN, now=_NOW)
    assert not verify_telegram_login(data, _TOKEN, max_age_seconds=60, now=_NOW)


def test_far_future_auth_date_is_rejected() -> None:
    """A payload dated well ahead of the clock fails."""
    data = _signed(auth_date=str(int(_NOW) + 3600))
    assert not verify_telegram_login(data, _TOKEN, now=_NOW)


def test_non_numeric_auth_date_is_rejected() -> None:
    """A signed but malformed auth_date fails instead of raising."""
    assert not verify_telegram_login(_signed(auth_date="soon"), _TOKEN, now=_NOW)


def test_missing_auth_date_is_rejected() -> None:
    """A signed payload without auth_date fails."""
    data = {"id": "42"}
    check = "id=42"
    secret = hashlib.sha256(_TOKEN.encode()).digest()
    data["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    assert not verify_telegram_login(data, _TOKEN, now=_NOW)
