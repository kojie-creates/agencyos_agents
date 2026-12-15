"""WQ-UNI-075 — Data Lineage & Sovereignty Engine: Cross-Border Rules.

Defines the rule set for cross-border data transfer validation.
Implements GDPR Chapter V adequacy decisions, SCCs, and EU Data Act constraints.

Rule evaluation is deterministic: same inputs → same output.
Rules are applied in priority order; first matching rule wins.

No implicit allowance: if no rule matches, the transfer is BLOCKED.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, FrozenSet, List, Optional, Tuple

from .schema import TransferValidationStatus


# ---------------------------------------------------------------------------
# Rule types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CrossBorderRule:
    """A single cross-border transfer rule.

    Fields:
        rule_id:                    Unique rule identifier.
        origin_jurisdictions:       Set of permitted origin jurisdictions.
                                    Use {"*"} to match any origin.
        destination_jurisdictions:  Set of permitted destination jurisdictions.
                                    Use {"*"} to match any destination.
        allowed_classifications:    Data classification levels this rule covers.
                                    Use {"*"} to cover all.
        status:                     The validation outcome if this rule matches.
        regulatory_basis:           Legal basis (e.g. "adequacy_decision", "SCCs").
        requires_consent:           True if explicit data-subject consent is required.
        priority:                   Lower number = higher priority. Evaluated in ascending order.
        description:                Human-readable rule summary.
        blocking_reason:            Populated for BLOCKED/PROHIBITED rules.
    """
    rule_id: str
    origin_jurisdictions: FrozenSet[str]
    destination_jurisdictions: FrozenSet[str]
    allowed_classifications: FrozenSet[str]
    status: TransferValidationStatus
    regulatory_basis: Optional[str]
    priority: int
    description: str
    requires_consent: bool = False
    blocking_reason: Optional[str] = None

    def matches(
        self,
        origin: str,
        destination: str,
        data_classification: str,
    ) -> bool:
        """Return True if this rule applies to the given transfer parameters."""
        origin_match = "*" in self.origin_jurisdictions or origin in self.origin_jurisdictions
        dest_match = "*" in self.destination_jurisdictions or destination in self.destination_jurisdictions
        class_match = "*" in self.allowed_classifications or data_classification in self.allowed_classifications
        return origin_match and dest_match and class_match


# ---------------------------------------------------------------------------
# Built-in rule definitions (GDPR Chapter V + EU Data Act baseline)
# ---------------------------------------------------------------------------

# GDPR adequacy decisions as of 2026: EU ↔ these jurisdictions are adequate
_EU_ADEQUATE_JURISDICTIONS: FrozenSet[str] = frozenset({
    "EU", "EEA",
    "UK",           # UK adequacy decision
    "CH",           # Switzerland
    "IL",           # Israel
    "NZ",           # New Zealand
    "CA",           # Canada (PIPEDA)
    "JP",           # Japan
    "KR",           # South Korea
    "UY",           # Uruguay
    "AR",           # Argentina
})

# EU-origin regulated/sensitive data to non-adequate countries: requires SCCs or PROHIBITED
_NON_ADEQUATE_JURISDICTIONS: FrozenSet[str] = frozenset({
    "US", "CN", "IN", "RU", "BR", "SG", "AU", "MX",
})


def _build_default_rules() -> List[CrossBorderRule]:
    """Build the baseline cross-border rule set.

    Rules are evaluated in ascending priority order.
    First matching rule determines the outcome.
    """
    return [
        # --- Priority 10: Intra-EU/EEA transfers always allowed ---
        CrossBorderRule(
            rule_id="CBR-001",
            origin_jurisdictions=frozenset({"EU", "EEA"}),
            destination_jurisdictions=frozenset({"EU", "EEA"}),
            allowed_classifications=frozenset({"*"}),
            status=TransferValidationStatus.ALLOWED,
            regulatory_basis="intra_eu",
            priority=10,
            description="Intra-EU/EEA transfers are fully permitted under GDPR.",
        ),

        # --- Priority 20: EU → Adequate country (non-regulated data) ---
        CrossBorderRule(
            rule_id="CBR-002",
            origin_jurisdictions=frozenset({"EU", "EEA"}),
            destination_jurisdictions=_EU_ADEQUATE_JURISDICTIONS - {"EU", "EEA"},
            allowed_classifications=frozenset({"public", "internal"}),
            status=TransferValidationStatus.ALLOWED,
            regulatory_basis="adequacy_decision",
            priority=20,
            description="EU → adequate country transfers allowed for public/internal data.",
        ),

        # --- Priority 25: EU → Adequate country (regulated/sensitive data) ---
        CrossBorderRule(
            rule_id="CBR-003",
            origin_jurisdictions=frozenset({"EU", "EEA"}),
            destination_jurisdictions=_EU_ADEQUATE_JURISDICTIONS - {"EU", "EEA"},
            allowed_classifications=frozenset({"sensitive", "regulated"}),
            status=TransferValidationStatus.REQUIRES_CONSENT,
            regulatory_basis="adequacy_decision_with_safeguards",
            requires_consent=True,
            priority=25,
            description=(
                "EU → adequate country for sensitive/regulated data requires "
                "documented transfer impact assessment and consent."
            ),
        ),

        # --- Priority 30: EU → Non-adequate country (public data via SCCs) ---
        CrossBorderRule(
            rule_id="CBR-004",
            origin_jurisdictions=frozenset({"EU", "EEA"}),
            destination_jurisdictions=_NON_ADEQUATE_JURISDICTIONS,
            allowed_classifications=frozenset({"public"}),
            status=TransferValidationStatus.ALLOWED,
            regulatory_basis="SCCs",
            priority=30,
            description="EU → non-adequate country for public data allowed under SCCs.",
        ),

        # --- Priority 35: EU → Non-adequate country (internal data via SCCs) ---
        CrossBorderRule(
            rule_id="CBR-005",
            origin_jurisdictions=frozenset({"EU", "EEA"}),
            destination_jurisdictions=_NON_ADEQUATE_JURISDICTIONS,
            allowed_classifications=frozenset({"internal"}),
            status=TransferValidationStatus.REQUIRES_CONSENT,
            regulatory_basis="SCCs",
            requires_consent=True,
            priority=35,
            description="EU → non-adequate country for internal data requires SCCs + DPA.",
        ),

        # --- Priority 40: EU → Non-adequate country (regulated/sensitive) PROHIBITED ---
        CrossBorderRule(
            rule_id="CBR-006",
            origin_jurisdictions=frozenset({"EU", "EEA"}),
            destination_jurisdictions=_NON_ADEQUATE_JURISDICTIONS,
            allowed_classifications=frozenset({"sensitive", "regulated"}),
            status=TransferValidationStatus.PROHIBITED,
            regulatory_basis=None,
            priority=40,
            description=(
                "EU → non-adequate country for sensitive/regulated data is PROHIBITED "
                "without explicit derogation under GDPR Art. 49."
            ),
            blocking_reason=(
                "Transfer of sensitive/regulated data from EU to non-adequate jurisdiction "
                "prohibited under GDPR Chapter V. Derogation required (Art. 49)."
            ),
        ),

    ]


# ---------------------------------------------------------------------------
# Rule registry
# ---------------------------------------------------------------------------


class CrossBorderRuleRegistry:
    """Registry of cross-border transfer rules.

    Rules are evaluated in ascending priority order.
    First matching rule wins. If no rule matches, transfer is BLOCKED.

    Usage:
        registry = CrossBorderRuleRegistry()  # loads built-in rules
        status, rule = registry.evaluate("EU", "US", "regulated")
    """

    def __init__(self, rules: Optional[List[CrossBorderRule]] = None) -> None:
        self._rules: List[CrossBorderRule] = sorted(
            rules if rules is not None else _build_default_rules(),
            key=lambda r: r.priority,
        )

    def register(self, rule: CrossBorderRule) -> None:
        """Add a rule and re-sort by priority."""
        self._rules.append(rule)
        self._rules.sort(key=lambda r: r.priority)

    def evaluate(
        self,
        origin: str,
        destination: str,
        data_classification: str,
    ) -> Tuple[TransferValidationStatus, Optional[CrossBorderRule]]:
        """Evaluate a transfer against all registered rules.

        Returns (status, matching_rule). If no rule matches, returns
        (BLOCKED, None) — implicit transfers are never allowed.
        """
        # Same-jurisdiction short-circuit (not cross-border)
        if origin == destination:
            return TransferValidationStatus.ALLOWED, None

        for rule in self._rules:
            if rule.matches(origin, destination, data_classification):
                return rule.status, rule

        # No rule matched — block by default
        return TransferValidationStatus.BLOCKED, None

    def list_rules(self) -> List[CrossBorderRule]:
        """Return all rules in priority order."""
        return list(self._rules)
