"""Route class refusing oversized request bodies before they are read."""

from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import HTTPException, UploadFile, status
from fastapi.routing import APIRoute
from starlette.requests import Request
from starlette.responses import Response

from app.config.settings import settings

_MB = 1024 * 1024
# Multipart framing and form fields add a little to the file itself.
_SLACK = _MB


class UploadLimitRoute(APIRoute):
    """Answers 413 when Content-Length exceeds the upload limit plus slack."""

    def get_route_handler(
        self,
    ) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        """
        Wrap the route handler with the Content-Length check.

        :return: handler that checks the header before parsing the body.
        """
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            length = request.headers.get("content-length", "")
            if length.isdigit() and int(length) > (
                settings.max_upload_mb * _MB + _SLACK
            ):
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail="request body is too large",
                )
            return await original(request)

        return handler


async def read_limited(file: UploadFile, limit: int) -> bytes:
    """
    Read an upload, refusing it as soon as it exceeds the limit.

    :param file: uploaded file.
    :param limit: maximum size in bytes.
    :raises HTTPException: 413 if the file is larger than the limit.
    :return: file content.
    """
    chunks: list[bytes] = []
    size = 0
    while chunk := await file.read(_MB):
        size += len(chunk)
        if size > limit:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="file is too large",
            )
        chunks.append(chunk)
    return b"".join(chunks)

