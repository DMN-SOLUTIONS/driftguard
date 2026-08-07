"""Prescriptor Agent: Maps diagnoses to actionable remediation plans.

The Prescriptor agent receives a Diagnosis from the Diagnostician and generates
a prioritized Prescription of remediation actions. It leverages the action library
to select appropriate responses based on event type, urgency, and risk tolerance.

Usage:
    from driftguard.agents.prescriptor.agent import PrescriptorAgent
    from driftguard.shared.config import get_settings

    agent = PrescriptorAgent(config=get_settings())
    prescription = agent.prescribe(diagnosis)
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import structlog

from driftguard.agents.prescriptor.action_library import (
    ACTION_CATALOG,
    DEFAULT_ACTIONS,
    RISK_LEVEL_ORDER,
    URGENCY_EVENT_MAP,
)
from driftguard.shared.schemas.events import (
    Action,
    ActionType,
    Diagnosis,
    Prescription,
)

logger = structlog.get_logger(__name__)


class PrescriptorAgent:
    """Agent responsible for generating remediation prescriptions.

    Takes a Diagnosis object and maps it to a prioritized list of actions
    from the predefined action library, assessing overall risk and determining
    whether human approval is required.

    Attributes:
        config: Application configuration settings.
    """

    def __init__(self, config: Any) -> None:
        """Initialize the Prescriptor agent.

        Args:
            config: Application configuration (typically Settings instance).
        """
        self.config = config
        logger.info("prescriptor_agent_initialized", escalation_enabled=getattr(config, "escalation_enabled", True))

    def prescribe(self, diagnosis: Diagnosis) -> Prescription:
        """Generate a prescription of remediation actions for a diagnosis.

        Maps the diagnosis to appropriate actions from the action library
        based on the probable cause and recommended urgency. Actions are
        ranked by priority and risk, and the overall prescription risk level
        is determined by the highest-risk action included.

        Args:
            diagnosis: Root cause analysis from the Diagnostician agent.

        Returns:
            A Prescription containing prioritized, assessed actions.
        """
        logger.info(
            "prescribing_actions",
            event_id=str(diagnosis.event_id),
            probable_cause=diagnosis.probable_cause,
            urgency=diagnosis.recommended_urgency,
        )

        # Resolve event type from diagnosis
        event_type = self._resolve_event_type(diagnosis)

        # Retrieve action templates from catalog
        action_templates = ACTION_CATALOG.get(event_type, DEFAULT_ACTIONS)

        logger.debug(
            "action_templates_resolved",
            event_type=event_type,
            num_actions=len(action_templates),
        )

        # Convert templates to Action models
        actions = [
            Action(
                description=template["description"],
                priority=template["priority"],
                action_type=ActionType(template["action_type"]),
                parameters=template.get("parameters", {}),
            )
            for template in action_templates
        ]

        # Rank actions by priority and risk
        actions = self.rank_actions(actions)

        # Determine overall risk level (highest risk among all actions)
        overall_risk = self._assess_overall_risk(action_templates)

        # Calculate total estimated cost
        total_cost = sum(
            template.get("estimated_cost", 0.0) for template in action_templates
        )

        # Build prescription
        prescription = Prescription(
            diagnosis_id=diagnosis.event_id,
            actions=actions,
            estimated_cost=total_cost,
            risk_level=overall_risk,
            requires_human_approval=False,  # Will be updated below
        )

        # Determine if human approval is needed
        prescription.requires_human_approval = self.requires_human_approval(prescription)

        logger.info(
            "prescription_generated",
            event_id=str(diagnosis.event_id),
            num_actions=len(actions),
            risk_level=overall_risk,
            estimated_cost=total_cost,
            requires_approval=prescription.requires_human_approval,
        )

        return prescription

    def rank_actions(self, actions: list[Action]) -> list[Action]:
        """Rank actions by priority (ascending) and risk level.

        Actions with lower priority numbers execute first. Within the same
        priority, ESCALATE actions are placed last to allow automated
        mitigations to run first.

        Args:
            actions: Unordered list of Action objects.

        Returns:
            Actions sorted by priority (1=first) with tie-breaking by action type.
        """
        # Define action type ordering for tie-breaking
        action_type_order = {
            ActionType.AUTOMATED: 0,
            ActionType.MANUAL: 1,
            ActionType.ESCALATE: 2,
        }

        return sorted(
            actions,
            key=lambda a: (a.priority, action_type_order.get(a.action_type, 99)),
        )

    def requires_human_approval(self, prescription: Prescription) -> bool:
        """Determine whether a prescription requires human sign-off.

        Human approval is required when:
        - Any action is of type ESCALATE
        - The overall risk level is HIGH or CRITICAL
        - Escalation is enabled in the configuration

        Args:
            prescription: The prescription to evaluate.

        Returns:
            True if human approval is required before execution.
        """
        escalation_enabled = getattr(self.config, "escalation_enabled", True)

        if not escalation_enabled:
            logger.debug("escalation_disabled", risk_level=prescription.risk_level)
            return False

        # Check for ESCALATE-type actions
        has_escalation = any(
            action.action_type == ActionType.ESCALATE
            for action in prescription.actions
        )

        # Check for high risk level
        high_risk = prescription.risk_level in ("high", "critical")

        requires_approval = has_escalation or high_risk

        if requires_approval:
            logger.info(
                "human_approval_required",
                has_escalation=has_escalation,
                high_risk=high_risk,
                risk_level=prescription.risk_level,
            )

        return requires_approval

    def _resolve_event_type(self, diagnosis: Diagnosis) -> int:
        """Resolve the 3W event type from a diagnosis.

        Uses the recommended urgency and probable cause text to infer
        the most likely event type for action catalog lookup.

        Args:
            diagnosis: The diagnosis to resolve.

        Returns:
            Integer event type (1-8), or 0 for unknown.
        """
        # Try to extract event type from probable_cause text
        cause_lower = diagnosis.probable_cause.lower()

        # Keyword-based mapping to event types
        keyword_map: dict[str, int] = {
            "bsw": 1,
            "basic sediment": 1,
            "water cut": 1,
            "dhsv": 2,
            "safety valve": 2,
            "spurious closure": 2,
            "slugging": 3,
            "slug": 3,
            "flow instability": 4,
            "instability": 4,
            "oscillat": 4,
            "productivity loss": 5,
            "productivity decline": 5,
            "production loss": 5,
            "restriction": 6,
            "choke restriction": 6,
            "scaling": 7,
            "scale buildup": 7,
            "deposit": 7,
            "hydrate": 8,
            "blockage": 8,
            "ice": 8,
        }

        for keyword, event_type in keyword_map.items():
            if keyword in cause_lower:
                logger.debug(
                    "event_type_resolved_by_keyword",
                    keyword=keyword,
                    event_type=event_type,
                )
                return event_type

        # Fallback: use urgency mapping
        urgency = diagnosis.recommended_urgency.lower()
        urgency_events = URGENCY_EVENT_MAP.get(urgency, [])
        if urgency_events:
            # Return the first event type for this urgency
            logger.debug(
                "event_type_resolved_by_urgency",
                urgency=urgency,
                event_type=urgency_events[0],
            )
            return urgency_events[0]

        logger.warning(
            "event_type_unresolved",
            probable_cause=diagnosis.probable_cause,
            urgency=diagnosis.recommended_urgency,
        )
        return 0

    def _assess_overall_risk(self, action_templates: list[dict[str, Any]]) -> str:
        """Determine the overall risk level from action templates.

        The overall risk is the maximum risk level among all selected actions.

        Args:
            action_templates: Raw action template dictionaries.

        Returns:
            Risk level string: 'low', 'medium', 'high', or 'critical'.
        """
        if not action_templates:
            return "low"

        max_risk = max(
            action_templates,
            key=lambda t: RISK_LEVEL_ORDER.get(t.get("risk_level", "low"), 0),
        )
        return max_risk.get("risk_level", "low")
