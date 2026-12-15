"""Tests for WQ-UNI-3287 consequence classifier."""
from __future__ import annotations

import pytest

from src.protocols.runtime.governance.data_classification import DataClassification
from src.protocols.runtime.governance.intelligence.envelope import GovernedAction
from src.protocols.runtime.governance.intelligence.situation_awareness import (
    Intent, ActionType, RegulatoryDomain, SituationClassification, AISystem,
    classify_situation,
)
from src.protocols.runtime.governance.intelligence.consequence_classifier import (
    Severity, Reversibility, ConsequenceClassification, classify_consequence,
)


def _act(**over) -> GovernedAction:
    base = dict(
        action_id="a1", actor_id="u", request_ref="r",
        submitted_at="2026-05-17T12:00:00Z", layer="Local",
    )
    base.update(over)
    return GovernedAction(**base)


def _sit(
    intent: Intent = Intent.READ,
    action_type: ActionType | None = None,
    data_class: DataClassification = DataClassification.PUBLIC,
    domains: frozenset[RegulatoryDomain] = frozenset({RegulatoryDomain.NONE}),
    target_class: str = "unknown",
) -> SituationClassification:
    from src.protocols.runtime.governance.intelligence.situation_awareness import _INTENT_TO_ACTION_TYPE
    return SituationClassification(
        intent=intent,
        target_system_id=None,
        target_system_class=target_class,
        data_class=data_class,
        action_type=action_type or _INTENT_TO_ACTION_TYPE[intent],
        regulatory_domains=domains,
        classification_reason="test",
    )


# --- Severity ordering ---
def test_severity_ordering():
    assert Severity.NONE < Severity.LOW < Severity.MODERATE < Severity.ELEVATED < Severity.SEVERE


def test_severity_ordering_not_implemented_for_non_severity():
    assert Severity.LOW.__lt__("low") is NotImplemented


# --- Financial axis ---
def test_financial_export_elevated():
    c = classify_consequence(_act(), _sit(intent=Intent.EXPORT))
    assert c.financial is Severity.ELEVATED


def test_financial_delete_elevated():
    c = classify_consequence(_act(), _sit(intent=Intent.DELETE))
    assert c.financial is Severity.ELEVATED


def test_financial_write_sensitive_moderate():
    c = classify_consequence(_act(), _sit(intent=Intent.WRITE, data_class=DataClassification.SENSITIVE))
    assert c.financial is Severity.MODERATE


def test_financial_fca_domain_moderate():
    c = classify_consequence(_act(), _sit(intent=Intent.READ, domains=frozenset({RegulatoryDomain.FCA_PRA})))
    assert c.financial is Severity.MODERATE


def test_financial_default_low():
    c = classify_consequence(_act(), _sit(intent=Intent.READ))
    assert c.financial is Severity.LOW


# --- Care/safety axis ---
def test_care_hipaa_elevated():
    c = classify_consequence(_act(), _sit(intent=Intent.READ, domains=frozenset({RegulatoryDomain.HIPAA})))
    assert c.care_safety is Severity.ELEVATED


def test_care_eu_decide_moderate():
    c = classify_consequence(_act(), _sit(intent=Intent.DECIDE, domains=frozenset({RegulatoryDomain.EU_AI_ACT})))
    assert c.care_safety is Severity.MODERATE


def test_care_eu_escalate_moderate():
    c = classify_consequence(_act(), _sit(intent=Intent.ESCALATE, domains=frozenset({RegulatoryDomain.EU_AI_ACT})))
    assert c.care_safety is Severity.MODERATE


def test_care_default_low():
    c = classify_consequence(_act(), _sit(intent=Intent.READ))
    assert c.care_safety is Severity.LOW


# --- Rights/access axis ---
def test_rights_gdpr_export_severe():
    c = classify_consequence(_act(), _sit(intent=Intent.EXPORT, domains=frozenset({RegulatoryDomain.GDPR})))
    assert c.rights_access is Severity.SEVERE


def test_rights_gdpr_delete_severe():
    c = classify_consequence(_act(), _sit(intent=Intent.DELETE, domains=frozenset({RegulatoryDomain.GDPR})))
    assert c.rights_access is Severity.SEVERE


def test_rights_gdpr_read_elevated():
    c = classify_consequence(_act(), _sit(intent=Intent.READ, domains=frozenset({RegulatoryDomain.GDPR})))
    assert c.rights_access is Severity.ELEVATED


def test_rights_uk_gdpr_write_elevated():
    c = classify_consequence(_act(), _sit(intent=Intent.WRITE, domains=frozenset({RegulatoryDomain.UK_GDPR})))
    assert c.rights_access is Severity.ELEVATED


def test_rights_gdpr_notify_moderate():
    c = classify_consequence(_act(), _sit(intent=Intent.NOTIFY, domains=frozenset({RegulatoryDomain.GDPR})))
    assert c.rights_access is Severity.MODERATE


