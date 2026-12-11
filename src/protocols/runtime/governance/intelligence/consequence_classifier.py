"""WQ-UNI-3287 - Consequence Classifier.

See team/handoffs/cluster_5a_governance_intelligence_unified_architect_design.md section 3.2.

Pure function over (action, situation) -> ConsequenceClassification.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from functools import total_ordering
from typing import Any, Mapping

from src.protocols.runtime.governance.data_classification import DataClassification
from .envelope import GovernedAction, SEVERITY_ORDER, max_severity
from .situation_awareness import (
    SituationClassification,
    Intent,
    ActionType,
    RegulatoryDomain,
)


@total_ordering
class Severity(str, Enum):
    NONE = "none"
    LOW = "low"
    MODERATE = "moderate"
    ELEVATED = "elevated"
    SEVERE = "severe"

    @property
    def ordinal(self) -> int:
        return SEVERITY_ORDER[self.value]

    def __lt__(self, other: "Severity") -> bool:
        if not isinstance(other, Severity):
            return NotImplemented
        return self.ordinal < other.ordinal


class Reversibility(str, Enum):
    AUTOMATIC = "automatic"
    MANUAL_EASY = "manual_easy"
    MANUAL_HARD = "manual_hard"
    IRREVERSIBLE = "irreversible"


@dataclass(frozen=True)
class ConsequenceClassification:
    reversibility: Reversibility
    financial: Severity
    care_safety: Severity
    rights_access: Severity
    security: Severity
    summary: Severity
    reasons: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "reversibility": self.reversibility.value,
            "financial": self.financial.value,
            "care_safety": self.care_safety.value,
            "rights_access": self.rights_access.value,
            "security": self.security.value,
            "summary": self.summary.value,
            "reasons": list(self.reasons),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ConsequenceClassification":
        return cls(
            reversibility=Reversibility(data["reversibility"]),
            financial=Severity(data["financial"]),
            care_safety=Severity(data["care_safety"]),
            rights_access=Severity(data["rights_access"]),
            security=Severity(data["security"]),
            summary=Severity(data["summary"]),
            reasons=tuple(data["reasons"]),
        )


# ---------------------------------------------------------------------------
# Per-axis rules
# ---------------------------------------------------------------------------

def _financial(situation: SituationClassification) -> tuple[Severity, str | None]:
    if situation.intent in (Intent.EXPORT, Intent.DELETE):
        return Severity.ELEVATED, "fin:export_or_delete"
    if situation.intent == Intent.WRITE and situation.data_class in (
        DataClassification.SENSITIVE, DataClassification.REGULATED
    ):
        return Severity.MODERATE, "fin:write_sensitive"
    if RegulatoryDomain.FCA_PRA in situation.regulatory_domains:
        return Severity.MODERATE, "fin:fca_pra_domain"
    return Severity.LOW, None


def _care_safety(situation: SituationClassification) -> tuple[Severity, str | None]:
    if RegulatoryDomain.HIPAA in situation.regulatory_domains:
        return Severity.ELEVATED, "care:hipaa_domain"
    if situation.intent in (Intent.DECIDE, Intent.ESCALATE) and \
       RegulatoryDomain.EU_AI_ACT in situation.regulatory_domains:
        return Severity.MODERATE, "care:eu_ai_act_decision"
    return Severity.LOW, None


def _rights_access(situation: SituationClassification) -> tuple[Severity, str | None]:
    if RegulatoryDomain.GDPR in situation.regulatory_domains or \
       RegulatoryDomain.UK_GDPR in situation.regulatory_domains:
        if situation.intent in (Intent.EXPORT, Intent.DELETE):
            return Severity.SEVERE, "rights:gdpr_export_or_delete"
        if situation.intent in (Intent.READ, Intent.WRITE, Intent.DECIDE):
            return Severity.ELEVATED, "rights:gdpr_read_write_decide"
        return Severity.MODERATE, "rights:gdpr_domain"
    if situation.intent == Intent.CONFIGURE:
        return Severity.MODERATE, "rights:configure"
    return Severity.LOW, None


def _security(situation: SituationClassification) -> tuple[Severity, str | None]:
    if situation.intent == Intent.CONFIGURE:
        return Severity.ELEVATED, "sec:configure"
    if situation.action_type == ActionType.SIDE_EFFECT_EXTERNAL:
        return Severity.MODERATE, "sec:external_side_effect"
    if RegulatoryDomain.SOC2 in situation.regulatory_domains:
        return Severity.MODERATE, "sec:soc2_domain"
    return Severity.LOW, None


# ---------------------------------------------------------------------------
# Reversibility derivation
# ---------------------------------------------------------------------------

def _reversibility(situation: SituationClassification) -> Reversibility:
    if situation.intent in (Intent.DELETE, Intent.EXPORT):
        return Reversibility.IRREVERSIBLE
    if situation.intent in (Intent.WRITE, Intent.DECIDE, Intent.CONFIGURE):
        return Reversibility.MANUAL_HARD
    if situation.intent in (Intent.NOTIFY, Intent.ESCALATE):
        return Reversibility.MANUAL_EASY
    return Reversibility.AUTOMATIC


def _bump(sev: Severity) -> Severity:
    """Upgrade severity one level, capped at SEVERE."""
    return Severity.SEVERE if sev is Severity.SEVERE else Severity(
        list(Severity)[sev.ordinal + 1].value
    )


def classify_consequence(
    action: GovernedAction,
    situation: SituationClassification,
) -> ConsequenceClassification:
    fin, fin_reason = _financial(situation)
    care, care_reason = _care_safety(situation)
    rights, rights_reason = _rights_access(situation)
    sec, sec_reason = _security(situation)

    reasons: list[str] = []
    for axis, val, why in (
        ("financial", fin, fin_reason),
        ("care_safety", care, care_reason),
        ("rights_access", rights, rights_reason),
        ("security", sec, sec_reason),
    ):
        if why is not None:
            reasons.append(f"{axis}:{why}:{val.value}")
        else:
            reasons.append(f"{axis}:default:{val.value}")

    rev = _reversibility(situation)
    summary_val = max_severity(fin.value, care.value, rights.value, sec.value)
    summary = Severity(summary_val)

    if rev is Reversibility.IRREVERSIBLE:
        summary = _bump(summary)
        reasons.append(f"summary:irreversible_bump:{summary.value}")

    return ConsequenceClassification(
        reversibility=rev,
        financial=fin,
        care_safety=care,
        rights_access=rights,
        security=sec,
        summary=summary,
        reasons=tuple(reasons),
    )
