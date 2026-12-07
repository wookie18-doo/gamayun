# ruff: noqa: RUF001  # Cyrillic text is intentional
import uuid

from app.bot.callbacks import TaskCb
from app.services.notification_service import open_task_button, task_header


def test_the_button_opens_the_task_through_the_bots_own_callback() -> None:
    """The bot must be able to read what the notification sends."""
    assignment_id = uuid.uuid4()

    button = open_task_button(assignment_id, 3)

    assert TaskCb.unpack(button["callback_data"]) == TaskCb(
        action="open", id=assignment_id.hex
    )
    assert "3" in button["text"]
    assert len(button["callback_data"].encode()) <= 64  # Telegram limit


def test_the_button_never_offers_to_hand_the_task_in_again() -> None:
    """Opening a finished task only shows it; the hand-in action is not offered."""
    button = open_task_button(uuid.uuid4(), 1)

    assert TaskCb.unpack(button["callback_data"]).action == "open"


def test_the_header_names_the_subject_and_the_number_the_child_sees() -> None:
    """The number is the one in the subject list of the bot."""
    assert task_header("Математика", 3) == "Математика, задание 3"
