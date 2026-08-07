"""Structured logging setup for DriftGuard.

Configures structlog for consistent, machine-readable JSON log output
across all DriftGuard modules and agents.

Usage:
    from driftguard.shared.logging import get_logger

    logger = get_logger(__name__)
    logger.info("anomaly_detected", severity="CRITICAL", confidence=0.95)
"""

from __future__ import annotations

import logging
import sys

import structlog


def configure_logging(log_level: str = "INFO") -> None:
    """Configure structured logging for the application.

    Sets up structlog with JSON output, timestamp injection, log level
    filtering, and module name processors. Should be called once at
    application startup.

    Args:
        log_level: Minimum log level to emit (DEBUG, INFO, WARNING, ERROR, CRITICAL).
    """
    # Validate log level
    numeric_level = getattr(logging, log_level.upper(), None)
    if not isinstance(numeric_level, int):
        numeric_level = logging.INFO

    # Configure standard library logging as structlog's backend
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=numeric_level,
    )

    # Shared processors for both structlog and stdlib integration
    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.UnicodeDecoder(),
    ]

    # Configure structlog
    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    # Configure formatter for stdlib loggers that go through structlog
    formatter = structlog.stdlib.ProcessorFormatter(
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.JSONRenderer(),
        ],
    )

    # Apply formatter to root handler
    root_logger = logging.getLogger()
    for handler in root_logger.handlers:
        handler.setFormatter(formatter)


def get_logger(module_name: str) -> structlog.stdlib.BoundLogger:
    """Get a structured logger instance bound to a module name.

    Args:
        module_name: Name of the calling module (typically __name__).

    Returns:
        A bound structlog logger with the module name attached.
    """
    return structlog.get_logger(module_name)
