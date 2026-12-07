from uuid import uuid4

from app.services.actor import Actor


def test_system_actor() -> None:
    """System actor has no user or family and runs via task."""
    actor = Actor.system()
    assert actor.is_system
    assert actor.user_id is None
    assert actor.family_id is None
    assert actor.via == "task"


def test_user_actor_is_not_system() -> None:
    """Actor with a user id is not the system."""
    assert not Actor(uuid4(), uuid4(), "api").is_system
