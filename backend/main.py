import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from config import get_settings
from middleware.request_context import configure_logging, request_context
from routers import access, assets, auth, extras, insight, operations, organizations, registry, system
from services.notifications import reminder_loop
from utils.errors import AppError

log = logging.getLogger("govasset.app")


def _error(status: int, code: str, message: str, headers=None, **extra) -> JSONResponse:
    return JSONResponse(
        {"detail": {"code": code, "message": message, **extra}}, status_code=status, headers=headers
    )


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()
    docs = settings.environment != "production"
    @asynccontextmanager
    async def lifespan(_: FastAPI):
        task = asyncio.create_task(reminder_loop()) if settings.environment != "test" else None
        yield
        if task:
            task.cancel()

    app = FastAPI(
        lifespan=lifespan,
        title="GovAsset 360 API",
        version="1.0.0",
        docs_url="/api/docs" if docs else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if docs else None,
    )
    app.middleware("http")(request_context)
    if settings.cors_origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type", "X-GovAsset-Client"],
        )

    @app.exception_handler(AppError)
    def app_error(_: Request, exc: AppError):
        return _error(exc.status, exc.code, exc.message, exc.headers)

    @app.exception_handler(RequestValidationError)
    def validation_error(_: Request, exc: RequestValidationError):
        # Never echo submitted values back: they may contain passwords.
        fields = [
            {"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()
        ]
        return _error(422, "validation_error", "Invalid request", fields=fields)

    @app.exception_handler(IntegrityError)
    def integrity_error(_: Request, exc: IntegrityError):
        log.warning("Integrity error: %s", type(exc.orig).__name__)
        return _error(409, "conflict", "The change conflicts with existing data")

    @app.exception_handler(Exception)
    def unhandled(_: Request, exc: Exception):
        log.error("Unhandled error", exc_info=exc)
        return _error(500, "internal_error", "Internal server error")

    routers = (system, auth, organizations, access, registry, assets, operations, insight, extras)
    for router in (module.router for module in routers):
        app.include_router(router, prefix="/api/v1")
    return app


app = create_app()
