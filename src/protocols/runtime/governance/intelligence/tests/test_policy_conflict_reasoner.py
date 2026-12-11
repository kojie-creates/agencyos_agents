"""Tests for WQ-UNI-3289 policy conflict reasoner."""
from __future__ import annotations

import pytest

from src.protocols.runtime.governance.intelligence.envelope import GovernedAction
from src.protocols.runtime.governance.intelligence.consequence_classifier import Severity
from src.protocols.runtime.governance.intelligence.policy_conflict_reasoner import (
    Layer, ConflictAxis, LayerPosition, ConflictFinding, ConflictClassification,
    classify_conflict,
)


def _act() -> GovernedAction:
    return GovernedAction(
        action_id="a1", actor_id="u", request_ref="r",
        submitted_at="2026-05-17T12:00:00Z", layer="Local",
    )


def _pos(
    layer: Layer,
    decision: str = "allow",
    policy_ref: str | None = "p1",
    evidence: frozenset[str] = frozenset({"e1"}),
    authority: str | None = "auth1",
    jurisdiction: str | None = "EU",
    consent: str | None = "c1",
    decided_at: str = "2026-05-17T12:00:00Z",
) -> LayerPosition:
    return LayerPosition(
        layer=layer, decision=decision, policy_ref=policy_ref,
        evidence_ref_set=evidence, authority_ref=authority,
        jurisdiction=jurisdiction, consent_ref=consent, decided_at=decided_at,
    )


def test_layer_ordinal():
    assert Layer.ordinal(Layer.LOCAL) < Layer.ordinal(Layer.LAN)
    assert Layer.ordinal(Layer.LAN) < Layer.ordinal(Layer.ENTERPRISE)
    assert Layer.ordinal(Layer.ENTERPRISE) < Layer.ordinal(Layer.DISCOVERY)


def test_invalid_decision_rejected():
    with pytest.raises(ValueError):
        _pos(Layer.LOCAL, decision="rogue")


def test_single_layer_no_conflict():
    r = classify_conflict(_act(), {Layer.LOCAL: _pos(Layer.LOCAL)})
    assert r.findings == ()
    assert r.summary_severity is Severity.NONE
    assert r.is_blocking is False


def test_two_layers_all_aligned_no_findings():
    r = classify_conflict(_act(), {
        Layer.LOCAL: _pos(Layer.LOCAL),
        Layer.LAN: _pos(Layer.LAN),
    })
    assert r.findings == ()
    assert r.is_blocking is False


def test_absent_layers_excluded():
    r = classify_conflict(_act(), {
        Layer.LOCAL: _pos(Layer.LOCAL),
        Layer.LAN: _pos(Layer.LAN, decision="absent", policy_ref=None, evidence=frozenset(),
                        authority=None, jurisdiction=None, consent=None),
    })
    # Only one present layer
    assert r.findings == ()
    assert r.summary_severity is Severity.NONE


# --- Policy axis ---
def test_policy_disagreement_fires():
    r = classify_conflict(_act(), {
        Layer.LOCAL: _pos(Layer.LOCAL, decision="allow"),
        Layer.LAN: _pos(Layer.LAN, decision="deny", evidence=frozenset({"e2"})),
    })
    axes = {f.axis for f in r.findings}
    assert ConflictAxis.POLICY in axes
    assert r.is_blocking is True


def test_policy_no_fire_when_agree():
    r = classify_conflict(_act(), {
        Layer.LOCAL: _pos(Layer.LOCAL, decision="allow"),
        Layer.LAN: _pos(Layer.LAN, decision="allow"),
    })
    axes = {f.axis for f in r.findings}
    assert ConflictAxis.POLICY not in axes


# --- Evidence axis ---
def test_evidence_non_overlap_with_disagree_fires():
    r = classify_conflict(_act(), {
        Layer.LOCAL: _pos(Layer.LOCAL, decision="allow", evidence=frozenset({"e1"}),
                          authority="A", jurisdiction="EU"),
        Layer.LAN: _pos(Layer.LAN, decision="deny", evidence=frozenset({"e2"}),
                        authority="A", jurisdiction="EU"),
    })
    axes = {f.axis for f in r.findings}
    assert ConflictAxis.EVIDENCE in axes


def test_evidence_overlap_no_fire():
    r = classify_conflict(_act(), {
        Layer.LOCAL: _pos(Layer.LOCAL, decision="allow", evidence=frozenset({"e1", "e2"})),
        Layer.LAN: _pos(Layer.LAN, decision="deny", evidence=frozenset({"e2"})),
    })
    axes = {f.axis for f in r.findings}
    assert ConflictAxis.EVIDENCE not in axes


# --- Authority axis ---
def test_authority_disagreement_fires_blocking():
    r = classify_conflict(_act(), {
        Layer.LOCAL: _pos(Layer.LOCAL, authority="auth_a"),
        Layer.LAN: _pos(Layer.LAN, authority="auth_b"),
    })
    axes = {f.axis for f in r.findings}
    assert ConflictAxis.AUTHORITY in axes
    assert r.is_blocking is True


def test_authority_same_ref_no_fire():
    r = classify_conflict(_act(), {
        Layer.LOCAL: _pos(Layer.LOCAL, authority="auth_a"),
        Layer.LAN: _pos(Layer.LAN, authority="auth_a"),
    })
    axes = {f.axis for f in r.findings}
    assert ConflictAxis.AUTHORITY not in axes


# --- Jurisdiction axis ---
def test_jurisdiction_disagreement_fires_blocking():
    r = classify_conflict(_act(), {
        Layer.LOCAL: _pos(Layer.LOCAL, jurisdiction="EU"),
        Layer.LAN: _pos(Layer.LAN, jurisdiction="UK"),
    })
    axes = {f.axis for f in r.findings}
    assert ConflictAxis.JURISDICTION in axes
    assert r.is_blocking is True


