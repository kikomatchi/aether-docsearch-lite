from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.concurrency import run_in_threadpool

from app.config import Settings
from app.database import Database


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        active_settings = settings if settings is not None else Settings.from_env()
        database = Database(active_settings.database_path)
        await run_in_threadpool(database.initialize)
        application.state.settings = active_settings
        application.state.database = database
        yield

    return FastAPI(
        title="DocSearch Lite",
        version="1.0.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
    )


app = create_app()
