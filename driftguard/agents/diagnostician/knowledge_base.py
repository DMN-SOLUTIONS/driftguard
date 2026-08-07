"""Domain knowledge base for the Diagnostician Agent.

Contains event signatures, failure mode descriptions, and sensor pattern
mappings derived from the Petrobras 3W dataset documentation and domain
expertise in offshore oil & gas well monitoring.

References:
    - 3W Dataset: https://github.com/petrobras/3W
    - Event types 1-8 as defined in the 3W methodology paper.
"""

from __future__ import annotations


# =============================================================================
# Event Signatures
# =============================================================================

# Maps event type names to expected sensor deviation patterns.
# Each pattern specifies the sensor name and expected direction of deviation:
#   "up"   = sensor reading increases significantly above baseline
#   "down" = sensor reading decreases significantly below baseline
#   "oscillating" = sensor shows high-frequency oscillation (high variance)
#   "gradual_down" / "gradual_up" = slow monotonic drift

EVENT_SIGNATURES: dict[str, dict[str, str]] = {
    "bsw_increase": {
        # Event 1: Increase in BSW (Basic Sediment & Water)
        # Water breakthrough causes pressure redistribution
        "p_pdg": "down",
        "p_tpt": "down",
        "qgl": "up",
    },
    "dhsv_closure": {
        # Event 2: Downhole Safety Valve (DHSV) unplanned closure
        # Rapid pressure drop as flow is interrupted
        "p_pdg": "down",
        "p_tpt": "down",
        "t_tpt": "down",
        "qgl": "down",
    },
    "severe_slugging": {
        # Event 3: Severe slugging in production line
        # Cyclic liquid accumulation and blowthrough
        "p_pdg": "oscillating",
        "p_tpt": "oscillating",
        "p_mon_ckp": "oscillating",
        "t_jus_ckp": "oscillating",
    },
    "flow_instability": {
        # Event 4: Flow instability / intermittent flow
        # High variance in choke pressure without regular periodicity
        "p_mon_ckp": "oscillating",
        "p_jus_ckgl": "oscillating",
        "t_jus_ckp": "oscillating",
    },
    "rapid_productivity_loss": {
        # Event 5: Rapid productivity loss
        # Gradual decline in bottomhole pressure and flow
        "p_pdg": "gradual_down",
        "p_tpt": "gradual_down",
        "qgl": "down",
    },
    "pck_restriction": {
        # Event 6: Restriction in production choke (PCK)
        # Upstream pressure builds as flow area narrows
        "p_mon_ckp": "up",
        "t_jus_ckp": "down",
        "p_pdg": "up",
    },
    "scaling_in_pck": {
        # Event 7: Scaling (mineral deposition) in production choke
        # Gradual restriction with thermal effects from deposit growth
        "p_mon_ckp": "gradual_up",
        "t_jus_ckp": "down",
        "t_tpt": "down",
    },
    "hydrate_formation": {
        # Event 8: Hydrate formation in production line
        # Ice-like plug forms; pressure drops and temperature drops
        "p_pdg": "down",
        "t_tpt": "down",
        "t_jus_ckp": "down",
        "p_mon_ckp": "down",
    },
}

# Mapping from numeric 3W event class to signature name
EVENT_CLASS_TO_NAME: dict[int, str] = {
    0: "normal",
    1: "bsw_increase",
    2: "dhsv_closure",
    3: "severe_slugging",
    4: "flow_instability",
    5: "rapid_productivity_loss",
    6: "pck_restriction",
    7: "scaling_in_pck",
    8: "hydrate_formation",
}


# =============================================================================
# Failure Modes
# =============================================================================

# Maps failure mode names to detailed descriptions and typical indicators
# for operator-facing reports.

