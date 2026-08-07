"""DriftGuard Dashboard Process Logger.

Provides a session-state-backed logger for the Streamlit dashboard,
tracking all pipeline execution steps with timestamps and severity levels.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

import streamlit as st


class LogLevel(str, Enum):
    """Log entry severity levels."""

    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    SUCCESS = "SUCCESS"


@dataclass
class LogEntry:
    """Single log entry with metadata."""

    timestamp: str
    level: LogLevel
    agent: str
    message: str


class ProcessLogger:
    """Session-state-backed process logger for the dashboard.

    Stores all log entries in st.session_state so they persist
    across Streamlit reruns within the same session.

    Usage:
        logger = ProcessLogger()
        logger.info("Orchestrator", "Pipeline started")
        logger.success("Sentinel", "Detected 5 anomalies")
    """

    SESSION_KEY = "driftguard_process_logs"

    def __init__(self) -> None:
        """Initialize logger, creating session state storage if needed."""
        if self.SESSION_KEY not in st.session_state:
            st.session_state[self.SESSION_KEY] = []

    def _add_entry(self, level: LogLevel, agent: str, message: str) -> None:
        """Add a log entry to session state."""
        entry = LogEntry(
            timestamp=datetime.now(tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
            level=level,
            agent=agent,
            message=message,
        )
        st.session_state[self.SESSION_KEY].append(entry)

    def info(self, agent: str, message: str) -> None:
        """Log an informational message."""
        self._add_entry(LogLevel.INFO, agent, message)

    def warning(self, agent: str, message: str) -> None:
        """Log a warning message."""
        self._add_entry(LogLevel.WARNING, agent, message)

    def error(self, agent: str, message: str) -> None:
        """Log an error message."""
        self._add_entry(LogLevel.ERROR, agent, message)

    def success(self, agent: str, message: str) -> None:
        """Log a success message."""
        self._add_entry(LogLevel.SUCCESS, agent, message)

    def clear(self) -> None:
        """Clear all log entries."""
        st.session_state[self.SESSION_KEY] = []

    def get_logs(self) -> list[LogEntry]:
        """Get all log entries."""
        return st.session_state.get(self.SESSION_KEY, [])

    def export_logs(self) -> str:
        """Export all logs as a formatted text string.

        Returns:
            Formatted text suitable for saving to a file.
        """
        lines = []
        lines.append("=" * 72)
        lines.append("DriftGuard Pipeline Process Log")
        lines.append(f"Exported: {datetime.now(tz=timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}")
        lines.append("=" * 72)
        lines.append("")

        for entry in self.get_logs():
            lines.append(
                f"[{entry.timestamp}] [{entry.level.value:8s}] [{entry.agent:14s}] {entry.message}"
            )

        lines.append("")
        lines.append("=" * 72)
        lines.append(f"Total entries: {len(self.get_logs())}")
        return "\n".join(lines)
