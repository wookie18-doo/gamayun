import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api.error_handlers import register_error_handlers
from app.services.errors import (
    ConflictError,
    DomainError,
    NotFoundError,
    PermissionDenied,
    ServiceUnavailableError,
    ValidationError,
)


@pytest.mark.parametrize(
    ("error", "status_code", "detail"),
    [
        (PermissionDenied("nope"), 403, "nope"),
        (NotFoundError("child"), 404, "child not found"),
        (ConflictError("dup"), 409, "dup"),
        (ValidationError("bad"), 422, "bad"),
        (ServiceUnavailableError("later"), 503, "later"),
    ],
)
async def test_domain_errors_map_to_http(
    error: DomainError, status_code: int, detail: str
) -> None:
    """Each domain error is rendered with its status and detail."""
    application = FastAPI()
    register_error_handlers(application)

    @application.get("/boom")
    async def boom() -> None:
        raise error

    async with AsyncClient(
        transport=ASGITransport(application), base_url="http://test"
    ) as ac:
        response = await ac.get("/boom")

    assert response.status_code == status_code
    assert response.json() == {"detail": detail}
