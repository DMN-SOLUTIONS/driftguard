"""Validate explicit industrial channel mappings before constructing sensor readings."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from driftguard.shared.schemas.events import SensorReading

# These are the units required by SensorReading. No implicit conversions.
CHANNEL_UNITS = {
    "p_pdg": "kgf/cm2",
    "p_tpt": "kgf/cm2",
    "t_tpt": "degC",
    "p_mon_ckp": "kgf/cm2",
    "t_jus_ckp": "degC",
    "p_jus_ckgl": "kgf/cm2",
    "t_jus_ckgl": "degC",
    "qgl": "m3/d",
}


@dataclass(frozen=True)
class Channel:
    """A topic or node identifier and its explicitly configured engineering unit."""

    address: str
    unit: str


def validate_mapping(channels: Mapping[str, Channel]) -> None:
    """Require every model channel exactly once, with its expected unit."""
    if set(channels) != set(CHANNEL_UNITS):
        raise ValueError("Mapping must contain exactly the SensorReading channels")
    addresses = set()
    for name, channel in channels.items():
        if not channel.address or channel.address in addresses:
            raise ValueError("Channel addresses must be nonempty and unique")
        if channel.unit != CHANNEL_UNITS[name]:
            raise ValueError(f"Unexpected unit for {name}")
        addresses.add(channel.address)


def utc_timestamp(value: datetime | str) -> datetime:
    """Parse an explicit timezone-aware timestamp and normalize it to UTC."""
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("A timezone-aware source timestamp is required")
    return value.astimezone(UTC)


def numeric_value(value: Any) -> float:
    """Reject missing, boolean and nonfinite sensor values."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Sensor value must be numeric")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("Sensor value must be finite")
    return result


def require_fresh(timestamp: datetime, max_age_seconds: float) -> None:
    """Reject stale or implausibly future-dated live data."""
    if not math.isfinite(max_age_seconds) or max_age_seconds <= 0:
        raise ValueError("Maximum age must be finite and positive")
    age = (datetime.now(UTC) - utc_timestamp(timestamp)).total_seconds()
    if age > max_age_seconds or age < -5:
        raise ValueError("Source timestamp is stale or in the future")


def reading_from_values(
    values: Mapping[str, Any], timestamps: Mapping[str, datetime], max_skew_seconds: float
) -> SensorReading:
    """Build a complete reading only when source timestamps are sufficiently close."""
    if set(values) != set(CHANNEL_UNITS) or set(timestamps) != set(CHANNEL_UNITS):
        raise ValueError("Incomplete sensor snapshot")
    if not math.isfinite(max_skew_seconds) or max_skew_seconds < 0:
        raise ValueError("Invalid timestamp tolerance")
    times = [utc_timestamp(t) for t in timestamps.values()]
    if (max(times) - min(times)).total_seconds() > max_skew_seconds:
        raise ValueError("Sensor timestamps exceed configured tolerance")
    return SensorReading(
        timestamp=max(times), **{name: numeric_value(value) for name, value in values.items()}
    )
