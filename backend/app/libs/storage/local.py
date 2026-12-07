import asyncio
import hashlib
import hmac
import time
from pathlib import Path

from app.libs.storage.errors import StorageError, StorageNotFoundError

_TOKEN_PREFIX = "local:"  # noqa: S105


class LocalStorage:
    """
    Storage on the local filesystem under a root directory.

    ``presign`` returns ``local:<key>?exp=<unix>&sig=<hex>``; the API checks
    such a token with :meth:`verify` before serving the file.
    """

    def __init__(self, root: Path, sign_secret: str = "") -> None:
        """
        Create the storage.

        :param root: directory all keys live under.
        :param sign_secret: secret for HMAC signing of presigned tokens.
        """
        self._root = root.resolve()
        self._secret = sign_secret

    def _path(self, key: str) -> Path:
        """
        Resolve a key to a path inside the root.

        :param key: object key.
        :raises StorageError: if the key is empty or escapes the root.
        :return: absolute path.
        """
        if not key or "\x00" in key:
            raise StorageError(f"invalid storage key: {key!r}")
        path = (self._root / key).resolve()
        if path == self._root or not path.is_relative_to(self._root):
            raise StorageError(f"storage key escapes root: {key!r}")
        return path

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        """
        Write an object to disk.

        :param key: object key.
        :param data: object content.
        :param content_type: MIME type (not persisted locally).
        """
        path = self._path(key)

        def _write() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

        await asyncio.to_thread(_write)

    async def get(self, key: str) -> bytes:
        """
        Read an object from disk.

        :param key: object key.
        :raises StorageNotFoundError: if the object does not exist.
        :return: object content.
        """
        path = self._path(key)
        try:
            return await asyncio.to_thread(path.read_bytes)
        except (FileNotFoundError, IsADirectoryError) as exc:
            raise StorageNotFoundError(key) from exc
        except OSError as exc:
            raise StorageError(f"cannot read {key}") from exc

    async def delete(self, key: str) -> None:
        """
        Remove an object; a missing key is ignored.

        :param key: object key.
        """
        path = self._path(key)
        await asyncio.to_thread(path.unlink, missing_ok=True)

    async def exists(self, key: str) -> bool:
        """
        Check whether a file exists for the key.

        :param key: object key.
        :return: True if the file exists.
        """
        path = self._path(key)
        return await asyncio.to_thread(path.is_file)

    async def presign(self, key: str, expires_s: int) -> str:
        """
        Build a signed token for the key.

        :param key: object key.
        :param expires_s: token lifetime in seconds.
        :return: ``local:<key>?exp=<unix>&sig=<hex>``.
        """
        self._path(key)
        exp = int(time.time()) + expires_s
        return f"{_TOKEN_PREFIX}{key}?exp={exp}&sig={self._sign(key, exp)}"

    def verify(
        self,
        key: str,
        exp: int,
        sig: str,
        now: float | None = None,
    ) -> bool:
        """
        Check a presigned token's signature and expiry.

        :param key: object key from the token.
        :param exp: expiry (unix seconds) from the token.
        :param sig: hex signature from the token.
        :param now: current unix time, defaults to the system clock.
        :return: True if the signature is valid and not expired.
        """
        current = time.time() if now is None else now
        if current > exp:
            return False
        return hmac.compare_digest(self._sign(key, exp).encode(), sig.encode())

    @staticmethod
    def parse_token(token: str) -> tuple[str, int, str]:
        """
        Split a token made by :meth:`presign` into its parts.

        :param token: ``local:<key>?exp=<unix>&sig=<hex>``.
        :raises StorageError: if the token is malformed.
        :return: key, expiry and signature.
        """
        if not token.startswith(_TOKEN_PREFIX):
            raise StorageError("not a local storage token")
        key, sep, query = token.removeprefix(_TOKEN_PREFIX).rpartition("?")
        parts = dict(item.split("=", 1) for item in query.split("&") if "=" in item)
        if not sep or "exp" not in parts or "sig" not in parts:
            raise StorageError("malformed local storage token")
        try:
            return key, int(parts["exp"]), parts["sig"]
        except ValueError as exc:
            raise StorageError("malformed local storage token") from exc

    def _sign(self, key: str, exp: int) -> str:
        """
        Compute the HMAC signature.

        :param key: object key.
        :param exp: expiry in unix seconds.
        :raises StorageError: if no signing secret is configured.
        :return: hex digest.
        """
        if not self._secret:
            raise StorageError("STORAGE_SIGN_SECRET is not configured")
        message = f"{key}\n{exp}".encode()
        return hmac.new(self._secret.encode(), message, hashlib.sha256).hexdigest()
