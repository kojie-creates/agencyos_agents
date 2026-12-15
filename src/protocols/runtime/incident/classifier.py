"""
Governance incident classifier — WQ-275.

Classifies a rule violation into an IncidentRecord by consulting an injected
mapping. No classification rules are hardcoded here; callers own the mapping.

Usage
-----
    from src.protocols.runtime.incident.classifier import IncidentClassifier, ClassificationRule
    from src.protocols.runtime.incident.schema import IncidentSeverity, EscalationAction

    rules = {
        "rule:consent-required": ClassificationRule(
            severity=IncidentSeverity.critical,
            escalation_action=EscalationAction.require_approval,
        ),
    }
    classifier = IncidentClassifier(rules=rules)
    record = classifier.classify(
        rule_id="rule:consent-required",
        violation_context={"decision_id": "dec-001", "detail": "..."},
    )
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

from src.protocols.runtime.incident.schema import (
    EscalationAction,
    IncidentRecord,
    IncidentSeverity,
)


# ---------------------------------------------------------------------------
# Injection contract
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ClassificationRule:
    """
    A single entry in the injected classification mapping.

    severity         : Severity to assign when the given rule is violated.
    escalation_action: Escalation action to enforce for this severity/rule pair.
    """

    severity: IncidentSeverity
    escalation_action: EscalationAction


# ---------------------------------------------------------------------------
# Classifier
# ---------------------------------------------------------------------------


class IncidentClassifier:
    """
    Classifies a rule violation into a new IncidentRecord.

    The classification mapping (`rules`) is fully injected at construction time.
    Unknown rule_ids are classified as high severity / require_approval by default
    so that unrecognised violations are never silently downgraded.

    Args:
        rules: Mapping of rule_id → ClassificationRule. Must not be modified
               after construction; treat as read-only.
        fallback_severity: Severity to apply when rule_id is not in `rules`.
        fallback_action: Escalation action to apply for unknown rule_ids.
    """

    _DEFAULT_FALLBACK_SEVERITY = IncidentSeverity.high
    _DEFAULT_FALLBACK_ACTION = EscalationAction.require_approval

    def __init__(
        self,
        rules: dict[str, ClassificationRule],
        fallback_severity: IncidentSeverity = _DEFAULT_FALLBACK_SEVERITY,
        fallback_action: EscalationAction = _DEFAULT_FALLBACK_ACTION,
    ) -> None:
        self._rules = dict(rules)
        self._fallback_severity = fallback_severity
        self._fallback_action = fallback_action

    def classify(
        self,
        rule_id: str,
        violation_context: dict,
    ) -> IncidentRecord:
        """
        Produce an IncidentRecord for a rule violation.

        Args:
            rule_id:           The identifier of the rule that was violated.
            violation_context: Dict that must include:
                                 - "decision_id" (str): identifier of the triggering decision.
                                 - "detail" (str): human-readable violation description.
                               Additional keys are accepted and ignored.

        Returns:
            A frozen IncidentRecord with resolved_at=None and resolution_note=None
            (incident is open at classification time).
        """
        rule = self._rules.get(rule_id)
        severity = rule.severity if rule else self._fallback_severity
        action = rule.escalation_action if rule else self._fallback_action

        return IncidentRecord(
            incident_id=str(uuid.uuid4()),
            rule_id=rule_id,
            decision_id=str(violation_context.get("decision_id", "")),
            severity=severity,
            escalation_action=action,
            detail=str(violation_context.get("detail", "")),
            created_at=datetime.now(timezone.utc),
            resolved_at=None,
            resolution_note=None,
        )
