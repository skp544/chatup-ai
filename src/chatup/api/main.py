from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from chatup.agents.runtime import AppRuntime
from chatup.api.routers import auth, chat, health, memory, threads
from chatup.config.settings import get_settings
from chatup.repositories import create_pool


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncGenerator[None]:
    """Hold the connection pool and agent runtime open while the app runs."""
    with create_pool() as pool:
        runtime = AppRuntime.create_app_runtime(get_settings())
        application.state.pool = pool
        application.state.runtime = runtime
        try:
            yield
        finally:
            runtime.close()


def create_app() -> FastAPI:
    application = FastAPI(title="ChatUp API", version="0.1.0", lifespan=lifespan)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(health.router)
    application.include_router(auth.router)
    application.include_router(chat.router)
    application.include_router(memory.router)
    application.include_router(threads.router)
    return application


app = create_app()


def run() -> None:
    import uvicorn

    uvicorn.run("chatup.api.main:app", host="0.0.0.0", port=8000, reload=True)
