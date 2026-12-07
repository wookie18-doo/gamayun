"""Validation of pictures a parent uploads for an exercise."""

import io
from collections.abc import Sequence
from dataclasses import dataclass

from PIL import Image

from app.services.errors import ValidationError

MAX_FILES = 5
_FORMATS = {
    "PNG": ("image/png", ".png"),
    "JPEG": ("image/jpeg", ".jpg"),
    # Phone cameras save multi-frame JPEGs, which Pillow reports as MPO
    "MPO": ("image/jpeg", ".jpg"),
    "WEBP": ("image/webp", ".webp"),
}


@dataclass(frozen=True)
class MediaUpload:
    """A checked picture ready to be stored."""

    data: bytes
    mime: str
    suffix: str


def prepare_uploads(files: Sequence[bytes], max_bytes: int) -> list[MediaUpload]:
    """
    Check uploaded pictures; the type comes from the bytes, not the client.

    :param files: file contents in the order they were sent.
    :param max_bytes: size limit of one file.
    :raises ValidationError: if there are none or too many files, a file is too
        large, or is not a readable PNG, JPEG or WEBP image.
    :return: the checked pictures in the same order.
    """
    if not files:
        raise ValidationError("send at least one picture")
    if len(files) > MAX_FILES:
        raise ValidationError(f"at most {MAX_FILES} pictures are allowed")
    return [_check(data, max_bytes) for data in files]


def _check(data: bytes, max_bytes: int) -> MediaUpload:
    if len(data) > max_bytes:
        raise ValidationError("a picture is too large")
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.verify()
            kind = _FORMATS.get(image.format or "")
    except Exception as exc:
        raise ValidationError("a file is not a readable image") from exc
    if kind is None:
        raise ValidationError("only PNG, JPEG and WEBP pictures are allowed")
    return MediaUpload(data=data, mime=kind[0], suffix=kind[1])
