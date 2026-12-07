import uuid

import pytest
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config.settings import settings
from app.services.actor import Actor
from app.services.errors import ConflictError, NotFoundError
from app.services.telegram_link_service import LINK_TTL_SECONDS, TelegramLinkService
from tests.fakes import FakeLinkStore
from tests.integration.family_factories import actor_for, make_family

_BOT = "gamayun_test_bot"
_TG_ID = 555_001
_OTHER_TG_ID = 555_002


@pytest.fixture(autouse=True)
def _bot_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "tg_bot_username", _BOT)


async def _link(
    service: TelegramLinkService, store: FakeLinkStore, user_actor: Actor
) -> str:
    deep_link = await service.create_link(user_actor)
    token = deep_link.removeprefix(f"https://t.me/{_BOT}?start=link_")
    assert f"tglink:{token}" in store.values
    return token


async def test_create_link_stores_token_for_user(dbsession: AsyncSession) -> None:
    """The deep link carries a token that maps to the user for 15 minutes."""
    fam = await make_family(dbsession)
    store = FakeLinkStore()
    token = await _link(
        TelegramLinkService(dbsession, store), store, actor_for(fam.owner)
    )
    assert store.values[f"tglink:{token}"] == str(fam.owner.id)
    assert store.ttls[f"tglink:{token}"] == LINK_TTL_SECONDS == 900


async def test_links_are_unique(dbsession: AsyncSession) -> None:
    """Two links never share a token."""
    fam = await make_family(dbsession)
    store = FakeLinkStore()
    service = TelegramLinkService(dbsession, store)
    first = await _link(service, store, actor_for(fam.owner))
    second = await _link(service, store, actor_for(fam.owner))
    assert first != second


async def test_link_binds_telegram_and_consumes_token(
    dbsession: AsyncSession,
) -> None:
    """Redeeming sets telegram_id, returns the user and burns the token."""
    fam = await make_family(dbsession)
    store = FakeLinkStore()
    service = TelegramLinkService(dbsession, store)
    token = await _link(service, store, actor_for(fam.parent))

    dto = await service.link_telegram_by_token(token, _TG_ID)

    assert dto.id == fam.parent.id
    assert dto.role == "parent"
    assert fam.parent.telegram_id == _TG_ID
    assert store.values == {}
    with pytest.raises(NotFoundError):
        await service.link_telegram_by_token(token, _TG_ID)


async def test_unknown_token_is_not_found(dbsession: AsyncSession) -> None:
    """A token that was never issued or already expired is rejected."""
    service = TelegramLinkService(dbsession, FakeLinkStore())
    with pytest.raises(NotFoundError):
        await service.link_telegram_by_token("missing", _TG_ID)


async def test_token_of_inactive_or_deleted_user_is_not_found(
    dbsession: AsyncSession,
) -> None:
    """A token whose user is inactive or gone does not bind anything."""
    fam = await make_family(dbsession)
    store = FakeLinkStore()
    service = TelegramLinkService(dbsession, store)
    token = await _link(service, store, actor_for(fam.parent))
    fam.parent.is_active = False
    await dbsession.flush()
    with pytest.raises(NotFoundError):
        await service.link_telegram_by_token(token, _TG_ID)
    await store.set_with_ttl("tglink:ghost", str(uuid.uuid4()), 60)
    with pytest.raises(NotFoundError):
        await service.link_telegram_by_token("ghost", _TG_ID)


async def test_account_bound_to_another_user_conflicts(
    dbsession: AsyncSession,
) -> None:
    """A Telegram account already bound elsewhere cannot be linked again."""
    fam = await make_family(dbsession)
    fam.owner.telegram_id = _TG_ID
    await dbsession.flush()
    store = FakeLinkStore()
    service = TelegramLinkService(dbsession, store)
    token = await _link(service, store, actor_for(fam.parent))
    with pytest.raises(ConflictError):
        await service.link_telegram_by_token(token, _TG_ID)
    assert fam.parent.telegram_id is None
    assert f"tglink:{token}" in store.values


async def test_user_can_rebind_to_a_new_account(dbsession: AsyncSession) -> None:
    """Linking again replaces the user's previous Telegram account."""
    fam = await make_family(dbsession)
    fam.parent.telegram_id = _TG_ID
    await dbsession.flush()
    store = FakeLinkStore()
    service = TelegramLinkService(dbsession, store)
    token = await _link(service, store, actor_for(fam.parent))
    await service.link_telegram_by_token(token, _OTHER_TG_ID)
    assert fam.parent.telegram_id == _OTHER_TG_ID
