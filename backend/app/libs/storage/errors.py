class StorageError(Exception):
    """Raised when a storage backend fails or a key is invalid."""


class StorageNotFoundError(StorageError):
    """Raised when the requested key does not exist."""
