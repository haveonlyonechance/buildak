from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.health import router as health_router
from app.api.listings import router as listings_router
from app.api.search import router as search_router
from app.api.swipe import router as swipe_router
from app.core.config import settings
from app.core.database import engine, parsers_engine
from app.core.logger import setup_logging
from app.services.ai_service import close_ai_client


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    setup_logging(level="DEBUG" if settings.debug else "INFO")
    try:
        yield
    finally:
        await close_ai_client()
        await engine.dispose()
        await parsers_engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=settings.cors_allow_methods,
        allow_headers=["Authorization", "Content-Type"],
    )

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(search_router)
    app.include_router(listings_router)
    app.include_router(swipe_router)

    return app


app = create_app()
