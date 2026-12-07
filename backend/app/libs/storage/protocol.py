from typing import Protocol


class Storage(Protocol):
    """Binary object storage addressed by string keys."""

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        """
        Store an object, replacing any existing one.

        :param key: object key.
        :param data: object content.
        :param content_type: MIME type of the content.
        """

    async def get(self, key: str) -> bytes:
        """
        Read an object.

        :param key: object key.
        """

    async def delete(self, key: str) -> None:
        """
        Remove an object; a missing key is not an error.

        :param key: object key.
        """

    async def exists(self, key: str) -> bool:
        """
        Check whether an object exists.

        :param key: object key.
        """

    async def presign(self, key: str, expires_s: int) -> str:
        """
        Build a temporary link to an object.

        :param key: object key.
        :param expires_s: link lifetime in seconds.
        """
