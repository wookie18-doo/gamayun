from fastapi import APIRouter, Depends, Response

from app.api.dependencies.content import get_file_service
from app.services.file_service import FileService

router = APIRouter()

_INLINE_TYPES = frozenset(
    {"image/png", "image/jpeg", "image/gif", "image/webp", "application/pdf"}
)


@router.get("/files/{key:path}", tags=["files"])
async def serve_file(
    key: str,
    exp: int,
    sig: str,
    service: FileService = Depends(get_file_service),
) -> Response:
    """
    Serve a stored file to the holder of a valid signed link.

    The signature is the only authorization. Links are built only for files
    the requester was allowed to read.

    :param key: storage key.
    :param exp: link expiry, unix seconds.
    :param sig: hex signature of the key and expiry.
    :param service: file service.
    :return: the file content with safe headers.
    """
    data, content_type = await service.read_signed(key, exp, sig)
    disposition = "inline" if content_type in _INLINE_TYPES else "attachment"
    return Response(
        content=data,
        media_type=content_type,
        headers={
            "Content-Disposition": disposition,
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Cache-Control": "private, max-age=300",
            "X-Content-Type-Options": "nosniff",
        },
    )
