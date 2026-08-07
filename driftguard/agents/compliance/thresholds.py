"""Regulatory thresholds and compliance frameworks for emissions monitoring.

Defines the regulatory limits, reporting intervals, and applicable frameworks
used by the Compliance agent to assess operational compliance with methane
emission regulations.

References:
    - NOPSEMA Environment Regulations (Australia)
    - OGMP 2.0 (Oil & Gas Methane Partnership)
    - EPA Subpart W (US EPA Greenhouse Gas Reporting)
    - Safeguard Mechanism (Australian Clean Energy Regulator)
"""

from __future__ import annotations

from typing import Any


# =============================================================================
# Methane Emission Limits
# =============================================================================

METHANE_LIMITS: dict[str, float] = {
    # Maximum methane intensity as percentage of total gas production
    "max_intensity_percent": 0.2,
    # Maximum daily methane emissions in kilograms
    "max_daily_kg": 100.0,
    # Maximum hourly methane emissions in kilograms (spike threshold)
    "max_hourly_kg": 10.0,
    # Maximum annual methane emissions in tonnes
    "max_annual_tonnes": 36.5,
    # Warning threshold as fraction of max (triggers early alert)
    "warning_threshold_fraction": 0.8,
    # Critical threshold as fraction of max (triggers immediate response)
    "critical_threshold_fraction": 0.95,
}


# =============================================================================
# Reporting Intervals
# =============================================================================

REPORTING_INTERVALS: dict[str, dict[str, Any]] = {
    "real_time": {
        "interval_hours": 1.0,
        "description": "Continuous monitoring with hourly aggregation",
        "report_type": "operational",
    },
    "daily": {
        "interval_hours": 24.0,
        "description": "Daily compliance summary for operational review",
        "report_type": "compliance_summary",
    },
    "weekly": {
        "interval_hours": 168.0,
        "description": "Weekly trend analysis and performance report",
        "report_type": "trend_analysis",
    },
    "monthly": {
        "interval_hours": 720.0,
        "description": "Monthly regulatory submission report",
        "report_type": "regulatory_submission",
    },
    "quarterly": {
        "interval_hours": 2160.0,
        "description": "Quarterly audit report for regulatory bodies",
        "report_type": "audit_report",
    },
    "annual": {
        "interval_hours": 8760.0,
        "description": "Annual emissions inventory and compliance certification",
        "report_type": "annual_inventory",
    },
}


# =============================================================================
# Regulatory Frameworks
# =============================================================================

REGULATORY_FRAMEWORKS: list[dict[str, str]] = [
    {
        "code": "NOPSEMA-ENV",
        "name": "NOPSEMA Environment Regulations",
        "jurisdiction": "Australia",
        "description": (
            "National Offshore Petroleum Safety and Environmental Management "
            "Authority regulations for offshore petroleum activities"
        ),
        "reference_url": "https://www.nopsema.gov.au/offshore-industry/environment",
    },
    {
        "code": "OGMP-2.0",
        "name": "Oil & Gas Methane Partnership 2.0",
        "jurisdiction": "International",
        "description": (
            "UNEP-led framework for credible methane emissions reporting "
            "and reduction commitments by oil and gas companies"
        ),
        "reference_url": "https://ogmpartnership.com/",
    },
    {
        "code": "EPA-SUBPART-W",
        "name": "EPA Subpart W - Petroleum and Natural Gas Systems",
        "jurisdiction": "United States",
        "description": (
            "US EPA mandatory greenhouse gas reporting rule for petroleum "
            "and natural gas systems under 40 CFR Part 98"
        ),
        "reference_url": "https://www.epa.gov/ghgreporting/subpart-w",
    },
    {
        "code": "SAFEGUARD",
        "name": "Safeguard Mechanism",
        "jurisdiction": "Australia",
        "description": (
            "Australian Clean Energy Regulator's mechanism requiring large "
            "facilities to keep emissions below set baselines"
        ),
        "reference_url": "https://www.cleanenergyregulator.gov.au/NGER/The-safeguard-mechanism",
    },
    {
        "code": "EU-METHANE-REG",
        "name": "EU Methane Regulation",
        "jurisdiction": "European Union",
        "description": (
            "EU regulation on methane emissions reduction in the energy sector, "
            "requiring measurement, reporting, and leak detection and repair"
        ),
        "reference_url": "https://energy.ec.europa.eu/topics/oil-gas-and-coal/methane-emissions_en",
    },
]


# =============================================================================
# Gas-to-Emissions Conversion Constants
# =============================================================================

CONVERSION_FACTORS: dict[str, float] = {
    # Methane density at standard conditions (kg/m³)
    "methane_density_kg_per_m3": 0.668,
    # Methane fraction in gas-lift gas (typical composition)
    "methane_fraction": 0.85,
    # Global Warming Potential of methane over 100 years (AR6)
    "gwp_100_ch4": 29.8,
    # Leak rate assumption for gas-lift systems (fraction of total flow)
    "assumed_leak_rate": 0.002,
    # Hours per day for unit conversion
    "hours_per_day": 24.0,
}
