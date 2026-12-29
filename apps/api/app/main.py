from __future__ import annotations

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.core.config import ALLOWED_ORIGINS, ensure_directories
from app.ingestion.service import cleanup_expired_workspaces
from app.storage.db import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    ensure_directories()
    init_db()
    cleanup_expired_workspaces()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="Codebase Archaeologist API",
        version="0.1.0",
        description="Deterministic repository structure, symbol, and dependency graph analysis API.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_credentials="*" not in ALLOWED_ORIGINS,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/", tags=["meta"])
    def root() -> dict[str, str]:
        return {
            "service": "codebase-archaeologist-api",
            "status": "ok",
            "health": "/api/health",
            "docs": "/docs",
        }

    app.include_router(router)
    return app


app = create_app()
