"""DriftGuard event schemas and domain models.

Defines the core data models used across all agents in the DriftGuard pipeline.
These Pydantic models provide validation, serialization, and documentation for
the event-driven architecture.

Models:
    SensorReading: Raw sensor measurements from a well
    AnomalyEvent: Detected anomaly with severity classification
    Diagnosis: Root cause analysis from the Diagnostician agent
    Prescription: Recommended actions from the Prescriptor agent
    Action: Individual remediation step
    ComplianceAlert: Regulatory compliance violation
    AgentMessage: Inter-agent communication envelope
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


# =============================================================================
# Enumerations
# =============================================================================


class Severity(str, Enum):
    """Anomaly severity classification levels."""

    NOISE = "NOISE"
    WATCH = "WATCH"
    ACT = "ACT"
    CRITICAL = "CRITICAL"


class ActionType(str, Enum):
    """Classification of remediation action execution mode."""

    AUTOMATED = "AUTOMATED"
    MANUAL = "MANUAL"
    ESCALATE = "ESCALATE"


class MessageType(str, Enum):
    """Inter-agent message classification."""

    TASK = "TASK"
    RESULT = "RESULT"
    ESCALATION = "ESCALATION"


# =============================================================================
# Sensor Data Models
# =============================================================================


class SensorReading(BaseModel):
    """Raw sensor measurements from a single well at a point in time.

    Represents the 8 sensor channels from the 3W dataset plus timestamp.
    All pressure values are in kgf/cm², temperatures in °C, and flow in m³/d.
    """

    timestamp: datetime = Field(..., description="UTC timestamp of the measurement")
    p_pdg: float = Field(..., description="Pressure at PDG (kgf/cm²)")
    p_tpt: float = Field(..., description="Pressure at TPT (kgf/cm²)")
    t_tpt: float = Field(..., description="Temperature at TPT (°C)")
    p_mon_ckp: float = Field(..., description="Pressure upstream of production choke (kgf/cm²)")
    t_jus_ckp: float = Field(..., description="Temperature downstream of production choke (°C)")
    p_jus_ckgl: float = Field(..., description="Pressure downstream of gas-lift choke (kgf/cm²)")
    t_jus_ckgl: float = Field(..., description="Temperature downstream of gas-lift choke (°C)")
    qgl: float = Field(..., description="Gas-lift flow rate (m³/d)")


# =============================================================================
# Anomaly Detection Models
# =============================================================================


class AnomalyEvent(BaseModel):
    """Detected anomaly event from the Sentinel agent.

    Represents a classified anomaly with severity, confidence scores,
    and the sensor readings that triggered detection.
    """

    id: UUID = Field(default_factory=uuid4, description="Unique event identifier")
    timestamp: datetime = Field(..., description="UTC timestamp of anomaly detection")
    severity: Severity = Field(..., description="Classified severity level")
    confidence: float = Field(
        ..., ge=0.0, le=1.0, description="Model confidence in classification"
    )
    sensor_readings: SensorReading = Field(
        ..., description="Sensor data that triggered the event"
    )
    raw_class: Optional[int] = Field(
        default=None, description="Original numeric class from ML model (0-8)"
    )
    anomaly_scores: dict[str, float] = Field(
        default_factory=dict,
        description="Per-sensor anomaly contribution scores",
    )


# =============================================================================
# Diagnosis Models
# =============================================================================


class Diagnosis(BaseModel):
    """Root cause analysis produced by the Diagnostician agent.

    Contains the probable cause, supporting evidence, and urgency assessment
    for a detected anomaly event.
    """

    event_id: UUID = Field(..., description="Reference to the source AnomalyEvent")
    probable_cause: str = Field(..., description="Human-readable root cause description")
    confidence: float = Field(
        ..., ge=0.0, le=1.0, description="Confidence in the diagnosis"
    )
    contributing_sensors: list[str] = Field(
        default_factory=list, description="Sensors most relevant to this diagnosis"
    )
    evidence: list[str] = Field(
        default_factory=list, description="Evidence points supporting the diagnosis"
    )
    recommended_urgency: str = Field(
        ..., description="Suggested response urgency (e.g., immediate, next_shift, routine)"
    )


# =============================================================================
# Prescription Models
# =============================================================================


class Action(BaseModel):
    """Individual remediation action step.

    Represents a single actionable step within a prescription,
    with execution type and parameters for automation.
    """

    description: str = Field(..., description="Human-readable action description")
    priority: int = Field(..., ge=1, description="Execution priority (1=highest)")
    action_type: ActionType = Field(..., description="Execution mode for the action")
    parameters: dict[str, Any] = Field(
        default_factory=dict, description="Action-specific parameters"
    )


class Prescription(BaseModel):
    """Recommended remediation plan from the Prescriptor agent.

    Contains a prioritized list of actions to address a diagnosed anomaly,
    with cost estimates and risk assessment.
    """

    diagnosis_id: UUID = Field(..., description="Reference to the source Diagnosis")
    actions: list[Action] = Field(
        default_factory=list, description="Ordered list of remediation actions"
    )
    estimated_cost: Optional[float] = Field(
        default=None, description="Estimated cost in USD"
    )
    risk_level: str = Field(
        ..., description="Risk classification (low, medium, high, critical)"
    )
    requires_human_approval: bool = Field(
        default=True, description="Whether human sign-off is required before execution"
    )


# =============================================================================
# Compliance Models
# =============================================================================


class ComplianceAlert(BaseModel):
    """Regulatory compliance violation or threshold breach.

    Generated by the Compliance agent when operational metrics
    exceed regulatory or internal thresholds.
    """

    timestamp: datetime = Field(..., description="UTC timestamp of violation detection")
    metric: str = Field(..., description="Name of the monitored metric")
    current_value: float = Field(..., description="Current measured value")
    threshold: float = Field(..., description="Regulatory or internal threshold")
    violation: bool = Field(..., description="Whether the threshold was breached")
    report_reference: Optional[str] = Field(
        default=None, description="Reference to applicable regulation or report"
    )


# =============================================================================
# Inter-Agent Communication
# =============================================================================


class AgentMessage(BaseModel):
    """Envelope for inter-agent communication.

    Provides a structured format for agents to exchange tasks,
    results, and escalations through the orchestrator.
    """

    from_agent: str = Field(..., description="Identifier of the sending agent")
    to_agent: str = Field(..., description="Identifier of the receiving agent")
    payload: Any = Field(..., description="Message content")
    message_type: MessageType = Field(..., description="Message purpose classification")
    correlation_id: UUID = Field(
        default_factory=uuid4, description="ID linking related messages in a workflow"
    )
