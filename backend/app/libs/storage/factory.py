from pathlib import Path

from app.config.settings import StorageSettings
from app.libs.storage.local import LocalStorage
from app.libs.storage.protocol import Storage
from app.libs.storage.s3 import S3Storage


def build_storage(settings: StorageSettings) -> Storage:
    """
    Build the storage backend chosen in settings.

    :param settings: storage settings.
    :return: local or S3 storage.
    """
    if settings.storage_backend == "s3":
        return S3Storage(
            endpoint=settings.s3_endpoint,
            bucket=settings.s3_bucket,
            access_key=settings.s3_key,
            secret_key=settings.s3_secret,
        )
    return LocalStorage(
        Path(settings.storage_path),
        sign_secret=settings.storage_sign_secret,
    )
