"""DriftGuard configuration management.

Loads settings from environment variables and .env files using pydantic-settings.
All settings use the DRIFTGUARD_ prefix for namespace isolation.

Usage:
    from driftguard.shared.config import get_settings

    settings = get_settings()
    print(settings.data_path)
"""

from __future__ import annotations

from functools import lru_cache
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables.

    All environment variables are prefixed with DRIFTGUARD_ to avoid
    collisions with other applications. For example:
        DRIFTGUARD_DATA_PATH=../input-data/3w_dataset
        DRIFTGUARD_CONFIDENCE_THRESHOLD=0.7

    Settings are loaded in order of precedence:
        1. Environment variables (highest priority)
        2. .env file
        3. Default values (lowest priority)
    """

    model_config = SettingsConfigDict(
        env_prefix="DRIFTGUARD_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Data Configuration ---
    data_path: str = "../input-data/3w_dataset"
    """Path to the 3W dataset directory (Petrobras well event data)."""

    # --- Model Configuration ---
    confidence_threshold: float = 0.7
    """Minimum confidence score (0.0-1.0) to trigger anomaly alerts."""

    # --- Pipeline Configuration ---
    escalation_enabled: bool = True
    """Whether to enable human-in-the-loop escalation for critical events."""

    # --- Logging ---
    log_level: str = "INFO"
    """Application log level: DEBUG, INFO, WARNING, ERROR, CRITICAL."""

    # --- External Services ---
    openai_api_key: Optional[str] = None
    """OpenAI API key for LLM-powered agent reasoning. Optional."""


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Get cached application settings singleton.

    Returns a single shared Settings instance for the application lifetime.
    Uses lru_cache to ensure the .env file is only read once.

    Returns:
        Settings: The application configuration instance.
    """
    return Settings()
