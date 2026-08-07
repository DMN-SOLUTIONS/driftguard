"""Root cause analysis engine for the Diagnostician Agent.

Provides statistical analysis of sensor deviations against baselines,
identification of primary fault drivers, and correlation with known
event signatures from the 3W dataset.
"""

from __future__ import annotations

import math

import structlog

from driftguard.shared.schemas.events import SensorReading

from .knowledge_base import EVENT_SIGNATURES, SENSOR_NAMES

logger = structlog.get_logger(__name__)


class RootCauseAnalyzer:
    """Performs root cause analysis by comparing sensor readings to baselines.

    Uses z-score analysis to quantify sensor deviations, identifies primary
    contributing sensors, and correlates deviation patterns against known
    event type signatures from the 3W dataset.
    """

    def analyze_contributions(
        self,
        readings: SensorReading,
        baseline_stats: dict[str, dict[str, float]],
    ) -> dict[str, float]:
        """Calculate z-scores for each sensor against the baseline.

        Computes how many standard deviations each sensor's current reading
        is from its normal operating mean. Sensors with zero standard deviation
        in the baseline receive a z-score of 0.0 (no meaningful deviation
        can be computed).

        Args:
            readings: Current sensor measurements from the well.
            baseline_stats: Dictionary mapping sensor names to their normal
                operating statistics. Expected format:
                {"sensor_name": {"mean": float, "std": float}, ...}

        Returns:
            Dictionary mapping sensor names to their z-score contributions.
            Positive values indicate readings above mean, negative below.
        """
        contributions: dict[str, float] = {}

        for sensor in SENSOR_NAMES:
            reading_value = getattr(readings, sensor, None)
            if reading_value is None:
                logger.warning(
                    "sensor_value_missing",
                    sensor=sensor,
                )
                contributions[sensor] = 0.0
                continue

            stats = baseline_stats.get(sensor)
            if stats is None:
                logger.warning(
                    "baseline_stats_missing",
                    sensor=sensor,
                )
                contributions[sensor] = 0.0
                continue

            mean = stats.get("mean", 0.0)
            std = stats.get("std", 0.0)

            if std == 0.0 or math.isnan(std):
                # Cannot compute meaningful z-score without variance
                contributions[sensor] = 0.0
                logger.debug(
                    "zero_std_deviation",
                    sensor=sensor,
                    mean=mean,
                )
            else:
                z_score = (reading_value - mean) / std
                contributions[sensor] = z_score

        logger.info(
            "contributions_analyzed",
            num_sensors=len(contributions),
            max_abs_z=max(abs(v) for v in contributions.values()) if contributions else 0.0,
        )

        return contributions

    def identify_primary_drivers(
        self,
        contributions: dict[str, float],
        threshold: float = 2.0,
    ) -> list[str]:
        """Identify sensors with z-score magnitude above the threshold.

        Filters the contribution scores to find sensors that are significantly
        deviating from their baseline, ordered by absolute z-score (highest first).

        Args:
            contributions: Dictionary of sensor z-scores from analyze_contributions.
            threshold: Minimum absolute z-score to be considered a primary driver.
                Default is 2.0 (approximately 95th percentile for normal distribution).

        Returns:
            List of sensor names with |z-score| > threshold, sorted by
            descending absolute deviation.
        """
        drivers = [
            sensor
            for sensor, z_score in contributions.items()
            if abs(z_score) > threshold
        ]

        # Sort by absolute z-score descending (most deviant first)
        drivers.sort(key=lambda s: abs(contributions[s]), reverse=True)

        logger.info(
            "primary_drivers_identified",
            num_drivers=len(drivers),
            threshold=threshold,
            drivers=drivers,
        )

        return drivers

    def correlate_with_known_events(
        self,
        drivers: list[str],
        event_signatures: dict[str, dict[str, str]] | None = None,
    ) -> list[tuple[str, float]]:
        """Match sensor deviation patterns to known event type signatures.

        Compares the set of deviating sensors against predefined event
        signatures to determine the most likely fault type. Uses a scoring
        system based on:
        - How many of the event's expected sensors appear in the drivers
        - The proportion of the event's signature that is matched

        Args:
            drivers: List of sensor names identified as primary deviation drivers.
            event_signatures: Optional custom signature dictionary. If None,
                uses the built-in EVENT_SIGNATURES from the knowledge base.
                Format: {"event_name": {"sensor": "direction", ...}, ...}

        Returns:
            List of (event_name, match_score) tuples sorted by descending score.
            Match scores range from 0.0 (no overlap) to 1.0 (perfect match).
            Only events with score > 0.0 are included.
        """
        if event_signatures is None:
            event_signatures = EVENT_SIGNATURES

        if not drivers:
            logger.info("no_drivers_to_correlate")
            return []

        driver_set = set(drivers)
        matches: list[tuple[str, float]] = []

        for event_name, signature in event_signatures.items():
            expected_sensors = set(signature.keys())

            if not expected_sensors:
                continue

            # Count how many signature sensors are present in drivers
            matched_sensors = expected_sensors & driver_set
            match_score = len(matched_sensors) / len(expected_sensors)

            if match_score > 0.0:
                matches.append((event_name, match_score))
                logger.debug(
                    "event_correlation",
                    event_name=event_name,
                    score=match_score,
                    matched=list(matched_sensors),
                    expected=list(expected_sensors),
                )

        # Sort by score descending
        matches.sort(key=lambda x: x[1], reverse=True)

        logger.info(
            "event_correlation_complete",
            num_matches=len(matches),
            top_match=matches[0] if matches else None,
        )

        return matches