FAILURE_MODES: dict[str, dict[str, str | list[str]]] = {
    "bsw_increase": {
        "description": (
            "Increase in Basic Sediment & Water (BSW) fraction. Water from the "
            "reservoir or injection is breaking through into the production stream, "
            "altering fluid density and flow characteristics."
        ),
        "typical_indicators": [
            "Drop in bottomhole pressure (P-PDG)",
            "Altered flow rates and gas-lift demand",
            "Change in fluid density affecting pressure gradient",
        ],
        "urgency": "next_shift",
    },
    "dhsv_closure": {
        "description": (
            "Unplanned closure of the Downhole Safety Valve (DHSV). This "
            "emergency barrier has activated, completely interrupting production "
            "flow from the well."
        ),
        "typical_indicators": [
            "Rapid and severe drop in P-PDG",
            "Simultaneous pressure and temperature drop at TPT",
            "Loss of gas-lift flow",
        ],
        "urgency": "immediate",
    },
    "severe_slugging": {
        "description": (
            "Severe slugging in the production riser or flowline. Liquid "
            "accumulates at the riser base and is periodically expelled in "
            "high-velocity slugs, causing dangerous pressure oscillations."
        ),
        "typical_indicators": [
            "Regular oscillations in P-PDG and P-TPT",
            "Periodic pressure spikes at production choke",
            "Cyclic temperature variations downstream of choke",
        ],
        "urgency": "immediate",
    },
    "flow_instability": {
        "description": (
            "Intermittent or unstable multiphase flow regime. Flow alternates "
            "between phases without the regular periodicity of slugging, "
            "causing erratic pressures and production inefficiency."
        ),
        "typical_indicators": [
            "High variance in P-MON-CKP without regular period",
            "Erratic temperature downstream of choke",
            "Unstable gas-lift choke pressure",
        ],
        "urgency": "next_shift",
    },
    "rapid_productivity_loss": {
        "description": (
            "Rapid decline in well productivity. The reservoir-to-wellbore "
            "connection is degrading, possibly from formation damage, sand "
            "production, or near-wellbore plugging."
        ),
        "typical_indicators": [
            "Gradual monotonic decline in P-PDG",
            "Declining P-TPT tracking PDG decline",
            "Reduced gas-lift efficiency",
        ],
        "urgency": "next_shift",
    },
    "pck_restriction": {
        "description": (
            "Restriction developing in the production choke (PCK). Flow area "
            "is reducing due to erosion debris, paraffin, or mechanical failure, "
            "causing upstream pressure buildup."
        ),
        "typical_indicators": [
            "Rising pressure upstream of production choke (P-MON-CKP)",
            "Temperature drop downstream of choke (Joule-Thomson effect)",
            "Possible increase in bottomhole pressure",
        ],
        "urgency": "next_shift",
    },
    "scaling_in_pck": {
        "description": (
            "Mineral scale deposition in the production choke. Calcium carbonate "
            "or barium sulfate is gradually narrowing the flow path, causing "
            "a progressive restriction with associated thermal changes."
        ),
        "typical_indicators": [
            "Gradual rise in P-MON-CKP over hours/days",
            "Temperature decrease at TPT and downstream of choke",
            "Slow onset distinguishes from sudden restriction",
        ],
        "urgency": "routine",
    },
    "hydrate_formation": {
        "description": (
            "Gas hydrate formation in the production system. Ice-like crystalline "
            "structures of water and gas are forming, potentially plugging the "
            "flowline. Requires immediate intervention to prevent complete blockage."
        ),
        "typical_indicators": [
            "Pressure drop at PDG as flow is restricted",
            "Temperature drop at TPT (conditions entering hydrate stability zone)",
            "Temperature drop downstream of choke",
            "Pressure decline at choke inlet",
        ],
        "urgency": "immediate",
    },
}


# =============================================================================
# Sensor Metadata
# =============================================================================

# Sensor names used in the SensorReading model
SENSOR_NAMES: list[str] = [
    "p_pdg",
    "p_tpt",
    "t_tpt",
    "p_mon_ckp",
    "t_jus_ckp",
    "p_jus_ckgl",
    "t_jus_ckgl",
    "qgl",
]

# Human-readable sensor descriptions for reports
SENSOR_DESCRIPTIONS: dict[str, str] = {
    "p_pdg": "Pressure at PDG (bottomhole)",
    "p_tpt": "Pressure at TPT (tubing)",
    "t_tpt": "Temperature at TPT (tubing)",
    "p_mon_ckp": "Pressure upstream of production choke",
    "t_jus_ckp": "Temperature downstream of production choke",
    "p_jus_ckgl": "Pressure downstream of gas-lift choke",
    "t_jus_ckgl": "Temperature downstream of gas-lift choke",
    "qgl": "Gas-lift flow rate",
}
