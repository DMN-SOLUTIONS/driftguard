"""DriftGuard shared utilities and configuration.

Provides common infrastructure used across all agents:
    - Configuration management (config.py)
    - Domain schemas (schemas/)
    - Data loading utilities (data_loader.py)
    - Structured logging (logging.py)
"""

from driftguard.shared.config import get_settings

__all__ = ["get_settings"]
