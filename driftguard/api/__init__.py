"""FastAPI REST gateway for DriftGuard services.

Exports:
    create_app: Factory function to build the FastAPI application.
"""

from driftguard.api.app import create_app

__all__ = ["create_app"]
