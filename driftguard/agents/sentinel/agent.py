"""Sentinel Agent: First line of defense in the DriftGuard pipeline.

The Sentinel Agent continuously monitors well sensor data for anomalies,
classifies their severity, and decides which events to escalate to the
Diagnostician for root-cause analysis.

Pipeline:
    1. Receive sensor readings (DataFrame)
    2. Run Isolation Forest anomaly detection
    3. Score each reading for anomaly strength
    4. Triage scores into severity levels
    5. Emit structured AnomalyEvent objects

Usage:
    from driftguard.agents.sentinel.agent import SentinelAgent
    from driftguard.shared.config import get_settings

    agent = SentinelAgent(config=get_settings())
    agent.train(normal_data)
    events = agent.analyze(new_readings)
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd

from driftguard.agents.sentinel.detector import AnomalyDetector
from driftguard.agents.sentinel.triage import AnomalyTriager
from driftguard.shared.logging import get_logger
from driftguard.shared.schemas.events import AnomalyEvent, SensorReading, Severity

logger = get_logger(__name__)

# Sensor columns expected in raw input data
_SENSOR_COLUMNS = [
    "p_pdg", "p_tpt", "t_tpt", "p_mon_ckp",
    "t_jus_ckp", "p_jus_ckgl", "t_jus_ckgl", "qgl",
]


class SentinelAgent:
    """Sentinel Agent: anomaly detection and severity triage.

    Orchestrates the full detection pipeline from raw sensor readings
    to classified anomaly events. Integrates the AnomalyDetector for
    statistical detection and the AnomalyTriager for severity mapping.

    Attributes:
        config: Application settings (confidence threshold, etc.).
        detector: The Isolation Forest anomaly detector.
        triager: The severity classification engine.
        is_trained: Whether the agent has been trained on normal data.
    """

    def __init__(self, config: Any) -> None:
        """Initialize the Sentinel Agent with its sub-components.

        Args:
            config: Application settings object. Expected to have:
                - confidence_threshold (float): Min confidence for escalation.
                - Additional fields used by other components.
        """
        self.config = config
        self.detector = AnomalyDetector(contamination=0.05)
        self.triager = AnomalyTriager(
            confidence_threshold=getattr(config, "confidence_threshold", 0.7)
        )
        self.is_trained: bool = False

        logger.info(
            "sentinel_agent_initialized",
            confidence_threshold=getattr(config, "confidence_threshold", 0.7),
        )

    def train(self, normal_data: pd.DataFrame) -> None:
        """Train the detector on normal operation data.

        Fits the Isolation Forest model on sensor readings that represent
        typical, non-anomalous well behavior. This establishes the baseline
        against which future readings are compared.

        Args:
            normal_data: DataFrame containing normal operation sensor readings.
                Should be pre-processed and contain numeric features.

        Raises:
            ValueError: If training data is empty.
            RuntimeError: If model training fails.
        """
        if normal_data.empty:
            raise ValueError("Cannot train on empty DataFrame")

        logger.info(
            "sentinel_training_started",
            n_samples=len(normal_data),
            n_features=len(normal_data.columns),
        )

        self.detector.fit(normal_data)
        self.is_trained = True

        logger.info(
            "sentinel_training_complete",
            n_samples=len(normal_data),
        )

    def analyze(self, readings: pd.DataFrame) -> list[AnomalyEvent]:
        """Run the full detection and triage pipeline on sensor readings.

        Performs anomaly detection, scoring, severity classification, and
        event construction for a batch of sensor readings.

        Pipeline steps:
            1. Validate input and check model readiness
            2. Generate anomaly predictions (binary)
            3. Compute continuous anomaly scores
            4. Map scores to severity levels
            5. Construct AnomalyEvent objects for anomalous readings
            6. Log results and return structured events

        Args:
            readings: DataFrame of sensor readings to analyze. Can contain
                both normal and anomalous readings.

        Returns:
            List of AnomalyEvent objects for detected anomalies (readings
            classified as -1 by the Isolation Forest). Empty list if no
            anomalies are detected.

        Raises:
            RuntimeError: If the agent has not been trained.
            ValueError: If input data is empty or invalid.
        """
        if not self.is_trained:
            raise RuntimeError(
                "Sentinel Agent has not been trained. Call train() first."
            )

        if readings.empty:
            logger.warning("analyze_called_with_empty_data")
            return []

        logger.info(
            "sentinel_analysis_started",
            n_samples=len(readings),
        )

        # Step 1: Get binary predictions
        predictions = self.detector.predict(readings)

        # Step 2: Get continuous anomaly scores
        scores = self.detector.score_samples(readings)

        # Step 3: Build events for anomalous readings (cap at 50 most severe)
        events: list[AnomalyEvent] = []
        anomaly_indices = np.where(predictions == -1)[0]

        # Sort by score (most anomalous first) and cap
        MAX_EVENTS = 50
        if len(anomaly_indices) > MAX_EVENTS:
            sorted_indices = anomaly_indices[np.argsort(scores[anomaly_indices])][:MAX_EVENTS]
        else:
            sorted_indices = anomaly_indices

        for idx in sorted_indices:
            score = float(scores[idx])
            severity = self.triager.compute_severity(score)
            confidence = self.triager.score_to_confidence(score)

            # Build sensor reading from the row
            sensor_reading = self._build_sensor_reading(readings, idx)

            # Compute per-sensor anomaly contribution scores
            anomaly_scores = self._compute_sensor_contributions(readings, idx, scores)

            event = AnomalyEvent(
                timestamp=self._get_timestamp(readings, idx),
                severity=severity,
                confidence=confidence,
                sensor_readings=sensor_reading,
                anomaly_scores=anomaly_scores,
            )

            events.append(event)

            # Log based on severity (only for first 5 to reduce noise)
            if len(events) <= 5:
                self._log_detection(event, score)

        # Summary logging
        severity_counts = self._count_severities(events)
        logger.info(
            "sentinel_analysis_complete",
            n_samples=len(readings),
            total_anomalies_detected=len(anomaly_indices),
            events_returned=len(events),
            anomaly_rate=round(len(anomaly_indices) / len(readings), 4),
            severity_counts=severity_counts,
        )

        return events

    def _build_sensor_reading(
        self, df: pd.DataFrame, idx: int
    ) -> SensorReading:
        """Construct a SensorReading from a DataFrame row.

        Args:
            df: Source DataFrame.
            idx: Row index (positional).

        Returns:
            SensorReading with available sensor values.
        """
        row = df.iloc[idx]

        # Extract timestamp
        timestamp = self._get_timestamp(df, idx)

        # Build sensor values, defaulting to 0.0 for missing columns
        sensor_values: dict[str, Any] = {"timestamp": timestamp}
        for col in _SENSOR_COLUMNS:
            if col in df.columns:
                value = row[col]
                sensor_values[col] = float(value) if pd.notna(value) else 0.0
            else:
                sensor_values[col] = 0.0

        return SensorReading(**sensor_values)

    def _get_timestamp(self, df: pd.DataFrame, idx: int) -> datetime:
        """Extract or generate a timestamp for a given row.

        Args:
            df: Source DataFrame.
            idx: Row index (positional).

        Returns:
            Datetime timestamp for the row.
        """
        row = df.iloc[idx]

        # Check for timestamp column
        if "timestamp" in df.columns:
            ts = row["timestamp"]
            if isinstance(ts, datetime):
                return ts
            if isinstance(ts, pd.Timestamp):
                return ts.to_pydatetime()

        # Check if index is a DatetimeIndex
        if isinstance(df.index, pd.DatetimeIndex):
            return df.index[idx].to_pydatetime()

        # Fallback to current UTC time
        return datetime.now(tz=timezone.utc)

    def _compute_sensor_contributions(
        self, df: pd.DataFrame, idx: int, all_scores: np.ndarray
    ) -> dict[str, float]:
        """Estimate per-sensor contribution to the anomaly score.

        Uses z-score deviation from column mean as a fast proxy for
        feature importance — sensors with values far from their mean
        contribute more to the anomaly.

        Args:
            df: Source DataFrame.
            idx: Row index of the anomalous reading.
            all_scores: Pre-computed scores for the full batch.

        Returns:
            Dictionary mapping sensor column names to contribution scores.
        """
        contributions: dict[str, float] = {}

        available_sensors = [c for c in _SENSOR_COLUMNS if c in df.columns]

        if not available_sensors:
            return contributions

        for sensor in available_sensors:
            col_mean = df[sensor].mean()
            col_std = df[sensor].std()
            if col_std > 0:
                z = abs(float(df[sensor].iloc[idx]) - col_mean) / col_std
                contributions[sensor] = round(z, 4)
            else:
                contributions[sensor] = 0.0

        return contributions

    def _log_detection(self, event: AnomalyEvent, raw_score: float) -> None:
        """Log an individual anomaly detection at appropriate level.

        Args:
            event: The constructed AnomalyEvent.
            raw_score: The raw anomaly score from the model.
        """
        log_data = {
            "event_id": str(event.id),
            "severity": event.severity.value,
            "confidence": event.confidence,
            "raw_score": round(raw_score, 4),
            "timestamp": event.timestamp.isoformat(),
        }

        if event.severity == Severity.CRITICAL:
            logger.error("critical_anomaly_detected", **log_data)
        elif event.severity == Severity.ACT:
            logger.warning("actionable_anomaly_detected", **log_data)
        elif event.severity == Severity.WATCH:
            logger.info("watch_anomaly_detected", **log_data)
        else:
            logger.debug("noise_anomaly_detected", **log_data)

    @staticmethod
    def _count_severities(events: list[AnomalyEvent]) -> dict[str, int]:
        """Count events by severity level.

        Args:
            events: List of anomaly events.

        Returns:
            Dictionary mapping severity names to counts.
        """
        counts: dict[str, int] = {s.value: 0 for s in Severity}
        for event in events:
            counts[event.severity.value] += 1
        return counts
