"""Classifier tests (design §3)."""

import pytest

from src.protocols.runtime.regulatory_discovery.classifier import (
    MLClassifierStub,
    RuleClassifier,
    _eval_predicate,
)
from src.protocols.runtime.regulatory_discovery.pack import PackVersion, RegulatoryPack


def _pack(rules):
    return RegulatoryPack(
        pack_id="p", pack_version=PackVersion.parse("1.0.0"),
        schema_version=PackVersion.parse("1.0.0"),
        jurisdiction="EU", regime_family="ai",
        effective_from="2026-04-23", effective_until=None,
        applicability_rules=tuple(rules), precedence_hints={},
        controls_ref="x", signature="sig",
    )


def test_eq_predicate_true_and_false():
    p = {"field": "sector", "op": "eq", "value": "health"}
    assert _eval_predicate(p, {"sector": "health"}) is True
    assert _eval_predicate(p, {"sector": "finance"}) is False


def test_in_predicate():
    p = {"field": "deployment_model", "op": "in",
         "value": ["on_prem", "sovereign_cloud"]}
    assert _eval_predicate(p, {"deployment_model": "on_prem"}) is True
    assert _eval_predicate(p, {"deployment_model": "partner_cloud"}) is False


def test_in_predicate_empty_choices_returns_false():
    p = {"field": "sector", "op": "in"}  # missing value -> []
    assert _eval_predicate(p, {"sector": "health"}) is False


def test_contains_predicate_handles_lists_and_missing_field():
    p = {"field": "deployment_jurisdictions", "op": "contains", "value": "EU"}
    assert _eval_predicate(p, {"deployment_jurisdictions": ["EU", "US"]}) is True
    assert _eval_predicate(p, {"deployment_jurisdictions": ["BR"]}) is False
    assert _eval_predicate(p, {}) is False
    # non-iterable target returns False rather than raising
    assert _eval_predicate(p, {"deployment_jurisdictions": 42}) is False


def test_true_false_predicates():
    assert _eval_predicate({"field": "x", "op": "true"}, {"x": True}) is True
    assert _eval_predicate({"field": "x", "op": "true"}, {"x": False}) is False
    assert _eval_predicate({"field": "x", "op": "false"}, {"x": False}) is True
    assert _eval_predicate({"field": "x", "op": "false"}, {"x": True}) is False


def test_unsupported_op_raises():
    with pytest.raises(ValueError):
        _eval_predicate({"field": "x", "op": "regex", "value": "."}, {"x": "y"})


def test_missing_field_raises():
    with pytest.raises(ValueError):
        _eval_predicate({"op": "eq", "value": 1}, {"x": 1})


def test_matches_requires_all_predicates():
    c = RuleClassifier()
    pack = _pack([
        {"field": "sector", "op": "eq", "value": "health"},
        {"field": "agentic_capability_present", "op": "true"},
    ])
    assert c.matches(pack, {"sector": "health", "agentic_capability_present": True})
    assert not c.matches(pack, {"sector": "health", "agentic_capability_present": False})


def test_matches_returns_false_for_pack_with_no_rules():
    c = RuleClassifier()
    pack = _pack([])
    assert c.matches(pack, {"sector": "health"}) is False


def test_classify_orders_results_deterministically():
    c = RuleClassifier()
    p_eu = _pack([{"field": "ok", "op": "true"}])
    p_uk = RegulatoryPack(
        pack_id="uk-ai", pack_version=PackVersion.parse("1.0.0"),
        schema_version=PackVersion.parse("1.0.0"),
        jurisdiction="UK", regime_family="ai",
        effective_from="2026-04-23", effective_until=None,
        applicability_rules=({"field": "ok", "op": "true"},),
        precedence_hints={}, controls_ref="x", signature="sig",
    )
    out = c.classify({"ok": True}, [p_uk, p_eu])
    assert [p.jurisdiction for p in out] == ["EU", "UK"]


def test_ml_classifier_stub_raises_not_implemented():
    with pytest.raises(NotImplementedError):
        MLClassifierStub().classify({}, [])
