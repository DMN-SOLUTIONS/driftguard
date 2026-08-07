"""Sentinel Agent: Drift detection and alert filtering.

The Sentinel Agent is the first line of defense in the DriftGuard pipeline.
It detects anomalies in well sensor data and triages them by severity before
escalating actionable events to downstream agents.

Components:
    AnomalyDetector: Isolation Forest-based anomaly detection engine.
    AnomalyTriager: Score-to-severity mapping and escalation logic.
    SentinelAgent: Orchestrating agent combining detection and triage.
"""

from driftguard.agents.sentinel.agent import SentinelAgent
from driftguard.agents.sentinel.detector import AnomalyDetector
from driftguard.agents.sentinel.triage import AnomalyTriager

__all__ = [
    "AnomalyDetector",
    "AnomalyTriager",
    "SentinelAgent",
]
