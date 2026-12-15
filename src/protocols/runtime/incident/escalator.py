"""
Governance incident escalator — WQ-275.

Dispatches the required escalation action for a classified IncidentRecord.
The notifier is fully injected; no concrete notification mechanism is
hardcoded here.

Usage
-----
    from src.protocols.runtime.incident.escalator import IncidentEscalator, Notifier

    class MyNotifier:
        def send(self, incident: IncidentRecord) -> None:
            ...  # email, Slack, webhook, etc.

    escalator = IncidentEscalator(notifier=MyNotifier())
    escalator.escalate(incident)
"""

from __future__ import annotations

from typing import Protocol

from src.protocols.runtime.incident.schema import EscalationAction, IncidentRecord


# ---------------------------------------------------------------------------
# Notifier protocol — callers inject a concrete implementation
# ---------------------------------------------------------------------------


class Notifier(Protocol):
    """
    Delivery contract for incident notifications.

    Implementors must not raise on failure — they must handle errors internally
    so that escalation dispatch is never silently broken by a notifier error.
    """

    def send(self, incident: IncidentRecord) -> None:
        """Deliver a notification for the given incident."""
        ...


# ---------------------------------------------------------------------------
# Escalator
# ---------------------------------------------------------------------------


class IncidentEscalator:
    """
    Dispatches the escalation_action recorded on an IncidentRecord.

    Behaviour by action:
        notify           — calls notifier.send(incident); execution continues.
        block            — calls notifier.send(incident); raises IncidentBlockedError
                           so the calling layer can halt.
        require_approval — calls notifier.send(incident); raises IncidentApprovalRequiredError
                           so the calling layer can pause and wait for approval.

    Args:
        notifier: Injected Notifier implementation. Must satisfy the Notifier protocol.
    """

    def __init__(self, notifier: Notifier) -> None:
        self._notifier = notifier

    def escalate(self, incident: IncidentRecord) -> None:
        """
        Execute the escalation_action on the incident.

        Args:
            incident: A classified IncidentRecord (produced by IncidentClassifier).

        Raises:
            IncidentBlockedError: When escalation_action is EscalationAction.block.
            IncidentApprovalRequiredError: When escalation_action is EscalationAction.require_approval.
        """
        self._notifier.send(incident)

        if incident.escalation_action == EscalationAction.block:
            raise IncidentBlockedError(incident)

        if incident.escalation_action == EscalationAction.require_approval:
            raise IncidentApprovalRequiredError(incident)

        # EscalationAction.notify — notifier.send already called; no further action.


# ---------------------------------------------------------------------------
# Escalation exceptions — callers catch these to enforce halt / pause logic
# ---------------------------------------------------------------------------


class IncidentBlockedError(Exception):
    """
    Raised when an incident with escalation_action=block is escalated.

    The attached incident record is available as .incident.
    """

    def __init__(self, incident: IncidentRecord) -> None:
        self.incident = incident
        super().__init__(
            f"Execution blocked by governance incident {incident.incident_id} "
            f"(rule={incident.rule_id}, severity={incident.severity.value})"
        )


class IncidentApprovalRequiredError(Exception):
    """
    Raised when an incident with escalation_action=require_approval is escalated.

    The attached incident record is available as .incident.
    Execution must not resume until explicit approval is recorded.
    """

    def __init__(self, incident: IncidentRecord) -> None:
        self.incident = incident
        super().__init__(
            f"Approval required for governance incident {incident.incident_id} "
            f"(rule={incident.rule_id}, severity={incident.severity.value})"
        )
