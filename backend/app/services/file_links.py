"""Turns storage keys into links a client can fetch."""

from collections.abc import Iterable
from urllib.parse import quote

from app.libs.storage.errors import StorageError
from app.libs.storage.local import LocalStorage
from app.libs.storage.protocol import Storage
from app.services.errors import ServiceUnavailableError

_LOCAL_PREFIX = "local:"


class FileLinks:
    """
    Builds temporary links to stored files.

    Services return storage keys; the API layer asks this class for links.
    A local-storage token becomes a path of the files route under
    ``base_path`` with ``exp`` and ``sig`` query parameters. Any other
    backend (S3) already presigns to a direct URL, which is passed through.
    """

    def __init__(self, storage: Storage, base_path: str, ttl_s: int = 3600) -> None:
        """
        Create the helper.

        :param storage: storage the keys live in.
        :param base_path: URL path of the files route, without trailing slash.
        :param ttl_s: link lifetime in seconds.
        """
        self._storage = storage
        self._base_path = base_path.rstrip("/")
        self._ttl_s = ttl_s

    async def url_for(self, key: str) -> str:
        """
        Build a signed link to a file.

        :param key: storage key.
        :raises ServiceUnavailableError: if the storage cannot sign links.
        :return: a relative URL for local storage, a direct URL otherwise.
        """
        try:
            token = await self._storage.presign(key, self._ttl_s)
        except StorageError as exc:
            raise ServiceUnavailableError("file links are not configured") from exc
        if not token.startswith(_LOCAL_PREFIX):
            return token
        file_key, exp, sig = LocalStorage.parse_token(token)
        return f"{self._base_path}/{quote(file_key, safe='/')}?exp={exp}&sig={sig}"

    async def urls_for(self, keys: Iterable[str]) -> list[str]:
        """
        Build signed links for several files, keeping their order.

        :param keys: storage keys.
        :return: one link per key.
        """
        return [await self.url_for(key) for key in keys]
