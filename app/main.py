"""FastAPI application factory and process entry point."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app import __version__
from app.api.router import api_router
from app.api.routes import demo, health
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware, request_id_context

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level, json_logs=settings.is_production)
    logger.info(
        "Starting %s v%s (environment=%s)",
        settings.app_name,
        __version__,
        settings.environment,
    )
    yield
    logger.info("Shutting down %s", settings.app_name)


async def _handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    content: dict[str, object] = {
        "error": {
            "code": exc.code,
            "message": exc.message,
            "request_id": request_id_context.get(),
        }
    }
    if exc.details is not None:
        content["error"]["details"] = exc.details  # type: ignore[index]
    return JSONResponse(
        status_code=exc.status_code,
        content=jsonable_encoder(content),
        headers=exc.headers,
    )


async def _handle_validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    # Deliberately omit the raw input echo: it can contain passwords.
    details = [
        {
            "field": ".".join(str(part) for part in error["loc"]),
            "message": error["msg"],
            "type": error["type"],
        }
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "request_validation_error",
                "message": "Request validation failed.",
                "details": details,
                "request_id": request_id_context.get(),
            }
        },
    )


async def _handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    # Log the full exception for operators, but return a generic body so
    # tracebacks and driver details never reach clients.
    logger.error(
        "Unhandled error on %s %s",
        request.method,
        request.url.path,
        exc_info=exc,
    )
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "internal_error",
                "message": "An unexpected error occurred.",
                "request_id": request_id_context.get(),
            }
        },
    )


def create_app() -> FastAPI:
    settings = get_settings()

    if (
        settings.is_production
        and settings.jwt_secret_key == "dev-only-change-me-please-use-32-bytes-minimum"
    ):
        raise RuntimeError(
            "JWT_SECRET_KEY must be configured with a strong secret in production."
        )

    application = FastAPI(
        title=settings.app_name,
        version=__version__,
        description=(
            "Backend API for managing the insurance claim lifecycle: "
            "customers, policies, claims, review workflow, audit trail, "
            "duplicate detection and reporting."
        ),
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    application.add_exception_handler(AppError, _handle_app_error)  # type: ignore[arg-type]
    application.add_exception_handler(
        RequestValidationError,
        _handle_validation_error,  # type: ignore[arg-type]
    )
    application.add_exception_handler(Exception, _handle_unexpected_error)
    application.add_middleware(RequestContextMiddleware)

    application.include_router(health.router)
    application.include_router(demo.router)
    application.include_router(api_router, prefix=settings.api_v1_prefix)

    @application.get("/", include_in_schema=False)
    def index() -> dict[str, str]:
        return {
            "service": settings.app_name,
            "version": __version__,
            "docs": "/docs",
            "health": "/health",
        }

    return application


app = create_app()
