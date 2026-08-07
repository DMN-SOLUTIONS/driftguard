"""Pipeline state management for the DriftGuard orchestrator.

Defines the pipeline lifecycle states and the context object that
accumulates results as data flows through the agent pipeline.

Usage:
    from driftguard.orchestrator.state import PipelineState, PipelineContext

    ctx = PipelineContext()
    ctx.state = PipelineState.DETECTING
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

from driftguard.shared.schemas.events import (
    AnomalyEvent,
    ComplianceAlert,
    Diagnosis,
    Prescription,
)


class PipelineState(str, Enum):
    """States of the DriftGuard agent pipeline.

    The pipeline progresses through these states sequentially,
    though some states may be skipped if not applicable (e.g.,
    DIAGNOSING is skipped if no ACT/CRITICAL anomalies are found).
    """

    IDLE = "IDLE"
    """Pipeline is idle, awaiting new data."""

    DETECTING = "DETECTING"
    """Sentinel agent is running anomaly detection."""

    TRIAGING = "TRIAGING"
    """Sentinel agent is classifying severity levels."""

    DIAGNOSING = "DIAGNOSING"
    """Diagnostician agent is performing root cause analysis."""

    PRESCRIBING = "PRESCRIBING"
    """Prescriptor agent is generating remediation actions."""

    COMPLIANCE_CHECK = "COMPLIANCE_CHECK"
    """Compliance agent is checking regulatory thresholds."""

    ESCALATING = "ESCALATING"
    """Pipeline is escalating critical events for human review."""

    COMPLETE = "COMPLETE"
    """Pipeline has finished processing all data."""


@dataclass
class PipelineContext:
    """Accumulated context passed through the agent pipeline.

    Collects results from each stage of the pipeline execution,
    providing a complete audit trail of the analysis run.

    Attributes:
        state: Current pipeline state.
        anomaly_events: Anomalies detected by the Sentinel agent.
        diagnoses: Root cause analyses from the Diagnostician agent.
        prescriptions: Remediation plans from the Prescriptor agent.
        compliance_alerts: Regulatory compliance alerts.
        metadata: Additional context metadata (e.g., data shape, timings).
        started_at: UTC timestamp when pipeline execution began.
        completed_at: UTC timestamp when pipeline execution finished.
    """

    state: PipelineState = PipelineState.IDLE
    anomaly_events: list[AnomalyEvent] = field(default_factory=list)
    diagnoses: list[Diagnosis] = field(default_factory=list)
    prescriptions: list[Prescription] = field(default_factory=list)
    compliance_alerts: list[ComplianceAlert] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    started_at: datetime | None = None
    completed_at: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize the pipeline context to a dictionary.

        Returns:
            Dictionary representation suitable for JSON serialization.
        """
        return {
            "state": self.state.value,
            "anomaly_events": [e.model_dump(mode="json") for e in self.anomaly_events],
            "diagnoses": [d.model_dump(mode="json") for d in self.diagnoses],
            "prescriptions": [p.model_dump(mode="json") for p in self.prescriptions],
            "compliance_alerts": [a.model_dump(mode="json") for a in self.compliance_alerts],
            "metadata": self.metadata,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "summary": {
                "total_anomalies": len(self.anomaly_events),
                "total_diagnoses": len(self.diagnoses),
                "total_prescriptions": len(self.prescriptions),
                "total_compliance_alerts": len(self.compliance_alerts),
                "has_violations": any(a.violation for a in self.compliance_alerts),
            },
        }
