"""
WQ-UNI-138 — Human Escalation Trigger Engine.

Implements a human escalation trigger system for detecting conditions that
require human intervention. Provides rule registration, context evaluation,
and escalation trigger generation with severity classification.

Admissibility rules enforced:
  1. All dataclasses frozen — immutability guarantees determinism.
  2. Deterministic evaluation — same context produces same result.
  3. triggered_at is ISO8601 UTC timestamp.
  4. condition_fn must be pure (no side effects) — caller responsibility.
  5. Severity ordering: low < medium < high < critical.
"""

from __future__ import annotations

import enum
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Escalation Severity
# ---------------------------------------------------------------------------

class EscalationSeverity(str, enum.Enum):
    """
    Severity levels for human escalation triggers.

    Ordering (lowest to highest):
        low       — Minor issue, human review recommended at convenience.
        medium    — Notable issue, human review within standard SLA.
        high      — Significant issue, human review required urgently.
        critical  — Severe issue, immediate human intervention required.
    """
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

    def __lt__(self, other: "EscalationSeverity") -> bool:
        """Compare severity levels for ordering."""
        _order = {
            EscalationSeverity.LOW: 0,
            EscalationSeverity.MEDIUM: 1,
            EscalationSeverity.HIGH: 2,
            EscalationSeverity.CRITICAL: 3,
        }
        return _order[self] < _order.get(other, -1)

    def __le__(self, other: "EscalationSeverity") -> bool:
        """Compare severity levels for ordering (inclusive)."""
        return self == other or self < other

    def __gt__(self, other: "EscalationSeverity") -> bool:
        """Compare severity levels for ordering (greater than)."""
        return other < self

    def __ge__(self, other: "EscalationSeverity") -> bool:
        """Compare severity levels for ordering (greater than or equal)."""
        return self == other or self > other


# ---------------------------------------------------------------------------
# Escalation Trigger
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class EscalationTrigger:
    """
    Immutable record of an escalation trigger event.

    Generated when a registered rule's condition function evaluates to True
    against a given context. Contains all information needed for human
    review and response.

    Fields:
        trigger_id:         Unique identifier for this trigger (uuid4).
        reason:             Human-readable reason for escalation.
        threshold_breached: Identifier of the threshold/rule that was breached.
        severity:           EscalationSeverity level for this trigger.
        triggered_at:       ISO8601 UTC timestamp of trigger generation.
        assigned_to:        Optional user/team ID assigned to handle escalation.
    """
    trigger_id: str
    reason: str
    threshold_breached: str
    severity: EscalationSeverity
    triggered_at: str
    assigned_to: Optional[str]

    def to_dict(self) -> Dict:
        """Convert to dictionary representation."""
        return {
            "trigger_id": self.trigger_id,
            "reason": self.reason,
            "threshold_breached": self.threshold_breached,
            "severity": self.severity.value,
            "triggered_at": self.triggered_at,
            "assigned_to": self.assigned_to,
        }


# ---------------------------------------------------------------------------
# Rule Registry Entry
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RuleEntry:
    """
    Internal registry entry for a registered escalation rule.

    Fields:
        rule_id:        Unique identifier for this rule.
        condition_fn:   Pure function that evaluates context, returns bool.
        reason:         Human-readable reason for escalation.
        severity:       EscalationSeverity level for this rule.
    """
    rule_id: str
    condition_fn: Callable[[Dict], bool]
    reason: str
    severity: EscalationSeverity


# ---------------------------------------------------------------------------
# Human Escalation Engine
# ---------------------------------------------------------------------------

