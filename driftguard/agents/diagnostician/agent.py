"""Diagnostician Agent for DriftGuard.

Performs root cause analysis on anomalies that have been triaged as
significant by the Sentinel agent. Combines statistical z-score analysis
with domain knowledge from the 3W dataset to produce structured diagnoses.

Usage:
    from driftguard.agents.diagnostician.agent import DiagnosticianAgent
    from driftguard.shared.config import get_settings

    agent = DiagnosticianAgent(config=get_settings())
    agent.set_baseline(normal_stats)
    diagnosis = agent.diagnose(anomaly_event)
"""

from __future__ import annotations

from typing import Any

import structlog

from driftguard.shared.schemas.events import AnomalyEvent, Diagnosis

from .analyzer import RootCauseAnalyzer
from .knowledge_base import (
    EVENT_SIGNATURES,
    FAILURE_MODES,
    SENSOR_DESCRIPTIONS,
)

logger = structlog.get_logger(__name__)


class DiagnosticianAgent:
    """Root cause analysis agent for anomaly diagnosis.

    Integrates sensor deviation analysis, primary driver identification,
    and domain knowledge correlation to produce structured diagnoses for
    anomalies detected in offshore oil & gas wells.

    Attributes:
        config: Application configuration settings.
        baseline_stats: Normal operating statistics (mean/std) per sensor.
        analyzer: The root cause analysis engine.
    """

    def __init__(self, config: Any) -> None:
        """Initialize the Diagnostician Agent.

        Args:
            config: Application configuration object (typically from get_settings()).
                Expected to have at least a `confidence_threshold` attribute.
        """
        self.config = config
        self.baseline_stats: dict[str, dict[str, float]] = {}
        self.analyzer = RootCauseAnalyzer()

        logger.info(
            "diagnostician_initialized",
            confidence_threshold=getattr(config, "confidence_threshold", 0.7),
        )

    def set_baseline(self, normal_stats: dict[str, dict[str, float]]) -> None:
        """Store baseline statistics from normal well operations.

        The baseline represents the mean and standard deviation for each
        sensor during confirmed normal (class 0) operation. This is used
        as the reference for z-score calculations.

        Args:
            normal_stats: Dictionary mapping sensor names to their statistics.
                Expected format: {"sensor_name": {"mean": float, "std": float}, ...}

        Raises:
            ValueError: If normal_stats is empty.
        """
        if not normal_stats:
            raise ValueError("Baseline statistics cannot be empty")

        self.baseline_stats = normal_stats

        logger.info(
            "baseline_set",
            num_sensors=len(normal_stats),
            sensors=list(normal_stats.keys()),
        )

    def diagnose(self, event: AnomalyEvent) -> Diagnosis:
        """Perform full diagnostic analysis on an anomaly event.

        Executes the complete diagnostic pipeline:
        1. Analyze sensor contributions (z-scores) against baseline
        2. Identify primary deviation drivers
        3. Correlate driver patterns with known 3W event signatures
        4. Produce a structured Diagnosis with cause, confidence, and evidence

        Args:
            event: The anomaly event to diagnose, containing sensor readings
                and detection metadata.

        Returns:
            A Diagnosis object with probable cause, confidence score,
            contributing sensors, evidence list, and urgency recommendation.

        Raises:
            ValueError: If baseline has not been set via set_baseline().
        """
        if not self.baseline_stats:
            raise ValueError(
                "Baseline not set. Call set_baseline() before diagnosing."
            )

        logger.info(
            "diagnosis_started",
            event_id=str(event.id),
            severity=event.severity.value,
            raw_class=event.raw_class,
        )

        # Step 1: Calculate z-score contributions for each sensor
        contributions = self.analyzer.analyze_contributions(
            readings=event.sensor_readings,
            baseline_stats=self.baseline_stats,
        )

        # Step 2: Identify sensors with significant deviations
        threshold = getattr(self.config, "confidence_threshold", 0.7) * 3.0
        # Default threshold ~2.1 for confidence_threshold=0.7
        drivers = self.analyzer.identify_primary_drivers(
            contributions=contributions,
            threshold=max(threshold, 2.0),
        )

        # Step 3: Correlate with known event signatures
        correlations = self.analyzer.correlate_with_known_events(
            drivers=drivers,
            event_signatures=EVENT_SIGNATURES,
        )

        # Step 4: Build the diagnosis
        diagnosis = self._build_diagnosis(
            event=event,
            contributions=contributions,
            drivers=drivers,
            correlations=correlations,
        )

        logger.info(
            "diagnosis_complete",
            event_id=str(event.id),
            probable_cause=diagnosis.probable_cause,
            confidence=diagnosis.confidence,
            num_contributing_sensors=len(diagnosis.contributing_sensors),
        )

        return diagnosis

    def _build_diagnosis(
        self,
        event: AnomalyEvent,
        contributions: dict[str, float],
        drivers: list[str],
        correlations: list[tuple[str, float]],
    ) -> Diagnosis:
        """Construct a Diagnosis object from analysis results.

        Synthesizes the statistical analysis and domain knowledge correlation
        into a human-readable diagnosis with confidence scoring.

        Args:
            event: The original anomaly event.
            contributions: Z-score map for all sensors.
            drivers: List of primary contributing sensor names.
            correlations: Ranked list of (event_type, match_score) tuples.

        Returns:
            Populated Diagnosis model instance.
        """
        # Determine probable cause and confidence
        if correlations:
            top_event, top_score = correlations[0]
            failure_info = FAILURE_MODES.get(top_event, {})
            probable_cause = str(
                failure_info.get("description", f"Matched pattern: {top_event}")
            )
            # Confidence combines match score with original event confidence
            confidence = min(1.0, top_score * event.confidence)
            urgency = str(failure_info.get("urgency", "next_shift"))
        else:
            probable_cause = "Unknown anomaly pattern - no matching event signature found"
            confidence = max(0.1, event.confidence * 0.3)
            urgency = "next_shift"

        # Build evidence list
        evidence = self._compile_evidence(
            contributions=contributions,
            drivers=drivers,
            correlations=correlations,
        )

        # Map driver names to human-readable descriptions
        contributing_sensors = [
            SENSOR_DESCRIPTIONS.get(sensor, sensor)
            for sensor in drivers
        ]

        return Diagnosis(
            event_id=event.id,
            probable_cause=probable_cause,
            confidence=round(confidence, 4),
            contributing_sensors=contributing_sensors,
            evidence=evidence,
            recommended_urgency=urgency,
        )

    def _compile_evidence(
        self,
        contributions: dict[str, float],
        drivers: list[str],
        correlations: list[tuple[str, float]],
    ) -> list[str]:
        """Compile human-readable evidence points from analysis data.

        Args:
            contributions: Z-score map for all sensors.
            drivers: List of primary contributing sensor names.
            correlations: Ranked list of (event_type, match_score) tuples.

        Returns:
            List of evidence strings describing the findings.
        """
        evidence: list[str] = []

        # Evidence from sensor deviations
        for sensor in drivers[:5]:  # Top 5 most deviating sensors
            z = contributions[sensor]
            direction = "above" if z > 0 else "below"
            sensor_desc = SENSOR_DESCRIPTIONS.get(sensor, sensor)
            evidence.append(
                f"{sensor_desc} is {abs(z):.1f} std devs {direction} normal"
            )

        # Evidence from pattern matching
        if correlations:
            top_event, top_score = correlations[0]
            evidence.append(
                f"Pattern matches '{top_event}' signature "
                f"with {top_score:.0%} sensor overlap"
            )

            if len(correlations) > 1:
                second_event, second_score = correlations[1]
                evidence.append(
                    f"Secondary match: '{second_event}' "
                    f"({second_score:.0%} overlap)"
                )

        # Evidence from number of deviating sensors
        evidence.append(
            f"{len(drivers)} sensor(s) exceeding deviation threshold"
        )

        return evidence