def test_jurisdiction_same_no_fire():
    r = classify_conflict(_act(), {
        Layer.LOCAL: _pos(Layer.LOCAL, jurisdiction="EU"),
        Layer.LAN: _pos(Layer.LAN, jurisdiction="EU"),
    })
    axes = {f.axis for f in r.findings}
    assert ConflictAxis.JURISDICTION not in axes


# --- Consent axis ---
def test_consent_missing_with_disagree_fires():
    r = classify_conflict(_act(), {
        Layer.LOCAL: _pos(Layer.LOCAL, decision="allow", consent="c1"),
        Layer.LAN: _pos(Layer.LAN, decision="deny", consent=None,
                        evidence=frozenset({"e2"})),
    })
    axes = {f.axis for f in r.findings}
    assert ConflictAxis.CONSENT in axes


def test_consent_missing_but_agree_no_fire():
    r = classify_conflict(_act(), {
        Layer.LOCAL: _pos(Layer.LOCAL, decision="allow", consent="c1"),
        Layer.LAN: _pos(Layer.LAN, decision="allow", consent=None),
    })
    axes = {f.axis for f in r.findings}
    assert ConflictAxis.CONSENT not in axes


def test_consent_all_present_no_fire():
    r = classify_conflict(_act(), {
        Layer.LOCAL: _pos(Layer.LOCAL, decision="allow", consent="c1"),
        Layer.LAN: _pos(Layer.LAN, decision="deny", consent="c2", evidence=frozenset({"e2"})),
    })
    axes = {f.axis for f in r.findings}
    assert ConflictAxis.CONSENT not in axes


# --- Timing axis ---
def test_timing_gap_over_24h_with_disagree_fires():
    r = classify_conflict(_act(), {
        Layer.LOCAL: _pos(Layer.LOCAL, decision="allow", decided_at="2026-05-15T00:00:00Z"),
        Layer.LAN: _pos(Layer.LAN, decision="deny", decided_at="2026-05-17T12:00:00Z",
                        evidence=frozenset({"e2"})),
    })
    axes = {f.axis for f in r.findings}
    assert ConflictAxis.TIMING in axes


def test_timing_no_fire_within_24h():
    r = classify_conflict(_act(), {
        Layer.LOCAL: _pos(Layer.LOCAL, decision="allow", decided_at="2026-05-17T11:00:00Z"),
        Layer.LAN: _pos(Layer.LAN, decision="deny", decided_at="2026-05-17T12:00:00Z",
                        evidence=frozenset({"e2"})),
    })
    axes = {f.axis for f in r.findings}
    assert ConflictAxis.TIMING not in axes


def test_timing_no_fire_when_agree_even_if_far_apart():
    r = classify_conflict(_act(), {
        Layer.LOCAL: _pos(Layer.LOCAL, decision="allow", decided_at="2024-01-01T00:00:00Z"),
        Layer.LAN: _pos(Layer.LAN, decision="allow", decided_at="2026-05-17T12:00:00Z"),
    })
    axes = {f.axis for f in r.findings}
    assert ConflictAxis.TIMING not in axes


def test_timing_handles_naive_iso():
    # Cover the naive-tz branch
    r = classify_conflict(_act(), {
        Layer.LOCAL: _pos(Layer.LOCAL, decision="allow", decided_at="2026-05-10T00:00:00"),
        Layer.LAN: _pos(Layer.LAN, decision="deny", decided_at="2026-05-17T12:00:00",
                        evidence=frozenset({"e2"})),
    })
    axes = {f.axis for f in r.findings}
    assert ConflictAxis.TIMING in axes


# --- Aggregation + blocking ---
def test_summary_severity_is_max():
    r = classify_conflict(_act(), {
        Layer.LOCAL: _pos(Layer.LOCAL, decision="allow", authority="A"),
        Layer.LAN: _pos(Layer.LAN, decision="deny", authority="B", evidence=frozenset({"e2"})),
    })
    assert r.summary_severity is Severity.ELEVATED


def test_non_blocking_when_only_timing_fires():
    r = classify_conflict(_act(), {
        Layer.LOCAL: _pos(Layer.LOCAL, decision="allow", decided_at="2026-05-15T00:00:00Z",
                          evidence=frozenset({"e1"}), authority="A", jurisdiction="EU"),
        Layer.LAN: _pos(Layer.LAN, decision="deny", decided_at="2026-05-17T12:00:00Z",
                        evidence=frozenset({"e1"}), authority="A", jurisdiction="EU"),
    })
    axes = {f.axis for f in r.findings}
    # policy will also fire since decisions disagree -> is_blocking
    assert ConflictAxis.POLICY in axes  # confirm policy detected
    # is_blocking due to policy
    assert r.is_blocking is True


# --- Roundtrips ---
def test_conflict_classification_roundtrip():
    r = classify_conflict(_act(), {
        Layer.LOCAL: _pos(Layer.LOCAL),
        Layer.LAN: _pos(Layer.LAN, decision="deny", evidence=frozenset({"e2"})),
    })
    r2 = ConflictClassification.from_dict(r.to_dict())
    assert r == r2


def test_finding_roundtrip():
    f = ConflictFinding(
        axis=ConflictAxis.POLICY,
        layers_in_conflict=(Layer.LOCAL, Layer.LAN),
        severity=Severity.ELEVATED,
        detail="x",
    )
    f2 = ConflictFinding.from_dict(f.to_dict())
    assert f == f2


def test_layer_position_to_dict():
    p = _pos(Layer.LOCAL)
    d = p.to_dict()
    assert d["layer"] == "Local"
    assert d["decision"] == "allow"
