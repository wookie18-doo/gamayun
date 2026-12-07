"""Recognition of the file types a book can be uploaded as."""

from dataclasses import dataclass

_PDF_MAGIC = b"%PDF-"
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_JPEG_MAGIC = b"\xff\xd8\xff"


@dataclass(frozen=True)
class FileKind:
    """A supported upload type."""

    ext: str
    mime: str
    is_pdf: bool


PDF = FileKind(ext="pdf", mime="application/pdf", is_pdf=True)
PNG = FileKind(ext="png", mime="image/png", is_pdf=False)
JPEG = FileKind(ext="jpg", mime="image/jpeg", is_pdf=False)


def detect_file_kind(data: bytes) -> FileKind | None:
    """
    Recognize a PDF, PNG or JPEG by its leading bytes.

    The client-supplied filename and content type are not trusted.

    :param data: file content.
    :return: the file kind, or ``None`` if it is not supported.
    """
    if data.startswith(_PDF_MAGIC):
        return PDF
    if data.startswith(_PNG_MAGIC):
        return PNG
    if data.startswith(_JPEG_MAGIC):
        return JPEG
    return None
