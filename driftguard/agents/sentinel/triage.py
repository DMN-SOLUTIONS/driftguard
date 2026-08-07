"""Anomaly triage engine for the Sentinel Agent.

Maps raw anomaly scores from the detector to actionable severity levels
and determines whether events should be escalated to downstream agents.

Severity Levels:
    NOISE (score > -0.3): Background noise, no action needed.
    WATCH (-0.3 to -0.5): Monitor closely, may develop into issue.
    ACT (-0.5 to -0.7): Requires attention and likely intervention.
    CRITICAL (< -0.7): Immediate action required, high risk of failure.

Usage:
    from driftguard.agents.sentinel.triage import AnomalyTriager

    triager = AnomalyTriager(confidence_threshold=0.7)
    severity = triager.compute_severity(score=-0.65)
    should_act = triager.should_escalate(severity, confidence=0.85)
"""

from __future__ import annotations

from driftguard.shared.logging import get_logger
from driftguard.shared.schemas.events import Severity

logger = get_logger(__name__)


# Severity threshold boundaries (upper bounds for each level)
_THRESHOLDS: dict[Severity, tuple[float, float]] = {
    Severity.NOISE: (-0.3, float("inf")),      # score > -0.3
    Severity.WATCH: (-0.5, -0.3),              # -0.5 < score <= -0.3
    Severity.ACT: (-0.7, -0.5),               # -0.7 < score <= -0.5
    Severity.CRITICAL: (float("-inf"), -0.7),  # score <= -0.7
}

# Severities that warrant escalation to downstream agents
_ESCALATION_SEVERITIES: frozenset[Severity] = frozenset(
    {Severity.ACT, Severity.CRITICAL}
)


class AnomalyTriager:
    """Maps anomaly scores to severity levels and makes escalation decisions.

    The triager converts continuous anomaly scores from the Isolation Forest
    model into discrete severity levels, and determines which events should
    be forwarded to the Diagnostician agent for root-cause analysis.

    Attributes:
        confidence_threshold: Minimum confidence required for escalation.
    """

    def __init__(self, confidence_threshold: float = 0.7) -> None:
        """Initialize the triage engine.

        Args:
            confidence_threshold: Minimum model confidence score (0.0-1.0)
                required to escalate an event. Events below this threshold
                are held back even if severity warrants escalation.
                Defaults to 0.7.

        Raises:
            ValueError: If confidence_threshold is outside [0, 1].
        """
        if not 0.0 <= confidence_threshold <= 1.0:
            raise ValueError(
                f"confidence_threshold must be in [0, 1], got {confidence_threshold}"
            )

        self.confidence_threshold = confidence_threshold

        logger.info(
            "triager_initialized",
            confidence_threshold=confidence_threshold,
        )

    @staticmethod
    def compute_severity(score: float) -> Severity:
        """Map a continuous anomaly score to a discrete severity level.

        The mapping follows these boundaries:
            - NOISE: score > -0.3 (normal variation)
            - WATCH: -0.5 < score <= -0.3 (elevated concern)
            - ACT: -0.7 < score <= -0.5 (intervention needed)
            - CRITICAL: score <= -0.7 (immediate action required)

        Args:
            score: Continuous anomaly score from the detector. More negative
                values indicate stronger anomalies.

        Returns:
            The Severity enum value corresponding to the score.
        """
        if score > -0.3:
            return Severity.NOISE
        elif score > -0.5:
            return Severity.WATCH
        elif score > -0.7:
            return Severity.ACT
        else:
            return Severity.CRITICAL

    def should_escalate(self, severity: Severity, confidence: float) -> bool:
        """Determine whether an anomaly event should be escalated.

        An event is escalated when:
            1. Its severity is ACT or CRITICAL, AND
            2. The model confidence exceeds the configured threshold.

        This prevents low-confidence high-severity alerts from flooding
        downstream agents with false positives.

        Args:
            severity: The classified severity level of the event.
            confidence: Model confidence score (0.0-1.0) for the detection.

        Returns:
            True if the event should be escalated to downstream agents.
        """
        is_severe = severity in _ESCALATION_SEVERITIES
        is_confident = confidence >= self.confidence_threshold

        should_escalate = is_severe and is_confident

        logger.debug(
            "escalation_decision",
            severity=severity.value,
            confidence=round(confidence, 4),
            threshold=self.confidence_threshold,
            escalate=should_escalate,
        )

        return should_escalate

    @staticmethod
    def score_to_confidence(score: float) -> float:
        """Convert an anomaly score to a confidence value in [0, 1].

        Maps the anomaly score to a confidence value representing how
        certain the model is that the reading is anomalous. Uses a
        linear mapping where score=-1.0 gives confidence=1.0 and
        score=0.0 gives confidence=0.0.

        Args:
            score: Raw anomaly score from the Isolation Forest model.

        Returns:
            Confidence value clamped to [0.0, 1.0].
        """
        # Scores are typically in [-1, 0] range from IsolationForest
        # More negative = more anomalous = higher confidence
        confidence = max(0.0, min(1.0, -score))
        return round(confidence, 4)
