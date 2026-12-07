from pathlib import Path

import pytest

from app.libs.storage.local import LocalStorage
from app.services.file_links import FileLinks
from tests.fakes import FakeStorage

_BASE = "/api/v1/files"


@pytest.fixture
def local(tmp_path: Path) -> LocalStorage:
    """Local storage with a signing secret."""
    return LocalStorage(tmp_path, sign_secret="secret")  # noqa: S106


async def test_local_token_becomes_files_route_url(local: LocalStorage) -> None:
    """A local token is turned into a path of the files route."""
    links = FileLinks(local, _BASE, ttl_s=60)

    url = await links.url_for("pages/a b/1.png")

    path, _, query = url.partition("?")
    assert path == f"{_BASE}/pages/a%20b/1.png"
    params = dict(item.split("=") for item in query.split("&"))
    assert local.verify("pages/a b/1.png", int(params["exp"]), params["sig"])


async def test_other_backends_url_is_passed_through() -> None:
    """A direct URL of a non-local backend is returned unchanged."""
    links = FileLinks(FakeStorage(), _BASE, ttl_s=60)

    assert await links.url_for("k.png") == "fake://k.png?expires=60"


async def test_urls_for_keeps_order(local: LocalStorage) -> None:
    """Several keys give links in the same order."""
    links = FileLinks(local, f"{_BASE}/", ttl_s=60)

    urls = await links.urls_for(["a.png", "b.png"])

    assert [u.split("?")[0] for u in urls] == [f"{_BASE}/a.png", f"{_BASE}/b.png"]
