"""DriftGuard Orchestrator: Hierarchical agent coordination.

Manages the full anomaly detection → diagnosis → prescription → compliance
pipeline by orchestrating the four DriftGuard agents in sequence.

Usage:
    from driftguard.orchestrator.orchestrator import DriftGuardOrchestrator
    from driftguard.shared.config import get_settings

    orchestrator = DriftGuardOrchestrator(config=get_settings())
    orchestrator.train(normal_data)
    context = await orchestrator.run_pipeline(readings)
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

import pandas as pd

from driftguard.agents.compliance.agent import ComplianceAgent
from driftguard.agents.diagnostician.agent import DiagnosticianAgent
from driftguard.agents.prescriptor.agent import PrescriptorAgent
from driftguard.agents.sentinel.agent import SentinelAgent
from driftguard.orchestrator.state import PipelineContext, PipelineState
from driftguard.shared.logging import get_logger
from driftguard.shared.schemas.events import AnomalyEvent, Severity

logger = get_logger(__name__)


class DriftGuardOrchestrator:
    """Orchestrates the multi-agent DriftGuard pipeline.

    Coordinates four specialized agents through a sequential pipeline:
    1. Sentinel Agent: Detects and triages anomalies from sensor data.
    2. Diagnostician Agent: Analyzes root causes for significant anomalies.
    3. Prescriptor Agent: Generates remediation action plans.
    4. Compliance Agent: Monitors regulatory compliance thresholds.

    The orchestrator manages agent lifecycle, passes context between stages,
    and handles errors gracefully to ensure partial results are preserved.

    Attributes:
        config: Application configuration settings.
        sentinel: The Sentinel anomaly detection agent.
        diagnostician: The Diagnostician root cause analysis agent.
        prescriptor: The Prescriptor remediation agent.
        compliance: The Compliance monitoring agent.
        current_state: Current pipeline execution state.
    """

    def __init__(self, config: Any) -> None:
        """Initialize the orchestrator with all agents.

        Args:
            config: Application configuration object (typically from get_settings()).
        """
        self.config = config
        self.sentinel = SentinelAgent(config=config)
        self.diagnostician = DiagnosticianAgent(config=config)
        self.prescriptor = PrescriptorAgent(config=config)
        self.compliance = ComplianceAgent(config=config)
        self.current_state: PipelineState = PipelineState.IDLE
        self._pipeline_count: int = 0

        logger.info(
            "orchestrator_initialized",
            escalation_enabled=getattr(config, "escalation_enabled", True),
            confidence_threshold=getattr(config, "confidence_threshold", 0.7),
        )

    async def run_pipeline(self, readings: pd.DataFrame) -> PipelineContext:
        """Execute the full agent pipeline on sensor readings.

        Runs the complete detection → triage → diagnosis → prescription →
        compliance workflow. Only anomalies classified as ACT or CRITICAL
        are forwarded to the Diagnostician for root cause analysis.

        Args:
            readings: DataFrame of sensor readings with columns matching
                the 3W dataset format (p_pdg, p_tpt, t_tpt, etc.).
                Index should be a DatetimeIndex.

        Returns:
            PipelineContext containing all results from each pipeline stage.

        Raises:
            ValueError: If readings DataFrame is empty or invalid.
        """
        if readings.empty:
            raise ValueError("Cannot run pipeline on empty readings DataFrame")

        ctx = PipelineContext(
            started_at=datetime.now(tz=timezone.utc),
            metadata={
                "input_rows": len(readings),
                "input_columns": list(readings.columns),
                "pipeline_run": self._pipeline_count + 1,
            },
        )

        try:
            # Stage 1: Detection and Triage
            ctx = await self._stage_detect(ctx, readings)

            # Stage 2: Diagnosis (only for ACT/CRITICAL anomalies)
            escalatable_events = [
                e for e in ctx.anomaly_events
                if e.severity in (Severity.ACT, Severity.CRITICAL)
            ]

            if escalatable_events:
                ctx = await self._stage_diagnose(ctx, escalatable_events)

                # Stage 3: Prescription
                ctx = await self._stage_prescribe(ctx)

            # Stage 4: Compliance Check
            ctx = await self._stage_compliance(ctx, readings)

            # Stage 5: Escalation check
            ctx = await self._stage_escalation(ctx)

            # Pipeline complete
            ctx.state = PipelineState.COMPLETE
            ctx.completed_at = datetime.now(tz=timezone.utc)
            self.current_state = PipelineState.COMPLETE
            self._pipeline_count += 1

            logger.info(
                "pipeline_complete",
                anomalies_detected=len(ctx.anomaly_events),
                diagnoses=len(ctx.diagnoses),
                prescriptions=len(ctx.prescriptions),
                compliance_alerts=len(ctx.compliance_alerts),
                duration_seconds=(
                    (ctx.completed_at - ctx.started_at).total_seconds()
                    if ctx.started_at
                    else None
                ),
            )

        except Exception as e:
            logger.error(
                "pipeline_error",
                error=str(e),
                state=ctx.state.value,
                exc_info=True,
            )
            ctx.metadata["error"] = str(e)
            ctx.metadata["error_state"] = ctx.state.value
            ctx.completed_at = datetime.now(tz=timezone.utc)
            self.current_state = PipelineState.IDLE

        return ctx

    async def _stage_detect(
        self, ctx: PipelineContext, readings: pd.DataFrame
    ) -> PipelineContext:
        """Run the Sentinel agent for anomaly detection and triage.

        Args:
            ctx: Current pipeline context.
            readings: Sensor readings DataFrame.

        Returns:
            Updated context with detected anomaly events.
        """
        ctx.state = PipelineState.DETECTING
        self.current_state = PipelineState.DETECTING

        logger.info("stage_detect_start", rows=len(readings))

        # Run detection in executor to avoid blocking the event loop
        anomaly_events = await asyncio.to_thread(
            self.sentinel.analyze, readings
        )

        ctx.state = PipelineState.TRIAGING
        self.current_state = PipelineState.TRIAGING
        ctx.anomaly_events = anomaly_events

        logger.info(
            "stage_detect_complete",
            total_anomalies=len(anomaly_events),
            critical=sum(1 for e in anomaly_events if e.severity == Severity.CRITICAL),
            act=sum(1 for e in anomaly_events if e.severity == Severity.ACT),
            watch=sum(1 for e in anomaly_events if e.severity == Severity.WATCH),
        )

        return ctx

    async def _stage_diagnose(
        self, ctx: PipelineContext, events: list[AnomalyEvent]
    ) -> PipelineContext:
        """Run the Diagnostician agent on escalatable anomalies.

        Args:
            ctx: Current pipeline context.
            events: List of ACT/CRITICAL anomaly events to diagnose.

        Returns:
            Updated context with diagnoses.
        """
        ctx.state = PipelineState.DIAGNOSING
        self.current_state = PipelineState.DIAGNOSING

        logger.info("stage_diagnose_start", events_to_diagnose=len(events))

        # Cap at top 50 events to prevent memory/performance issues
        MAX_DIAGNOSES = 50
        events_to_process = events[:MAX_DIAGNOSES]
        if len(events) > MAX_DIAGNOSES:
            logger.info(
                "diagnosis_capped",
                total_events=len(events),
                processing=MAX_DIAGNOSES,
                reason="Performance cap - processing most severe events",
            )

        diagnoses = []
        for event in events_to_process:
            try:
                diagnosis = await asyncio.to_thread(
                    self.diagnostician.diagnose, event
                )
                diagnoses.append(diagnosis)
            except Exception as e:
                logger.warning(
                    "diagnosis_failed",
                    event_id=str(event.id),
                    error=str(e),
                )
                continue

        ctx.diagnoses = diagnoses

        logger.info(
            "stage_diagnose_complete",
            total_diagnoses=len(diagnoses),
            high_confidence=sum(1 for d in diagnoses if d.confidence > 0.7),
        )

        return ctx

    async def _stage_prescribe(self, ctx: PipelineContext) -> PipelineContext:
        """Run the Prescriptor agent on all diagnoses.

        Args:
            ctx: Current pipeline context.

        Returns:
            Updated context with prescriptions.
        """
        ctx.state = PipelineState.PRESCRIBING
        self.current_state = PipelineState.PRESCRIBING

        logger.info("stage_prescribe_start", diagnoses_count=len(ctx.diagnoses))

        prescriptions = []
        for diagnosis in ctx.diagnoses:
            try:
                prescription = await asyncio.to_thread(
                    self.prescriptor.prescribe, diagnosis
                )
                prescriptions.append(prescription)
            except Exception as e:
                logger.warning(
                    "prescription_failed",
                    diagnosis_event_id=str(diagnosis.event_id),
                    error=str(e),
                )
                continue

        ctx.prescriptions = prescriptions

        logger.info(
            "stage_prescribe_complete",
            total_prescriptions=len(prescriptions),
            requiring_approval=sum(
                1 for p in prescriptions if p.requires_human_approval
            ),
        )

        return ctx

    async def _stage_compliance(
        self, ctx: PipelineContext, readings: pd.DataFrame
    ) -> PipelineContext:
        """Run the Compliance agent for emissions monitoring.

        Args:
            ctx: Current pipeline context.
            readings: Original sensor readings for emissions estimation.

        Returns:
            Updated context with compliance alerts.
        """
        ctx.state = PipelineState.COMPLIANCE_CHECK
        self.current_state = PipelineState.COMPLIANCE_CHECK

        logger.info("stage_compliance_start")

        try:
            alerts = await asyncio.to_thread(
                self.compliance.assess, readings
            )
            ctx.compliance_alerts = alerts

            logger.info(
                "stage_compliance_complete",
                total_alerts=len(alerts),
                violations=sum(1 for a in alerts if a.violation),
            )
        except Exception as e:
            logger.warning("compliance_check_failed", error=str(e))

        return ctx

    async def _stage_escalation(self, ctx: PipelineContext) -> PipelineContext:
        """Check if any results require human escalation.

        Evaluates prescriptions and compliance alerts to determine
        if human-in-the-loop review is needed.

        Args:
            ctx: Current pipeline context.

        Returns:
            Updated context with escalation metadata.
        """
        ctx.state = PipelineState.ESCALATING
        self.current_state = PipelineState.ESCALATING

        escalation_needed = False
        escalation_reasons: list[str] = []

        # Check prescriptions requiring approval
        approval_count = sum(1 for p in ctx.prescriptions if p.requires_human_approval)
        if approval_count > 0:
            escalation_needed = True
            escalation_reasons.append(
                f"{approval_count} prescription(s) require human approval"
            )

        # Check compliance violations
        violations = [a for a in ctx.compliance_alerts if a.violation]
        if violations:
            escalation_needed = True
            escalation_reasons.append(
                f"{len(violations)} compliance violation(s) detected"
            )

        # Check for CRITICAL severity events
        critical_events = [
            e for e in ctx.anomaly_events if e.severity == Severity.CRITICAL
        ]
        if critical_events:
            escalation_needed = True
            escalation_reasons.append(
                f"{len(critical_events)} CRITICAL anomaly event(s)"
            )

        ctx.metadata["escalation_needed"] = escalation_needed
        ctx.metadata["escalation_reasons"] = escalation_reasons

        if escalation_needed:
            logger.warning(
                "escalation_triggered",
                reasons=escalation_reasons,
            )

        return ctx

    def train(self, normal_data: pd.DataFrame) -> None:
        """Train the Sentinel agent on normal operation data.

        Also computes and sets the baseline statistics for the
        Diagnostician agent's z-score analysis.

        Args:
            normal_data: DataFrame of confirmed normal operation readings.

        Raises:
            ValueError: If normal_data is empty.
        """
        if normal_data.empty:
            raise ValueError("Cannot train on empty DataFrame")

        logger.info("training_start", rows=len(normal_data))

        # Train the sentinel detector
        self.sentinel.train(normal_data)

        # Compute and set baseline for diagnostician
        sensor_cols = [
            col for col in normal_data.columns
            if col in ["p_pdg", "p_tpt", "t_tpt", "p_mon_ckp",
                       "t_jus_ckp", "p_jus_ckgl", "t_jus_ckgl", "qgl"]
        ]

        baseline_stats: dict[str, dict[str, float]] = {}
        for col in sensor_cols:
            series = normal_data[col].dropna()
            if not series.empty:
                baseline_stats[col] = {
                    "mean": float(series.mean()),
                    "std": float(series.std()),
                }

        if baseline_stats:
            self.diagnostician.set_baseline(baseline_stats)

        logger.info(
            "training_complete",
            sentinel_trained=self.sentinel.is_trained,
            baseline_sensors=len(baseline_stats),
        )

    def get_status(self) -> dict[str, Any]:
        """Get the current status of the orchestrator and all agents.

        Returns:
            Dictionary containing status information for the orchestrator
            and each agent.
        """
        return {
            "orchestrator": {
                "state": self.current_state.value,
                "pipeline_runs": self._pipeline_count,
            },
            "agents": {
                "sentinel": {
                    "trained": self.sentinel.is_trained,
                    "status": "ready" if self.sentinel.is_trained else "untrained",
                },
                "diagnostician": {
                    "has_baseline": bool(self.diagnostician.baseline_stats),
                    "status": (
                        "ready" if self.diagnostician.baseline_stats else "no_baseline"
                    ),
                },
                "prescriptor": {
                    "status": "ready",
                },
                "compliance": {
                    "assessments": len(self.compliance.assessment_history),
                    "status": "ready",
                },
            },
        }
