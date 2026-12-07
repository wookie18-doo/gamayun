import os
from pathlib import Path

import pytest

from app.libs.storage.errors import StorageError, StorageNotFoundError
from app.libs.storage.local import LocalStorage


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorage:
    """Local storage under a temp dir with a signing secret."""
    return LocalStorage(tmp_path / "files", sign_secret="secret")  # noqa: S106


async def test_put_get_exists_delete(storage: LocalStorage) -> None:
    """Put get exists delete."""
    await storage.put("a/b/c.png", b"data", "image/png")

    assert await storage.exists("a/b/c.png")
    assert await storage.get("a/b/c.png") == b"data"

    await storage.delete("a/b/c.png")

    assert not await storage.exists("a/b/c.png")


async def test_delete_missing_is_noop(storage: LocalStorage) -> None:
    """Delete missing is noop."""
    await storage.delete("missing.bin")


async def test_get_missing_raises(storage: LocalStorage) -> None:
    """Get missing raises."""
    with pytest.raises(StorageNotFoundError):
        await storage.get("missing.bin")


@pytest.mark.parametrize("key", ["../evil", "a/../../evil", "/etc/passwd", "", "."])
async def test_traversal_rejected(storage: LocalStorage, key: str) -> None:
    """Traversal rejected."""
    with pytest.raises(StorageError):
        await storage.put(key, b"x", "text/plain")
    with pytest.raises(StorageError):
        await storage.get(key)


async def test_presign_roundtrip_verifies(storage: LocalStorage) -> None:
    """Presign roundtrip verifies."""
    token = await storage.presign("a/b.png", 60)

    key, exp, sig = LocalStorage.parse_token(token)

    assert token.startswith("local:a/b.png?exp=")
    assert key == "a/b.png"
    assert storage.verify(key, exp, sig)


async def test_verify_rejects_tampering(storage: LocalStorage) -> None:
    """Verify rejects tampering."""
    key, exp, sig = LocalStorage.parse_token(await storage.presign("a.png", 60))

    assert not storage.verify("b.png", exp, sig)
    assert not storage.verify(key, exp + 1, sig)
    assert not storage.verify(key, exp, "0" * len(sig))


async def test_verify_rejects_expired(storage: LocalStorage) -> None:
    """Verify rejects expired."""
    key, exp, sig = LocalStorage.parse_token(await storage.presign("a.png", 60))

    assert storage.verify(key, exp, sig, now=exp)
    assert not storage.verify(key, exp, sig, now=exp + 1)


async def test_verify_rejects_other_secret(
    tmp_path: Path,
    storage: LocalStorage,
) -> None:
    """Verify rejects other secret."""
    key, exp, sig = LocalStorage.parse_token(await storage.presign("a.png", 60))
    other = LocalStorage(tmp_path / "files", sign_secret="another")  # noqa: S106

    assert not other.verify(key, exp, sig)


async def test_presign_without_secret_fails(tmp_path: Path) -> None:
    """Presign without secret fails."""
    with pytest.raises(StorageError):
        await LocalStorage(tmp_path).presign("a.png", 60)


def test_parse_token_rejects_garbage() -> None:
    """Parse token rejects garbage."""
    with pytest.raises(StorageError):
        LocalStorage.parse_token("http://example.com")
    with pytest.raises(StorageError):
        LocalStorage.parse_token("local:a.png?exp=abc&sig=x")


async def test_verify_non_ascii_signature_is_false(storage: LocalStorage) -> None:
    """Verify non ascii signature is false."""
    key, exp, _ = LocalStorage.parse_token(await storage.presign("a.png", 60))

    assert not storage.verify(key, exp, "\u00e9" * 64)


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
async def test_get_os_error_maps_to_storage_error(
    tmp_path: Path,
) -> None:
    """Get os error maps to storage error."""
    root = tmp_path / "files"
    storage = LocalStorage(root)
    (root / "locked.bin").parent.mkdir(parents=True)
    (root / "locked.bin").write_bytes(b"x")
    (root / "locked.bin").chmod(0)

    try:
        with pytest.raises(StorageError) as info:
            await storage.get("locked.bin")
    finally:
        (root / "locked.bin").chmod(0o600)

    assert not isinstance(info.value, StorageNotFoundError)
