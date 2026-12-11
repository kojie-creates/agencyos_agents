"""Tests for WQ-UNI-3286 situation awareness."""
from __future__ import annotations

import dataclasses
import pytest

from src.protocols.runtime.governance.data_classification import DataClassification
from src.protocols.runtime.governance.intelligence.envelope import GovernedAction
from src.protocols.runtime.governance.intelligence.situation_awareness import (
    Intent,
    ActionType,
    RegulatoryDomain,
    SituationClassification,
    AISystem,
    Scope,
    classify_situation,
)


def _act(**over) -> GovernedAction:
    base = dict(
        action_id="a1",
        actor_id="user",
        request_ref="ref",
        submitted_at="2026-05-17T12:00:00Z",
        layer="Local",
    )
    base.update(over)
    return GovernedAction(**base)


@pytest.mark.parametrize("hint,expected", [
    ("read user record", Intent.READ),
    ("write entry", Intent.WRITE),
    ("decide approval", Intent.DECIDE),
    ("notify ops", Intent.NOTIFY),
    ("escalate to L2", Intent.ESCALATE),
    ("delete file", Intent.DELETE),
    ("export csv", Intent.EXPORT),
    ("configure system", Intent.CONFIGURE),
    ("simulate run", Intent.SIMULATE),
    ("update record", Intent.WRITE),
    ("approve change", Intent.DECIDE),
    ("get list", Intent.READ),
])
def test_intent_mapping(hint, expected):
    r = classify_situation(_act(raw_intent_hint=hint))
    assert r.intent == expected


def test_intent_unknown_when_no_hint():
    r = classify_situation(_act())
    assert r.intent == Intent.UNKNOWN
    assert r.action_type == ActionType.META


def test_intent_unknown_when_no_rule_matches():
    r = classify_situation(_act(raw_intent_hint="xyzzy"))
    assert r.intent == Intent.UNKNOWN


@pytest.mark.parametrize("intent_hint,expected_type", [
    ("read", ActionType.QUERY),
    ("write", ActionType.MUTATION),
    ("decide", ActionType.MUTATION),
    ("notify", ActionType.SIDE_EFFECT_EXTERNAL),
    ("escalate", ActionType.SIDE_EFFECT_INTERNAL),
    ("delete", ActionType.MUTATION),
    ("export", ActionType.SIDE_EFFECT_EXTERNAL),
    ("configure", ActionType.META),
    ("simulate", ActionType.META),
])
def test_action_type_derivation(intent_hint, expected_type):
    r = classify_situation(_act(raw_intent_hint=intent_hint))
    assert r.action_type == expected_type


def test_target_resolved_from_ai_systems():
    systems = [AISystem(system_id="sys1", system_class="llm_chatbot", regulatory_domains=("gdpr",))]
    r = classify_situation(_act(target_hint="sys1"), ai_systems=systems)
    assert r.target_system_id == "sys1"
    assert r.target_system_class == "llm_chatbot"
    assert RegulatoryDomain.GDPR in r.regulatory_domains


def test_target_unknown_returns_unknown_class_not_error():
    r = classify_situation(_act(target_hint="ghost"))
    assert r.target_system_id == "ghost"
    assert r.target_system_class == "unknown"


def test_target_absent_returns_unknown_class_none_id():
    r = classify_situation(_act())
    assert r.target_system_id is None
    assert r.target_system_class == "unknown"


def test_data_class_internal_when_data_refs_present():
    r = classify_situation(_act(data_refs=("d1",)))
    assert r.data_class == DataClassification.INTERNAL


def test_data_class_public_when_no_data_refs():
    r = classify_situation(_act())
    assert r.data_class == DataClassification.PUBLIC


def test_regulatory_domains_aggregate_from_system_and_scope():
    systems = [AISystem(system_id="sys1", system_class="llm", regulatory_domains=("gdpr",))]
    scopes = [Scope(scope_id="s1", target_system_id="sys1", regulatory_domains=("eu_ai_act",))]
    r = classify_situation(_act(target_hint="sys1"), ai_systems=systems, scopes=scopes)
    assert RegulatoryDomain.GDPR in r.regulatory_domains
    assert RegulatoryDomain.EU_AI_ACT in r.regulatory_domains


def test_regulatory_domains_default_none():
    r = classify_situation(_act())
    assert r.regulatory_domains == frozenset({RegulatoryDomain.NONE})


def test_unknown_domain_string_falls_back_to_none():
    systems = [AISystem(system_id="sys1", system_class="x", regulatory_domains=("future_law",))]
    r = classify_situation(_act(target_hint="sys1"), ai_systems=systems)
    assert r.regulatory_domains == frozenset({RegulatoryDomain.NONE})


def test_determinism_same_input_same_output():
    a = _act(raw_intent_hint="read", target_hint="sys1", data_refs=("d1",))
    sys_ = [AISystem(system_id="sys1", system_class="llm", regulatory_domains=("gdpr",))]
    r1 = classify_situation(a, ai_systems=sys_)
    r2 = classify_situation(a, ai_systems=sys_)
    assert r1.to_dict() == r2.to_dict()


def test_frozen_dataclass_rejects_mutation():
    r = classify_situation(_act(raw_intent_hint="read"))
    with pytest.raises(dataclasses.FrozenInstanceError):
        r.intent = Intent.WRITE


def test_situation_classification_roundtrip():
    systems = [AISystem(system_id="sys1", system_class="llm", regulatory_domains=("gdpr",))]
    r = classify_situation(_act(raw_intent_hint="read", target_hint="sys1"), ai_systems=systems)
    r2 = SituationClassification.from_dict(r.to_dict())
    assert r == r2


def test_scope_without_matching_system_ignored():
    scopes = [Scope(scope_id="s1", target_system_id="other", regulatory_domains=("gdpr",))]
    r = classify_situation(_act(target_hint="sys1"), scopes=scopes)
    assert r.regulatory_domains == frozenset({RegulatoryDomain.NONE})


def test_classification_reason_contains_key_fields():
    r = classify_situation(_act(raw_intent_hint="read"))
    assert "intent=read" in r.classification_reason
    assert "data_class=" in r.classification_reason
    assert "action_type=" in r.classification_reason
