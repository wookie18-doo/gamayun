import mimetypes

from app.libs.storage.errors import StorageError, StorageNotFoundError
from app.libs.storage.local import LocalStorage
from app.libs.storage.protocol import Storage
from app.services.errors import (
    NotFoundError,
    PermissionDenied,
    ServiceUnavailableError,
    ValidationError,
)

_FALLBACK_TYPE = "application/octet-stream"


class FileService:
    """
    Serves stored files to holders of a signed link.

    The signature is the only authorization: whoever has a link made by
    ``FileLinks`` may read the file until it expires. Only local storage is
    served here; an S3 backend hands out direct URLs instead.
    """

    def __init__(self, storage: Storage) -> None:
        self.storage = storage

    async def read_signed(self, key: str, exp: int, sig: str) -> tuple[bytes, str]:
        """
        Read a file after checking its signed link.

        :param key: storage key from the URL.
        :param exp: link expiry, unix seconds.
        :param sig: hex signature of the key and expiry.
        :raises NotFoundError: if the backend serves no files or the file is gone.
        :raises ServiceUnavailableError: if signing is not configured.
        :raises PermissionDenied: if the signature is wrong or expired.
        :raises ValidationError: if the signed key is not a plain relative path.
        :return: file content and its content type.
        """
        if not isinstance(self.storage, LocalStorage):
            raise NotFoundError("file")
        try:
            valid = self.storage.verify(key, exp, sig)
        except StorageError as exc:
            raise ServiceUnavailableError("file links are not configured") from exc
        if not valid:
            raise PermissionDenied("invalid or expired link")
        if not self._is_safe_key(key):
            raise ValidationError("invalid file key")
        try:
            data = await self.storage.get(key)
        except StorageNotFoundError as exc:
            raise NotFoundError("file") from exc
        return data, mimetypes.guess_type(key)[0] or _FALLBACK_TYPE

    @staticmethod
    def _is_safe_key(key: str) -> bool:
        if not key or "\x00" in key or "\\" in key:
            return False
        return all(part not in {"", ".", ".."} for part in key.split("/"))