class HumanEscalationEngine:
    """
    Engine for evaluating context against registered escalation rules.

    Responsibilities:
      - register_rule(): Register escalation rules with condition functions.
      - evaluate(): Evaluate context against all registered rules.
      - get_registered_rules(): Return list of registered rule metadata.

    All operations are deterministic — same context produces same result.
    The engine does not execute side effects; condition functions must be pure.

    Thread safety:
      - Rule registration and evaluation are not thread-safe by default.
      - Callers must provide external synchronization for concurrent access.
    """

    def __init__(self) -> None:
        self._rules: Dict[str, RuleEntry] = {}

    def register_rule(
        self,
        condition_fn: Callable[[Dict], bool],
        reason: str,
        severity: EscalationSeverity,
        rule_id: Optional[str] = None,
    ) -> str:
        """
        Register an escalation rule.

        Args:
            condition_fn:   Pure function that takes context dict and returns
                            True if escalation should be triggered.
            reason:         Human-readable reason for escalation when this
                            rule fires.
            severity:       EscalationSeverity level for this rule.
            rule_id:        Optional unique identifier for this rule. If not
                            provided, a uuid4 is generated.

        Returns:
            The rule_id for this registered rule.

        Raises:
            ValueError: If a rule with the same rule_id is already registered.
        """
        if rule_id is None:
            rule_id = str(uuid.uuid4())

        if rule_id in self._rules:
            raise ValueError(f"Rule with id '{rule_id}' is already registered")

        self._rules[rule_id] = RuleEntry(
            rule_id=rule_id,
            condition_fn=condition_fn,
            reason=reason,
            severity=severity,
        )
        return rule_id

    def evaluate(
        self,
        context: Dict,
        assigned_to: Optional[str] = None,
    ) -> Optional[EscalationTrigger]:
        """
        Evaluate context against all registered rules.

        Rules are evaluated in registration order. The first rule whose
        condition function returns True triggers an escalation.

        Args:
            context:      Dictionary of context data to evaluate. Passed to
                          each condition_fn for evaluation.
            assigned_to:  Optional user/team ID to assign to any triggered
                          escalation.

        Returns:
            EscalationTrigger if a rule fired, None otherwise.

        Note:
            If multiple rules could fire, only the first matching rule
            (in registration order) triggers. This ensures deterministic
            behavior when rules overlap.
        """
        for rule_id, rule in self._rules.items():
            try:
                if rule.condition_fn(context):
                    return EscalationTrigger(
                        trigger_id=str(uuid.uuid4()),
                        reason=rule.reason,
                        threshold_breached=rule_id,
                        severity=rule.severity,
                        triggered_at=datetime.now(timezone.utc).isoformat(),
                        assigned_to=assigned_to,
                    )
            except Exception:
                # Skip rules that raise on evaluation — continue to next rule.
                # This prevents a single faulty rule from blocking all others.
                continue

        return None

    def evaluate_all(
        self,
        context: Dict,
        assigned_to: Optional[str] = None,
    ) -> List[EscalationTrigger]:
        """
        Evaluate context against all registered rules, returning all triggers.

        Unlike evaluate(), which returns the first matching trigger, this
        method returns all triggers that fire for the given context.

        Args:
            context:      Dictionary of context data to evaluate.
            assigned_to:  Optional user/team ID to assign to triggered escalations.

        Returns:
            List of EscalationTrigger for all rules that fired. May be empty.
        """
        triggers: List[EscalationTrigger] = []

        for rule_id, rule in self._rules.items():
            try:
                if rule.condition_fn(context):
                    triggers.append(EscalationTrigger(
                        trigger_id=str(uuid.uuid4()),
                        reason=rule.reason,
                        threshold_breached=rule_id,
                        severity=rule.severity,
                        triggered_at=datetime.now(timezone.utc).isoformat(),
                        assigned_to=assigned_to,
                    ))
            except Exception:
                # Skip rules that raise on evaluation.
                continue

        return triggers

    def get_registered_rules(self) -> Dict[str, Dict]:
        """
        Return metadata for all registered rules.

        Returns:
            Dictionary mapping rule_id to rule metadata (reason, severity).
            Does not include the condition_fn (implementation detail).
        """
        return {
            rule_id: {
                "reason": rule.reason,
                "severity": rule.severity.value,
            }
            for rule_id, rule in self._rules.items()
        }

    def unregister_rule(self, rule_id: str) -> bool:
        """
        Remove a registered rule.

        Args:
            rule_id: The rule identifier to remove.

        Returns:
            True if the rule was removed, False if rule_id was not found.
        """
        if rule_id in self._rules:
            del self._rules[rule_id]
            return True
        return False

    def clear_rules(self) -> None:
        """Remove all registered rules."""
        self._rules.clear()
