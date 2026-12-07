from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.services.errors import (
    ConflictError,
    DomainError,
    NotFoundError,
    PermissionDenied,
    RateLimitedError,
    ServiceUnavailableError,
    ValidationError,
)

_STATUS_BY_ERROR: dict[type[DomainError], int] = {
    PermissionDenied: status.HTTP_403_FORBIDDEN,
    NotFoundError: status.HTTP_404_NOT_FOUND,
    ConflictError: status.HTTP_409_CONFLICT,
    ValidationError: status.HTTP_422_UNPROCESSABLE_CONTENT,
    RateLimitedError: status.HTTP_429_TOO_MANY_REQUESTS,
    ServiceUnavailableError: status.HTTP_503_SERVICE_UNAVAILABLE,
}


def _make_handler(
    status_code: int,
) -> Callable[[Request, Exception], Awaitable[JSONResponse]]:
    async def handler(_: Request, exc: Exception) -> JSONResponse:
        message = exc.message if isinstance(exc, DomainError) else str(exc)
        return JSONResponse(status_code=status_code, content={"detail": message})

    return handler


def register_error_handlers(app: FastAPI) -> None:
    """
    Map domain errors to HTTP responses.

    :param app: application to register handlers on.
    """
    for error_type, status_code in _STATUS_BY_ERROR.items():
        app.add_exception_handler(error_type, _make_handler(status_code))
