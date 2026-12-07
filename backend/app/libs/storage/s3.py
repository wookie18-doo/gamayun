from typing import Any

import aioboto3
from botocore.exceptions import BotoCoreError, ClientError

from app.libs.storage.errors import StorageError, StorageNotFoundError

_MISSING_CODES = {"404", "NoSuchKey", "NotFound"}


class S3Storage:
    """Storage on an S3-compatible service."""

    def __init__(
        self,
        *,
        endpoint: str,
        bucket: str,
        access_key: str,
        secret_key: str,
    ) -> None:
        """
        Create the storage.

        :param endpoint: S3 endpoint URL (empty for the AWS default).
        :param bucket: bucket name.
        :param access_key: access key id.
        :param secret_key: secret access key.
        """
        self._session = aioboto3.Session()
        self._bucket = bucket
        self._options: dict[str, Any] = {
            "endpoint_url": endpoint or None,
            "aws_access_key_id": access_key,
            "aws_secret_access_key": secret_key,
        }

    def _client(self) -> Any:
        """
        Open an S3 client context manager.

        :return: async context manager yielding the client.
        """
        return self._session.client("s3", **self._options)

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        """
        Upload an object.

        :param key: object key.
        :param data: object content.
        :param content_type: MIME type of the content.
        :raises StorageError: on backend failure.
        """
        try:
            async with self._client() as s3:
                await s3.put_object(
                    Bucket=self._bucket,
                    Key=key,
                    Body=data,
                    ContentType=content_type,
                )
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(f"s3 put failed for {key}") from exc

    async def get(self, key: str) -> bytes:
        """
        Download an object.

        :param key: object key.
        :raises StorageNotFoundError: if the object does not exist.
        :raises StorageError: on backend failure.
        :return: object content.
        """
        try:
            async with self._client() as s3:
                response = await s3.get_object(Bucket=self._bucket, Key=key)
                return await response["Body"].read()
        except ClientError as exc:
            if _is_missing(exc):
                raise StorageNotFoundError(key) from exc
            raise StorageError(f"s3 get failed for {key}") from exc
        except BotoCoreError as exc:
            raise StorageError(f"s3 get failed for {key}") from exc

    async def delete(self, key: str) -> None:
        """
        Remove an object; S3 ignores missing keys.

        :param key: object key.
        :raises StorageError: on backend failure.
        """
        try:
            async with self._client() as s3:
                await s3.delete_object(Bucket=self._bucket, Key=key)
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(f"s3 delete failed for {key}") from exc

    async def exists(self, key: str) -> bool:
        """
        Check whether an object exists.

        :param key: object key.
        :raises StorageError: on backend failure.
        :return: True if the object exists.
        """
        try:
            async with self._client() as s3:
                await s3.head_object(Bucket=self._bucket, Key=key)
        except ClientError as exc:
            if _is_missing(exc):
                return False
            raise StorageError(f"s3 head failed for {key}") from exc
        except BotoCoreError as exc:
            raise StorageError(f"s3 head failed for {key}") from exc
        return True

    async def presign(self, key: str, expires_s: int) -> str:
        """
        Build a presigned download URL.

        :param key: object key.
        :param expires_s: URL lifetime in seconds.
        :raises StorageError: on backend failure.
        :return: presigned URL.
        """
        try:
            async with self._client() as s3:
                return await s3.generate_presigned_url(
                    "get_object",
                    Params={"Bucket": self._bucket, "Key": key},
                    ExpiresIn=expires_s,
                )
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(f"s3 presign failed for {key}") from exc


def _is_missing(exc: ClientError) -> bool:
    """
    Tell whether a client error means a missing object.

    :param exc: boto client error.
    :return: True for not-found errors.
    """
    return str(exc.response.get("Error", {}).get("Code")) in _MISSING_CODES
