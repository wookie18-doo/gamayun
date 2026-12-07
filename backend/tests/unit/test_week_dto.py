from app.services.dto.child import ChildProfileSummary
from app.services.dto.family import FamilyUserDTO
from app.services.dto.week import Wish


def test_wish_takes_codes_and_keeps_deprecated_ids() -> None:
    """Codes are the new fields; integer ids stay accepted as aliases."""
    wish = Wish.model_validate(
        {"task_type_code": "expression", "topic_code": "arithmetic", "topic_id": 4}
    )

    assert (wish.task_type_code, wish.topic_code, wish.topic_id) == (
        "expression",
        "arithmetic",
        4,
    )
    schema = Wish.model_json_schema()["properties"]
    assert schema["task_type_id"]["deprecated"] is True
    assert schema["topic_id"]["deprecated"] is True


def test_family_user_defaults_hide_telegram_and_profile() -> None:
    """A member without Telegram or a profile serializes the safe defaults."""
    user = FamilyUserDTO(
        id="00000000-0000-0000-0000-000000000001",
        email="a@example.com",
        username="a",
        first_name="A",
        last_name="B",
        role="parent",
        is_active=True,
    )

    assert user.telegram_linked is False
    assert user.profile is None
    assert "telegram_id" not in user.model_dump()


def test_child_profile_summary_fields() -> None:
    """The summary carries only grade, language and weekly total."""
    assert set(ChildProfileSummary.model_fields) == {
        "grade",
        "language",
        "weekly_total",
    }
