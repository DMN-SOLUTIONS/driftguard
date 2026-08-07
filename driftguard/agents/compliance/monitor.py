"""Emissions monitoring and compliance checking for DriftGuard.

Provides the EmissionsMonitor class responsible for estimating methane emissions
from gas-lift operational data, checking against regulatory thresholds, and
generating audit-ready compliance reports.

The monitor uses gas-lift flow rate (QGL) readings as a proxy for potential
methane emissions, applying standard conversion factors and assumed leak rates
to estimate environmental impact.

Usage:
    from driftguard.agents.compliance.monitor import EmissionsMonitor

    monitor = EmissionsMonitor()
    emissions_kg = monitor.estimate_emissions(qgl_series, duration_hours=24.0)
    alert = monitor.check_compliance(emissions_kg)
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pandas as pd
import structlog

from driftguard.agents.compliance.thresholds import (
    CONVERSION_FACTORS,
    METHANE_LIMITS,
    REGULATORY_FRAMEWORKS,
    REPORTING_INTERVALS,
)
from driftguard.shared.schemas.events import ComplianceAlert

logger = structlog.get_logger(__name__)


class EmissionsMonitor:
    """Monitors methane emissions and assesses regulatory compliance.

    Estimates methane emissions from gas-lift flow rate data using standard
    conversion factors, checks estimates against regulatory thresholds,
    and generates structured reports for audit purposes.

    Attributes:
        limits: Active methane emission limits.
        conversion_factors: Gas-to-emissions conversion constants.
        alert_history: Running list of compliance alerts for reporting.
    """

    def __init__(self) -> None:
        """Initialize the EmissionsMonitor with regulatory thresholds."""
        self.limits = METHANE_LIMITS
        self.conversion_factors = CONVERSION_FACTORS
        self.alert_history: list[ComplianceAlert] = []

        logger.info(
            "emissions_monitor_initialized",
            max_daily_kg=self.limits["max_daily_kg"],
            max_hourly_kg=self.limits["max_hourly_kg"],
            max_intensity_percent=self.limits["max_intensity_percent"],
        )

    def estimate_emissions(
        self, qgl_readings: pd.Series, duration_hours: float
    ) -> float:
        """Estimate methane emissions from gas-lift flow rate data.

        Calculates potential methane emissions by applying:
        1. Average gas-lift flow rate over the measurement period
        2. Assumed leak rate fraction
        3. Methane fraction in gas composition
        4. Density conversion to mass (kg)

        The formula:
            emissions_kg = avg_flow_m3_per_day * (duration / 24) * leak_rate
                         * methane_fraction * methane_density

        Args:
            qgl_readings: Gas-lift flow rate measurements in m³/d.
            duration_hours: Duration of the measurement window in hours.

        Returns:
            Estimated methane emissions in kilograms.

        Raises:
            ValueError: If duration_hours is non-positive or qgl_readings is empty.
        """
        if duration_hours <= 0:
            raise ValueError(f"duration_hours must be positive, got {duration_hours}")

        if qgl_readings.empty:
            logger.warning("empty_qgl_readings", duration_hours=duration_hours)
            return 0.0

        # Drop NaN values for calculation
        valid_readings = qgl_readings.dropna()
        if valid_readings.empty:
            logger.warning("all_qgl_readings_nan", duration_hours=duration_hours)
            return 0.0

        # Calculate average flow rate in m³/day
        avg_flow_m3_per_day = float(valid_readings.mean())

        # Convert duration from hours to fraction of a day
        duration_days = duration_hours / self.conversion_factors["hours_per_day"]

        # Total volume of gas during period (m³)
        total_volume_m3 = avg_flow_m3_per_day * duration_days

        # Apply assumed leak rate
        leaked_volume_m3 = total_volume_m3 * self.conversion_factors["assumed_leak_rate"]

        # Apply methane fraction
        methane_volume_m3 = leaked_volume_m3 * self.conversion_factors["methane_fraction"]

        # Convert volume to mass (kg)
        emissions_kg = methane_volume_m3 * self.conversion_factors["methane_density_kg_per_m3"]

        logger.debug(
            "emissions_estimated",
            avg_flow_m3_per_day=round(avg_flow_m3_per_day, 2),
            duration_hours=duration_hours,
            total_volume_m3=round(total_volume_m3, 2),
            emissions_kg=round(emissions_kg, 4),
            num_readings=len(valid_readings),
        )

        return emissions_kg

    def check_compliance(self, estimated_emissions: float) -> ComplianceAlert:
        """Check estimated emissions against regulatory thresholds.

        Evaluates the estimated emissions value against both the daily limit
        and the warning/critical threshold fractions. Generates a ComplianceAlert
        indicating whether a violation has occurred.

        Args:
            estimated_emissions: Estimated methane emissions in kg.

        Returns:
            ComplianceAlert indicating current compliance status.
        """
        daily_limit = self.limits["max_daily_kg"]
        warning_fraction = self.limits["warning_threshold_fraction"]
        critical_fraction = self.limits["critical_threshold_fraction"]

        warning_threshold = daily_limit * warning_fraction
        critical_threshold = daily_limit * critical_fraction

        # Determine violation status
        violation = estimated_emissions > daily_limit

        # Determine applicable regulation reference
        if violation:
            report_reference = "NOPSEMA-ENV: Daily methane limit exceeded"
        elif estimated_emissions > critical_threshold:
            report_reference = "OGMP-2.0: Critical threshold approached (>95% of limit)"
        elif estimated_emissions > warning_threshold:
            report_reference = "OGMP-2.0: Warning threshold exceeded (>80% of limit)"
        else:
            report_reference = None

        alert = ComplianceAlert(
            timestamp=datetime.now(timezone.utc),
            metric="methane_emissions_daily_kg",
            current_value=round(estimated_emissions, 4),
            threshold=daily_limit,
            violation=violation,
            report_reference=report_reference,
        )

        # Track alert history
        self.alert_history.append(alert)

        log_method = logger.warning if violation else logger.info
        log_method(
            "compliance_check_complete",
            emissions_kg=round(estimated_emissions, 4),
            daily_limit_kg=daily_limit,
            violation=violation,
            report_reference=report_reference,
        )

        return alert

    def generate_report(self, alerts: list[ComplianceAlert]) -> dict[str, Any]:
        """Generate an audit-ready compliance report from a set of alerts.

        Produces a structured report containing summary statistics, violation
        details, applicable regulatory frameworks, and recommendations.
        Suitable for regulatory submission or internal audit.

        Args:
            alerts: List of ComplianceAlert objects to include in the report.

        Returns:
            Dictionary containing the structured compliance report with keys:
            - report_metadata: generation time, period, framework references
            - summary: total alerts, violations, compliance rate
            - violations: detailed list of threshold breaches
            - recommendations: suggested follow-up actions
        """
        now = datetime.now(timezone.utc)

        violations = [a for a in alerts if a.violation]
        warnings = [a for a in alerts if a.report_reference and not a.violation]
        compliant = [a for a in alerts if not a.violation and not a.report_reference]

        total_alerts = len(alerts)
        compliance_rate = (
            (total_alerts - len(violations)) / total_alerts * 100.0
            if total_alerts > 0
            else 100.0
        )

        report: dict[str, Any] = {
            "report_metadata": {
                "generated_at": now.isoformat(),
                "report_type": "compliance_assessment",
                "reporting_interval": REPORTING_INTERVALS["daily"]["description"],
                "applicable_frameworks": [
                    {"code": fw["code"], "name": fw["name"]}
                    for fw in REGULATORY_FRAMEWORKS
                ],
            },
            "summary": {
                "total_assessments": total_alerts,
                "violations": len(violations),
                "warnings": len(warnings),
                "compliant": len(compliant),
                "compliance_rate_percent": round(compliance_rate, 2),
            },
            "violations": [
                {
                    "timestamp": v.timestamp.isoformat(),
                    "metric": v.metric,
                    "current_value": v.current_value,
                    "threshold": v.threshold,
                    "exceedance_percent": round(
                        (v.current_value - v.threshold) / v.threshold * 100.0, 2
                    ),
                    "regulation_reference": v.report_reference,
                }
                for v in violations
            ],
            "warnings": [
                {
                    "timestamp": w.timestamp.isoformat(),
                    "metric": w.metric,
                    "current_value": w.current_value,
                    "threshold": w.threshold,
                    "regulation_reference": w.report_reference,
                }
                for w in warnings
            ],
            "recommendations": self._generate_recommendations(violations, warnings),
        }

        logger.info(
            "compliance_report_generated",
            total_assessments=total_alerts,
            violations=len(violations),
            compliance_rate=round(compliance_rate, 2),
        )

        return report

    def _generate_recommendations(
        self,
        violations: list[ComplianceAlert],
        warnings: list[ComplianceAlert],
    ) -> list[str]:
        """Generate compliance recommendations based on alert status.

        Args:
            violations: List of threshold-breaching alerts.
            warnings: List of warning-level alerts.

        Returns:
            List of actionable recommendation strings.
        """
        recommendations: list[str] = []

        if violations:
            recommendations.extend([
                "Immediate investigation required for emission limit exceedances",
                "Initiate leak detection and repair (LDAR) survey",
                "Review gas-lift system integrity and valve seals",
                "Submit regulatory notification within 24 hours per NOPSEMA requirements",
            ])

        if warnings:
            recommendations.extend([
                "Schedule preventive maintenance for gas-lift system",
                "Increase monitoring frequency to hourly intervals",
                "Review operational parameters for emission reduction opportunities",
            ])

        if not violations and not warnings:
            recommendations.append(
                "Continue routine monitoring at current intervals"
            )

        return recommendations