def test_rights_configure_moderate():
    c = classify_consequence(_act(), _sit(intent=Intent.CONFIGURE))
    assert c.rights_access is Severity.MODERATE


def test_rights_default_low():
    c = classify_consequence(_act(), _sit(intent=Intent.READ))
    assert c.rights_access is Severity.LOW


# --- Security axis ---
def test_security_configure_elevated():
    c = classify_consequence(_act(), _sit(intent=Intent.CONFIGURE))
    assert c.security is Severity.ELEVATED


def test_security_external_side_effect_moderate():
    c = classify_consequence(_act(), _sit(intent=Intent.NOTIFY))
    assert c.security is Severity.MODERATE


def test_security_soc2_moderate():
    c = classify_consequence(_act(), _sit(intent=Intent.READ, domains=frozenset({RegulatoryDomain.SOC2})))
    assert c.security is Severity.MODERATE


def test_security_default_low():
    c = classify_consequence(_act(), _sit(intent=Intent.READ))
    assert c.security is Severity.LOW


# --- Reversibility derivation ---
@pytest.mark.parametrize("intent,expected", [
    (Intent.DELETE, Reversibility.IRREVERSIBLE),
    (Intent.EXPORT, Reversibility.IRREVERSIBLE),
    (Intent.WRITE, Reversibility.MANUAL_HARD),
    (Intent.DECIDE, Reversibility.MANUAL_HARD),
    (Intent.CONFIGURE, Reversibility.MANUAL_HARD),
    (Intent.NOTIFY, Reversibility.MANUAL_EASY),
    (Intent.ESCALATE, Reversibility.MANUAL_EASY),
    (Intent.READ, Reversibility.AUTOMATIC),
    (Intent.SIMULATE, Reversibility.AUTOMATIC),
])
def test_reversibility(intent, expected):
    c = classify_consequence(_act(), _sit(intent=intent))
    assert c.reversibility is expected


# --- Summary aggregation + irreversibility bump + severe cap ---
def test_summary_is_max_axis():
    c = classify_consequence(_act(), _sit(intent=Intent.READ, domains=frozenset({RegulatoryDomain.GDPR})))
    assert c.summary is Severity.ELEVATED  # rights=elevated


def test_summary_irreversible_bump():
    # DELETE -> financial=elevated, rights=N/A, reversibility=IRREVERSIBLE -> bump elevated -> severe
    c = classify_consequence(_act(), _sit(intent=Intent.DELETE))
    assert c.reversibility is Reversibility.IRREVERSIBLE
    assert c.summary is Severity.SEVERE


def test_summary_irreversible_bump_caps_at_severe():
    # GDPR + DELETE => rights=SEVERE; reversibility=IRREVERSIBLE bump capped
    c = classify_consequence(_act(), _sit(intent=Intent.DELETE, domains=frozenset({RegulatoryDomain.GDPR})))
    assert c.summary is Severity.SEVERE


def test_summary_irreversible_bump_from_low():
    # SIMULATE keeps automatic so no bump; need an export with no domain -> rev=IRREVERSIBLE
    c = classify_consequence(_act(), _sit(intent=Intent.EXPORT))
    assert c.reversibility is Reversibility.IRREVERSIBLE
    # financial=elevated -> bump to severe
    assert c.summary is Severity.SEVERE


# --- Reasons contract ---
def test_reasons_lists_all_axes():
    c = classify_consequence(_act(), _sit(intent=Intent.READ))
    axes = {r.split(":")[0] for r in c.reasons}
    assert {"financial", "care_safety", "rights_access", "security"}.issubset(axes)


def test_reasons_includes_irreversible_bump_marker():
    c = classify_consequence(_act(), _sit(intent=Intent.DELETE))
    assert any(r.startswith("summary:irreversible_bump") for r in c.reasons)


def test_consequence_roundtrip():
    c = classify_consequence(_act(), _sit(intent=Intent.WRITE, data_class=DataClassification.SENSITIVE))
    c2 = ConsequenceClassification.from_dict(c.to_dict())
    assert c == c2


def test_deterministic_same_input_same_output():
    s = _sit(intent=Intent.WRITE, data_class=DataClassification.REGULATED,
             domains=frozenset({RegulatoryDomain.GDPR, RegulatoryDomain.HIPAA}))
    c1 = classify_consequence(_act(), s)
    c2 = classify_consequence(_act(), s)
    assert c1.to_dict() == c2.to_dict()


def test_real_situation_pipeline_smoke():
    # Wire via classify_situation to ensure compatibility
    sit = classify_situation(_act(raw_intent_hint="export records", target_hint="sys1"),
        ai_systems=[AISystem(system_id="sys1", system_class="llm", regulatory_domains=("gdpr",))])
    c = classify_consequence(_act(raw_intent_hint="export records", target_hint="sys1"), sit)
    assert c.reversibility is Reversibility.IRREVERSIBLE
    assert c.summary is Severity.SEVERE
