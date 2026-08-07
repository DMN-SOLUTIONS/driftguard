"""DriftGuard FastAPI application factory.

Creates and configures the FastAPI application with CORS middleware,
routes, and startup events.

Usage:
    from driftguard.api.app import create_app

    app = create_app()
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from driftguard.api.routes import router
from driftguard.orchestrator.orchestrator import DriftGuardOrchestrator
from driftguard.shared.config import get_settings
from driftguard.shared.logging import configure_logging, get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager.

    Initializes the orchestrator on startup and performs cleanup on shutdown.
    """
    settings = get_settings()
    configure_logging(log_level=settings.log_level)

    logger.info(
        "driftguard_starting",
        data_path=settings.data_path,
        confidence_threshold=settings.confidence_threshold,
        escalation_enabled=settings.escalation_enabled,
    )

    # Initialize the orchestrator and attach to app state
    orchestrator = DriftGuardOrchestrator(config=settings)
    app.state.orchestrator = orchestrator

    logger.info("driftguard_ready")
    yield

    # Shutdown
    logger.info("driftguard_shutting_down")


def create_app() -> FastAPI:
    """Create and configure the DriftGuard FastAPI application.

    Builds the FastAPI app with:
    - CORS middleware for cross-origin requests
    - API routes for pipeline operations
    - Lifespan management for orchestrator initialization
    - OpenAPI documentation

    Returns:
        Configured FastAPI application instance.
    """
    app = FastAPI(
        title="DriftGuard API",
        description=(
            "Agentic Anomaly Detection for Oil & Gas Operations. "
            "DriftGuard uses a multi-agent pipeline to detect, diagnose, "
            "and prescribe remediation for anomalies in offshore well sensor data, "
            "while continuously monitoring regulatory compliance."
        ),
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    # CORS middleware - allow all origins in development
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Include API routes
    app.include_router(router, prefix="/api/v1")

    return app
