"""
Citizen AI Engine — Core FastAPI Application Factory & Lifespan Handler.

Layer:
    Application Entry Point

Responsibility:
    Initializes FastAPI application instance, configures CORS middleware, mounts `/api/v1` routes,
    configures structured logging, and manages startup/shutdown lifespan hooks.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.health import health_router
from app.api.v1.router import api_v1_router
from app.config import get_settings
from app.observability.logging import get_logger, setup_logging

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan context manager for startup and shutdown hooks."""
    settings = get_settings()

    # 1. Startup Setup
    setup_logging(log_level=settings.app.log_level)
    logger.info(
        "application_starting",
        app_name=settings.app.app_name,
        env=settings.app.app_env,
        version=settings.app.app_version,
    )

    yield

    # 2. Shutdown Cleanup
    logger.info("application_shutting_down")


def create_app() -> FastAPI:
    """FastAPI application factory."""
    settings = get_settings()

    app = FastAPI(
        title="Citizen AI Engine",
        description=(
            "AI-Powered Multi-Agent Framework for Multimodal Public Welfare Scheme Discovery "
            "and Automated Application Orchestration"
        ),
        version=settings.app.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # Configure CORS (avoid wildcard + credentials=True browser spec violation)
    cors_origins = settings.app.cors_origin_list
    allow_credentials = "*" not in cors_origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=allow_credentials,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Mount API Routers (plus root-level /health, /liveness, /readiness probes)
    app.include_router(health_router)
    app.include_router(api_v1_router)

    # Root health shortcut
    @app.get("/", include_in_schema=False)
    async def root() -> dict[str, str]:
        return {
            "name": settings.app.app_name,
            "version": settings.app.app_version,
            "status": "running",
            "docs": "/docs",
        }

    return app


app = create_app()
