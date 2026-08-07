"""Predefined action templates for the Prescriptor agent.

Maps 3W dataset event types to recommended remediation actions, forming the
knowledge base that the Prescriptor agent uses to generate prescriptions.
Each action template includes operational parameters, cost estimates, and
risk assessments for downstream decision-making.

Event Type Mapping (from 3W dataset):
    1: Abrupt Increase of BSW (Basic Sediment and Water)
    2: Spurious Closure of DHSV (Downhole Safety Valve)
    3: Severe Slugging
    4: Flow Instability
    5: Rapid Productivity Loss
    6: Quick Restriction in Production Choke
    7: Scaling in Production Choke
    8: Hydrate in Production Line
"""

from __future__ import annotations

from typing import Any


# =============================================================================
# Individual Action Definitions
# =============================================================================

REDUCE_CHOKE_OPENING: dict[str, Any] = {
    "description": "Reduce production choke opening to stabilize flow",
    "priority": 2,
    "action_type": "AUTOMATED",
    "estimated_cost": 500.0,
    "risk_level": "low",
    "parameters": {
        "target_reduction_percent": 15,
        "ramp_rate_per_minute": 2,
        "stabilization_wait_minutes": 30,
    },
}

INSPECT_DHSV: dict[str, Any] = {
    "description": "Inspect Downhole Safety Valve for spurious closure or malfunction",
    "priority": 1,
    "action_type": "MANUAL",
    "estimated_cost": 15000.0,
    "risk_level": "medium",
    "parameters": {
        "inspection_type": "full_diagnostic",
        "requires_well_shutdown": True,
        "estimated_duration_hours": 8,
    },
}

ADJUST_GAS_LIFT: dict[str, Any] = {
    "description": "Adjust gas-lift injection rate to optimize production stability",
    "priority": 2,
    "action_type": "AUTOMATED",
    "estimated_cost": 200.0,
    "risk_level": "low",
    "parameters": {
        "adjustment_percent": 10,
        "direction": "increase",
        "monitoring_interval_minutes": 15,
    },
}

SCHEDULE_PIGGING: dict[str, Any] = {
    "description": "Schedule pipeline pigging to clear blockages or deposits",
    "priority": 3,
    "action_type": "MANUAL",
    "estimated_cost": 25000.0,
    "risk_level": "medium",
    "parameters": {
        "pig_type": "cleaning",
        "pipeline_section": "production_line",
        "requires_production_shutdown": True,
    },
}

EMERGENCY_SHUTDOWN: dict[str, Any] = {
    "description": "Initiate emergency well shutdown due to critical safety concern",
    "priority": 1,
    "action_type": "ESCALATE",
    "estimated_cost": 100000.0,
    "risk_level": "high",
    "parameters": {
        "shutdown_type": "emergency",
        "isolation_valves": ["DHSV", "surface_wing", "master_valve"],
        "notification_list": ["operations_manager", "safety_officer", "field_engineer"],
    },
}

NOTIFY_OPERATOR: dict[str, Any] = {
    "description": "Notify field operator for manual inspection and assessment",
    "priority": 2,
    "action_type": "MANUAL",
    "estimated_cost": 0.0,
    "risk_level": "low",
    "parameters": {
        "notification_channels": ["sms", "email", "control_room_alarm"],
        "urgency": "standard",
        "response_deadline_hours": 4,
    },
}

APPLY_CHEMICAL_INJECTION: dict[str, Any] = {
    "description": "Inject chemical inhibitor to address scaling or hydrate formation",
    "priority": 2,
    "action_type": "AUTOMATED",
    "estimated_cost": 5000.0,
    "risk_level": "low",
    "parameters": {
        "chemical_type": "inhibitor",
        "injection_point": "wellhead",
        "dosage_rate_lph": 5.0,
    },
}

INCREASE_SEPARATOR_CAPACITY: dict[str, Any] = {
    "description": "Increase separator capacity to handle elevated BSW",
    "priority": 2,
    "action_type": "MANUAL",
    "estimated_cost": 3000.0,
    "risk_level": "low",
    "parameters": {
        "target_capacity_increase_percent": 20,
        "requires_rerouting": False,
    },
}

APPLY_METHANOL_INJECTION: dict[str, Any] = {
    "description": "Inject methanol to dissolve hydrate blockage in production line",
    "priority": 1,
    "action_type": "AUTOMATED",
    "estimated_cost": 8000.0,
    "risk_level": "medium",
    "parameters": {
        "chemical_type": "methanol",
        "injection_point": "upstream_of_choke",
        "dosage_rate_lph": 10.0,
        "monitoring_interval_minutes": 30,
    },
}


# =============================================================================
# Action Catalog: Event Type → Recommended Actions
# =============================================================================

ACTION_CATALOG: dict[int, list[dict[str, Any]]] = {
    # Event Type 1: Abrupt Increase of BSW
    1: [
        REDUCE_CHOKE_OPENING,
        INCREASE_SEPARATOR_CAPACITY,
        NOTIFY_OPERATOR,
    ],
    # Event Type 2: Spurious Closure of DHSV
    2: [
        INSPECT_DHSV,
        NOTIFY_OPERATOR,
        EMERGENCY_SHUTDOWN,
    ],
    # Event Type 3: Severe Slugging
    3: [
        REDUCE_CHOKE_OPENING,
        ADJUST_GAS_LIFT,
        NOTIFY_OPERATOR,
    ],
    # Event Type 4: Flow Instability
    4: [
        ADJUST_GAS_LIFT,
        REDUCE_CHOKE_OPENING,
        NOTIFY_OPERATOR,
    ],
    # Event Type 5: Rapid Productivity Loss
    5: [
        NOTIFY_OPERATOR,
        INSPECT_DHSV,
        SCHEDULE_PIGGING,
    ],
    # Event Type 6: Quick Restriction in Production Choke
    6: [
        SCHEDULE_PIGGING,
        APPLY_CHEMICAL_INJECTION,
        NOTIFY_OPERATOR,
    ],
    # Event Type 7: Scaling in Production Choke
    7: [
        APPLY_CHEMICAL_INJECTION,
        SCHEDULE_PIGGING,
        NOTIFY_OPERATOR,
    ],
    # Event Type 8: Hydrate in Production Line
    8: [
        APPLY_METHANOL_INJECTION,
        SCHEDULE_PIGGING,
        EMERGENCY_SHUTDOWN,
    ],
}

# Default actions when event type is unknown or unmapped
DEFAULT_ACTIONS: list[dict[str, Any]] = [
    NOTIFY_OPERATOR,
    REDUCE_CHOKE_OPENING,
]

# =============================================================================
# Risk Level Ordering (for sorting and comparison)
# =============================================================================

RISK_LEVEL_ORDER: dict[str, int] = {
    "low": 1,
    "medium": 2,
    "high": 3,
    "critical": 4,
}

# =============================================================================
# Urgency-to-Event-Type Heuristic Mapping
# =============================================================================

URGENCY_EVENT_MAP: dict[str, list[int]] = {
    "immediate": [2, 8],
    "next_shift": [1, 3, 4, 5],
    "routine": [6, 7],
}
