"""Compliance Agent: Regulatory audit, methane tracking, and reporting.

The Compliance agent continuously monitors operational data for regulatory
compliance, estimates methane emissions from gas-lift operations, and
generates audit-ready reports. It operates independently of the anomaly
detection pipeline, providing a parallel compliance assurance layer.

Usage:
    from driftguard.agents.compliance.agent import ComplianceAgent
    from driftguard.shared.config import get_settings

    agent = ComplianceAgent(config=get_settings())
    alerts = agent.assess(readings_df, time_window_hours=24.0)
    status = agent.get_compliance_status()
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pandas as pd
import structlog

from driftguard.agents.compliance.monitor import EmissionsMonitor
from driftguard.agents.compliance.thresholds import (
    METHANE_LIMITS,
    REPORTING_INTERVALS,
)
from driftguard.shared.schemas.events import ComplianceAlert

logger = structlog.get_logger(__name__)


class ComplianceAgent:
    """Agent responsible for regulatory compliance assessment.

    Performs continuous compliance monitoring by estimating methane emissions
    from gas-lift data, checking against regulatory thresholds, and maintaining
    an audit trail of compliance status.

    Attributes:
        config: Application configuration settings.
        monitor: EmissionsMonitor instance for emissions calculations.
        assessment_history: Historical record of compliance assessments.
    """

    def __init__(self, config: Any) -> None:
        """Initialize the Compliance agent.

        Args:
            config: Application configuration (typically Settings instance).
        """
        self.config = config
        self.monitor = EmissionsMonitor()
        self.assessment_history: list[ComplianceAlert] = []
        self._last_assessment_time: datetime | None = None

        logger.info(
            "compliance_agent_initialized",
            max_daily_kg=METHANE_LIMITS["max_daily_kg"],
            max_intensity_percent=METHANE_LIMITS["max_intensity_percent"],
        )

    def assess(
        self,
        readings: pd.DataFrame,
        time_window_hours: float = 24.0,
    ) -> list[ComplianceAlert]:
        """Perform a full compliance assessment on operational readings.

        Processes a DataFrame of sensor readings to estimate emissions and
        check compliance across the specified time window. The assessment
        handles both overall period emissions and sub-period (hourly) checks.

        Args:
            readings: DataFrame with sensor columns including 'qgl' (gas-lift
                flow rate in m³/d). Index should be a DatetimeIndex or the
                DataFrame should contain a 'timestamp' column.
            time_window_hours: Duration of the assessment window in hours.
                Defaults to 24.0 for daily compliance checks.

        Returns:
            List of ComplianceAlert objects generated during assessment.
        """
        logger.info(
            "compliance_assessment_started",
            num_rows=len(readings),
            time_window_hours=time_window_hours,
        )

        alerts: list[ComplianceAlert] = []

        # Extract QGL column
        qgl_column = self._extract_qgl_column(readings)
        if qgl_column is None:
            logger.error("qgl_column_not_found", columns=list(readings.columns))
            # Generate a non-violation alert indicating data issue
            alert = ComplianceAlert(
                timestamp=datetime.now(timezone.utc),
                metric="data_quality",
                current_value=0.0,
                threshold=0.0,
                violation=False,
                report_reference="Data quality issue: QGL column not found in readings",
            )
            alerts.append(alert)
            return alerts

        # Overall period assessment
        overall_emissions = self.monitor.estimate_emissions(
            qgl_column, duration_hours=time_window_hours
        )
        overall_alert = self.monitor.check_compliance(overall_emissions)
        alerts.append(overall_alert)

        # Hourly sub-period assessment (if time window > 1 hour)
        if time_window_hours > 1.0:
            hourly_alerts = self._assess_hourly(readings, qgl_column)
            alerts.extend(hourly_alerts)

        # Update history
        self.assessment_history.extend(alerts)
        self._last_assessment_time = datetime.now(timezone.utc)

        violations = [a for a in alerts if a.violation]
        logger.info(
            "compliance_assessment_complete",
            total_alerts=len(alerts),
            violations=len(violations),
            overall_emissions_kg=round(overall_emissions, 4),
        )

        return alerts

    def get_compliance_status(self) -> dict[str, Any]:
        """Get the current compliance posture summary.

        Returns a dictionary with the overall compliance status, recent
        assessment results, and reporting schedule information.

        Returns:
            Dictionary containing:
            - status: Overall compliance status ('compliant', 'warning', 'violation')
            - last_assessment: Timestamp of most recent assessment
            - total_assessments: Number of assessments performed
            - total_violations: Count of violations detected
            - compliance_rate: Percentage of compliant assessments
            - current_limits: Active regulatory limits
            - next_report_due: When the next compliance report is due
            - report: Full audit report if there are assessments
        """
        total = len(self.assessment_history)
        violations = sum(1 for a in self.assessment_history if a.violation)
        warnings = sum(
            1 for a in self.assessment_history
            if a.report_reference and not a.violation
        )

        # Determine overall status
        if violations > 0:
            status = "violation"
        elif warnings > 0:
            status = "warning"
        else:
            status = "compliant"

        compliance_rate = (
            (total - violations) / total * 100.0 if total > 0 else 100.0
        )

        result: dict[str, Any] = {
            "status": status,
            "last_assessment": (
                self._last_assessment_time.isoformat()
                if self._last_assessment_time
                else None
            ),
            "total_assessments": total,
            "total_violations": violations,
            "total_warnings": warnings,
            "compliance_rate_percent": round(compliance_rate, 2),
            "current_limits": METHANE_LIMITS,
            "reporting_schedule": {
                interval: config["description"]
                for interval, config in REPORTING_INTERVALS.items()
            },
        }

        # Generate a report if there's assessment history
        if self.assessment_history:
            result["report"] = self.monitor.generate_report(self.assessment_history)

        logger.info(
            "compliance_status_retrieved",
            status=status,
            compliance_rate=round(compliance_rate, 2),
            total_assessments=total,
            violations=violations,
        )

        return result

    def _extract_qgl_column(self, readings: pd.DataFrame) -> pd.Series | None:
        """Extract the gas-lift flow rate column from readings.

        Searches for common column name variants for the QGL sensor.

        Args:
            readings: Input DataFrame with sensor data.

        Returns:
            Series of QGL values, or None if column not found.
        """
        # Check common column names
        qgl_variants = ["qgl", "QGL", "Qgl", "gas_lift_flow", "q_gl", "QGL(m3/d)"]

        for variant in qgl_variants:
            if variant in readings.columns:
                return readings[variant]

        # Check for partial match
        for col in readings.columns:
            if "qgl" in col.lower() or "gas_lift" in col.lower():
                return readings[col]

        return None

    def _assess_hourly(
        self, readings: pd.DataFrame, qgl_column: pd.Series
    ) -> list[ComplianceAlert]:
        """Perform hourly sub-period emissions assessment.

        Splits the data into hourly chunks and checks each against the
        hourly emission limit.

        Args:
            readings: Full DataFrame of sensor readings.
            qgl_column: Extracted QGL series.

        Returns:
            List of ComplianceAlert objects for hourly checks.
        """
        hourly_alerts: list[ComplianceAlert] = []
        hourly_limit = METHANE_LIMITS["max_hourly_kg"]

        # Determine number of hourly segments
        total_readings = len(qgl_column)
        if total_readings == 0:
            return hourly_alerts

        # Attempt to use DatetimeIndex for proper hourly grouping
        if isinstance(readings.index, pd.DatetimeIndex):
            hourly_groups = qgl_column.resample("1h")
            for _hour, group in hourly_groups:
                if group.empty:
                    continue
                hourly_emissions = self.monitor.estimate_emissions(group, duration_hours=1.0)
                if hourly_emissions > hourly_limit:
                    alert = ComplianceAlert(
                        timestamp=datetime.now(timezone.utc),
                        metric="methane_emissions_hourly_kg",
                        current_value=round(hourly_emissions, 4),
                        threshold=hourly_limit,
                        violation=True,
                        report_reference="NOPSEMA-ENV: Hourly methane spike detected",
                    )
                    hourly_alerts.append(alert)
        else:
            # Fallback: split into equal-sized chunks assuming uniform sampling
            # Estimate readings per hour (assume 1 reading per second as default)
            readings_per_hour = max(1, total_readings // 24)
            for i in range(0, total_readings, readings_per_hour):
                chunk = qgl_column.iloc[i : i + readings_per_hour]
                if chunk.empty:
                    continue
                hourly_emissions = self.monitor.estimate_emissions(
                    chunk, duration_hours=1.0
                )
                if hourly_emissions > hourly_limit:
                    alert = ComplianceAlert(
                        timestamp=datetime.now(timezone.utc),
                        metric="methane_emissions_hourly_kg",
                        current_value=round(hourly_emissions, 4),
                        threshold=hourly_limit,
                        violation=True,
                        report_reference="NOPSEMA-ENV: Hourly methane spike detected",
                    )
                    hourly_alerts.append(alert)

        if hourly_alerts:
            logger.warning(
                "hourly_violations_detected",
                count=len(hourly_alerts),
                hourly_limit_kg=hourly_limit,
            )

        return hourly_alerts
