"""DriftGuard application entry point.

Runs the DriftGuard API server using uvicorn.

Usage:
    python -m driftguard.main
    # or
    python driftguard/main.py
"""

from __future__ import annotations

import uvicorn

from driftguard.api.app import create_app

app = create_app()


def run() -> None:
    """Run the DriftGuard API server."""
    uvicorn.run(
        "driftguard.main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        log_level="info",
    )


if __name__ == "__main__":
    run()
