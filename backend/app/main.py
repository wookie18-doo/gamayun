from fastapi import FastAPI

from app.api.error_handlers import register_error_handlers
from app.api.middlewares.auth import AuthMiddleware
from app.api.router import api_router
from app.lifespan import lifespan_setup
from app.log import configure_logging

configure_logging()

app = FastAPI(
    title="gamayun",
    lifespan=lifespan_setup,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)
# Resolves request.state.user for every request.
app.add_middleware(AuthMiddleware)

# Main router for the API.
app.include_router(router=api_router, prefix="/api")

register_error_handlers(app)
