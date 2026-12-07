from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from starlette import status

from app.api.dependencies.content import get_storage
from app.libs.storage.local import LocalStorage
from app.services.errors import (
    PermissionDenied,
    ServiceUnavailableError,
    ValidationError,
)
from app.services.file_links import FileLinks
from app.services.file_service import FileService
from tests.fakes import FakeStorage
from tests.integration.api_helpers import API

_DATA = b"\x89PNG\r\n\x1a\nbytes"


@pytest.fixture
def local(fastapi_app: FastAPI, tmp_path: Path) -> Iterator[LocalStorage]:
    """Local storage under a temp dir used by the files route."""
    storage = LocalStorage(tmp_path / "files", sign_secret="secret")  # noqa: S106
    fastapi_app.dependency_overrides[get_storage] = lambda: storage
    yield storage
    fastapi_app.dependency_overrides.pop(get_storage, None)


async def _signed_path(storage: LocalStorage, key: str, expires_s: int = 60) -> str:
    token = await storage.presign(key, expires_s)
    key, exp, sig = LocalStorage.parse_token(token)
    return f"{API}/files/{key}?exp={exp}&sig={sig}"


async def test_valid_link_serves_bytes_with_content_type(
    client: AsyncClient, local: LocalStorage
) -> None:
    """A link made by FileLinks needs no token and returns the file."""
    await local.put("pages/b1/1.png", _DATA, "image/png")
    url = await FileLinks(local, f"{API}/files").url_for("pages/b1/1.png")

    response = await client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert response.content == _DATA
    assert response.headers["content-type"] == "image/png"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["content-disposition"] == "inline"


async def test_tampered_or_expired_link_is_forbidden(
    client: AsyncClient, local: LocalStorage
) -> None:
    """A wrong signature, another key's signature or an old link give 403."""
    await local.put("a.png", _DATA, "image/png")
    await local.put("b.png", _DATA, "image/png")
    good = await _signed_path(local, "a.png")
    path, _, query = good.partition("?")
    exp = query.split("&")[0]
    sig = query.split("sig=")[1]
    flipped = sig[:-1] + ("0" if sig[-1] != "0" else "1")

    bad_sig = await client.get(f"{path}?{exp}&sig={flipped}")
    other_key = await client.get(good.replace("a.png", "b.png"))
    later_exp = await client.get(f"{path}?exp=9999999999&sig={sig}")
    expired = await client.get(await _signed_path(local, "a.png", expires_s=-10))
    missing_sig = await client.get(f"{path}?{exp}")

    for response in (bad_sig, other_key, later_exp, expired):
        assert response.status_code == status.HTTP_403_FORBIDDEN
    assert missing_sig.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


async def test_missing_file_with_valid_link_is_404(
    client: AsyncClient, local: LocalStorage
) -> None:
    """A valid link to a deleted file answers 404."""
    response = await client.get(await _signed_path(local, "gone.png"))

    assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.parametrize(
    "key", ["../secret", "a/../../secret", "/etc/passwd", "a//b", "a\\b", "./a"]
)
async def test_signed_but_unsafe_key_is_rejected(
    local: LocalStorage, key: str
) -> None:
    """A correctly signed key with path tricks never reaches storage."""
    exp = 9999999999
    sig = local._sign(key, exp)  # noqa: SLF001

    with pytest.raises(ValidationError):
        await FileService(local).read_signed(key, exp, sig)


async def test_unsigned_traversal_is_denied_before_key_checks(
    local: LocalStorage,
) -> None:
    """Without a valid signature the answer is the same for any key."""
    with pytest.raises(PermissionDenied):
        await FileService(local).read_signed("../secret", 9999999999, "0" * 64)


async def test_service_returns_bytes_and_type(local: LocalStorage) -> None:
    """A valid signature gives the content and a guessed content type."""
    await local.put("doc/x.pdf", b"%PDF-1", "application/pdf")
    token = await local.presign("doc/x.pdf", 60)
    key, exp, sig = LocalStorage.parse_token(token)

    data, content_type = await FileService(local).read_signed(key, exp, sig)

    assert (data, content_type) == (b"%PDF-1", "application/pdf")


async def test_headers_inline_for_images_attachment_otherwise(
    client: AsyncClient, local: LocalStorage
) -> None:
    """Only allow-listed types are shown inline; all get a sandbox CSP."""
    await local.put("a.png", _DATA, "image/png")
    await local.put("page.html", b"<script>1</script>", "text/html")
    await local.put("pic.svg", b"<svg/>", "image/svg+xml")

    image = await client.get(await _signed_path(local, "a.png"))
    html = await client.get(await _signed_path(local, "page.html"))
    svg = await client.get(await _signed_path(local, "pic.svg"))

    assert image.headers["content-disposition"] == "inline"
    assert html.headers["content-disposition"] == "attachment"
    assert svg.headers["content-disposition"] == "attachment"
    for response in (image, html, svg):
        assert response.headers["content-security-policy"] == (
            "default-src 'none'; sandbox"
        )
        assert response.headers["x-content-type-options"] == "nosniff"


async def test_missing_sign_secret_is_503(
    client: AsyncClient, fastapi_app: FastAPI, tmp_path: Path
) -> None:
    """Without STORAGE_SIGN_SECRET the route and link builder answer 503."""
    storage = LocalStorage(tmp_path / "files", sign_secret="")
    fastapi_app.dependency_overrides[get_storage] = lambda: storage
    try:
        response = await client.get(f"{API}/files/a.png?exp=9999999999&sig=x")
    finally:
        fastapi_app.dependency_overrides.pop(get_storage, None)

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    with pytest.raises(ServiceUnavailableError):
        await FileLinks(storage, f"{API}/files").url_for("a.png")


async def test_non_local_backend_serves_nothing(
    client: AsyncClient, fastapi_app: FastAPI
) -> None:
    """With S3-style storage the route is not a file server."""
    storage = FakeStorage()
    await storage.put("a.png", _DATA, "image/png")
    fastapi_app.dependency_overrides[get_storage] = lambda: storage
    try:
        response = await client.get(f"{API}/files/a.png?exp=9999999999&sig=x")
    finally:
        fastapi_app.dependency_overrides.pop(get_storage, None)

    assert response.status_code == status.HTTP_404_NOT_FOUND
