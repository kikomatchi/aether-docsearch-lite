import logging
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException

from app.config import Settings
from app.database import Database
from app.errors import ServiceError
from app.routes import router

logger = logging.getLogger(__name__)


def error_response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


async def handle_service_error(_request: Request, error: ServiceError) -> JSONResponse:
    return error_response(error.status_code, error.code, error.message)


async def handle_validation_error(_request: Request, error: RequestValidationError) -> JSONResponse:
    locations = {tuple(issue["loc"]) for issue in error.errors()}
    if ("query", "q") in locations:
        return error_response(422, "MISSING_QUERY", "Provide the q search query parameter.")
    if ("query", "k") in locations:
        return error_response(422, "INVALID_TOP_K", "k must be an integer within the allowed range.")
    return error_response(422, "INVALID_REQUEST", "The request could not be validated.")


async def handle_http_error(_request: Request, error: HTTPException) -> JSONResponse:
    response = error_response(error.status_code, "HTTP_ERROR", HTTPStatus(error.status_code).phrase)
    if error.headers:
        response.headers.update(error.headers)
    return response


async def handle_database_error(_request: Request, error: sqlite3.Error) -> JSONResponse:
    logger.warning("SQLite operation failed (%s)", getattr(error, "sqlite_errorname", type(error).__name__))
    return error_response(503, "DATABASE_UNAVAILABLE", "The document index is unavailable.")


async def handle_unexpected_error(_request: Request, error: Exception) -> JSONResponse:
    logger.error("Unexpected request failure (%s)", type(error).__name__)
    return error_response(500, "INTERNAL_ERROR", "An unexpected error occurred.")


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        active_settings = settings if settings is not None else Settings.from_env()
        database = Database(active_settings.database_path)
        await run_in_threadpool(database.initialize)
        application.state.settings = active_settings
        application.state.database = database
        yield

    application = FastAPI(
        title="DocSearch Lite",
        version="1.0.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
    )
    application.include_router(router)
    application.add_exception_handler(ServiceError, handle_service_error)
    application.add_exception_handler(RequestValidationError, handle_validation_error)
    application.add_exception_handler(HTTPException, handle_http_error)
    application.add_exception_handler(sqlite3.Error, handle_database_error)
    application.add_exception_handler(Exception, handle_unexpected_error)
    return application


app = create_app()
