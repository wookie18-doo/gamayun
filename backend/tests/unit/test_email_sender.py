from app.config.settings import settings
from app.log import logger
from app.services.email_sender import EmailReason, NoopEmailSender, is_child_address


def test_is_child_address_matches_configured_domain() -> None:
    """Only addresses in the child email domain are child addresses."""
    domain = settings.child_email_domain
    assert is_child_address(f"ivan_abc@{domain}")
    assert is_child_address(f"ivan_abc@{domain.upper()}")
    assert not is_child_address("ivan@example.com")
    assert not is_child_address(f"ivan@sub.{domain}")


async def test_noop_sender_skips_child_domain() -> None:
    """Nothing is sent or logged for a child address, but is for others."""
    messages: list[str] = []
    sink_id = logger.add(lambda msg: messages.append(str(msg)), level="INFO")
    try:
        sender = NoopEmailSender()
        child_to = f"ivan_abc@{settings.child_email_domain}"
        await sender.send(EmailReason.VERIFY_EMAIL, child_to, {"token": "t"})
        assert not any(child_to in message for message in messages)
        await sender.send(EmailReason.VERIFY_EMAIL, "mom@example.com", {})
        assert any("mom@example.com" in message for message in messages)
    finally:
        logger.remove(sink_id)
