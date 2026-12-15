"""Tests for WQ-UNI-3288 uncertainty engine."""
from __future__ import annotations

import pytest

from src.protocols.runtime.governance.data_classification import DataClassification
from src.protocols.runtime.governance.intelligence.envelope import GovernedAction
from src.protocols.runtime.governance.intelligence.situation_awareness import (
    Intent, ActionType, RegulatoryDomain, SituationClassification,
    _INTENT_TO_ACTION_TYPE,
)
from src.protocols.runtime.governance.intelligence.consequence_classifier import Severity
from src.protocols.runtime.governance.intelligence.uncertainty_engine import (
    PolicyVersion, EvidenceSource, UncertaintyAssessment, UncertaintyFinding,
    assess_uncertainty,
    FACET_MISSING_EVIDENCE, FACET_STALE_POLICY, FACET_WEAK_AUTHORITY_CHAIN,
    FACET_UNCLEAR_JURISDICTION, FACET_MODEL_DERIVED_ONLY_PROOF, FACETS,
)


def _act(submitted: str = "2026-05-17T12:00:00Z") -> GovernedAction:
    return GovernedAction(
        action_id="a1", actor_id="u", request_ref="r",
        submitted_at=submitted, layer="Local",
    )


def _sit(intent: Intent = Intent.READ,
         domains: frozenset[RegulatoryDomain] = frozenset({RegulatoryDomain.NONE})) -> SituationClassification:
    return SituationClassification(
        intent=intent, target_system_id=None, target_system_class="unknown",
        data_class=DataClassification.PUBLIC,
        action_type=_INTENT_TO_ACTION_TYPE[intent],
        regulatory_domains=domains, classification_reason="t",
    )


# --- Missing evidence ---
def test_missing_evidence_gdpr_no_sources():
    r = assess_uncertainty(_act(), _sit(domains=frozenset({RegulatoryDomain.GDPR})))
    facets = {f.facet for f in r.findings}
    assert FACET_MISSING_EVIDENCE in facets


def test_missing_evidence_partial_present_elevated():
    ev = [EvidenceSource("e1", "lawful_basis", "human")]
    r = assess_uncertainty(_act(), _sit(domains=frozenset({RegulatoryDomain.GDPR})),
                            evidence_sources=ev)
    finding = next(f for f in r.findings if f.facet == FACET_MISSING_EVIDENCE)
    # 1 missing kind -> moderate
    assert finding.level is Severity.MODERATE


def test_missing_evidence_two_missing_elevated():
    r = assess_uncertainty(_act(), _sit(domains=frozenset({RegulatoryDomain.EU_AI_ACT})))
    finding = next(f for f in r.findings if f.facet == FACET_MISSING_EVIDENCE)
    assert finding.level is Severity.ELEVATED


def test_missing_evidence_all_present_no_finding():
    ev = [EvidenceSource("e1", "lawful_basis", "human"),
          EvidenceSource("e2", "data_subject_consent_or_lia", "human")]
    r = assess_uncertainty(_act(), _sit(domains=frozenset({RegulatoryDomain.GDPR})),
                            evidence_sources=ev)
    facets = {f.facet for f in r.findings}
    assert FACET_MISSING_EVIDENCE not in facets


def test_missing_evidence_no_domain_no_finding():
    r = assess_uncertainty(_act(), _sit())
    facets = {f.facet for f in r.findings}
    assert FACET_MISSING_EVIDENCE not in facets


# --- Stale policy thresholds ---
@pytest.mark.parametrize("days,expected", [
    (1, Severity.LOW), (7, Severity.LOW),
    (8, Severity.MODERATE), (30, Severity.MODERATE),
    (31, Severity.ELEVATED), (90, Severity.ELEVATED),
    (91, Severity.SEVERE), (365, Severity.SEVERE),
])
def test_stale_policy_thresholds(days, expected):
    from datetime import datetime, timezone, timedelta
    now = datetime(2026, 5, 17, 12, 0, 0, tzinfo=timezone.utc)
    expired = now - timedelta(days=days)
    pv = [PolicyVersion("p1", "v1", expired.isoformat().replace("+00:00", "Z"))]
    r = assess_uncertainty(_act(now.isoformat().replace("+00:00", "Z")), _sit(),
                            policy_versions=pv)
    finding = next(f for f in r.findings if f.facet == FACET_STALE_POLICY)
    assert finding.level is expected


def test_stale_policy_not_yet_expired_no_finding():
    pv = [PolicyVersion("p1", "v1", "2099-01-01T00:00:00Z")]
    r = assess_uncertainty(_act(), _sit(), policy_versions=pv)
    facets = {f.facet for f in r.findings}
    assert FACET_STALE_POLICY not in facets


def test_stale_policy_handles_naive_iso_timestamp():
    pv = [PolicyVersion("p1", "v1", "2026-05-01T00:00:00")]  # no tz
    r = assess_uncertainty(_act("2026-05-17T12:00:00Z"), _sit(), policy_versions=pv)
    facets = {f.facet for f in r.findings}
    assert FACET_STALE_POLICY in facets


def test_stale_policy_no_versions_no_finding():
    r = assess_uncertainty(_act(), _sit())
    facets = {f.facet for f in r.findings}
    assert FACET_STALE_POLICY not in facets


# --- Weak authority ---
@pytest.mark.parametrize("intent,chain_len,expected_fires", [
    (Intent.READ, 1, False),
    (Intent.READ, 0, True),
    (Intent.WRITE, 2, False),
    (Intent.WRITE, 1, True),
    (Intent.DELETE, 3, False),
    (Intent.DELETE, 2, True),
    (Intent.DELETE, 1, True),
    (Intent.EXPORT, 0, True),
])
def test_weak_authority_per_intent(intent, chain_len, expected_fires):
    chain = tuple(f"auth_{i}" for i in range(chain_len))
    r = assess_uncertainty(_act(), _sit(intent=intent), authority_chain=chain)
    facets = {f.facet for f in r.findings}
    assert (FACET_WEAK_AUTHORITY_CHAIN in facets) is expected_fires


def test_weak_authority_severity_scales_with_gap():
    # DELETE needs 3, chain=0 -> gap 3 -> SEVERE
    r = assess_uncertainty(_act(), _sit(intent=Intent.DELETE), authority_chain=())
    finding = next(f for f in r.findings if f.facet == FACET_WEAK_AUTHORITY_CHAIN)
    assert finding.level is Severity.SEVERE


def test_weak_authority_gap_one_elevated():
    # WRITE needs 2, chain=1 -> gap 1 -> ELEVATED
    r = assess_uncertainty(_act(), _sit(intent=Intent.WRITE), authority_chain=("a",))
    finding = next(f for f in r.findings if f.facet == FACET_WEAK_AUTHORITY_CHAIN)
    assert finding.level is Severity.ELEVATED


# --- Unclear jurisdiction ---
def test_unclear_jurisdiction_single_domain_no_finding():
    r = assess_uncertainty(_act(), _sit(domains=frozenset({RegulatoryDomain.GDPR})),
                            evidence_sources=[
                                EvidenceSource("e1", "lawful_basis", "human"),
                                EvidenceSource("e2", "data_subject_consent_or_lia", "human"),
                            ])
    facets = {f.facet for f in r.findings}
    assert FACET_UNCLEAR_JURISDICTION not in facets


def test_unclear_jurisdiction_multi_without_pin_fires():
    r = assess_uncertainty(_act(),
        _sit(domains=frozenset({RegulatoryDomain.GDPR, RegulatoryDomain.UK_GDPR})))
    facets = {f.facet for f in r.findings}
    assert FACET_UNCLEAR_JURISDICTION in facets


def test_unclear_jurisdiction_multi_with_pin_no_finding():
    ev = [EvidenceSource("e1", "jurisdiction_pin", "human"),
          EvidenceSource("e2", "lawful_basis", "human"),
          EvidenceSource("e3", "data_subject_consent_or_lia", "human")]
    r = assess_uncertainty(_act(),
        _sit(domains=frozenset({RegulatoryDomain.GDPR, RegulatoryDomain.UK_GDPR})),
        evidence_sources=ev)
    facets = {f.facet for f in r.findings}
    assert FACET_UNCLEAR_JURISDICTION not in facets


# --- Model-derived-only proof ---
def test_model_only_proof_fires_when_all_inference():
    ev = [EvidenceSource("e1", "lawful_basis", "model_inference"),
          EvidenceSource("e2", "data_subject_consent_or_lia", "model_inference")]
    r = assess_uncertainty(_act(), _sit(domains=frozenset({RegulatoryDomain.GDPR})),
                            evidence_sources=ev)
    facets = {f.facet for f in r.findings}
    assert FACET_MODEL_DERIVED_ONLY_PROOF in facets


def test_model_only_proof_does_not_fire_when_human_present():
    ev = [EvidenceSource("e1", "x", "model_inference"),
          EvidenceSource("e2", "y", "human")]
    r = assess_uncertainty(_act(), _sit(), evidence_sources=ev)
    facets = {f.facet for f in r.findings}
    assert FACET_MODEL_DERIVED_ONLY_PROOF not in facets


def test_model_only_proof_does_not_fire_when_no_evidence():
    r = assess_uncertainty(_act(), _sit())
    facets = {f.facet for f in r.findings}
    assert FACET_MODEL_DERIVED_ONLY_PROOF not in facets


# --- Aggregation + summary ---
def test_summary_is_max_finding_level():
    # DELETE no auth -> SEVERE; no other findings
    r = assess_uncertainty(_act(), _sit(intent=Intent.DELETE), authority_chain=())
    assert r.summary_level is Severity.SEVERE


def test_summary_none_when_no_findings():
    r = assess_uncertainty(_act(), _sit(intent=Intent.READ), authority_chain=("a",))
    assert r.summary_level is Severity.NONE
    assert r.findings == ()


# --- Schema invariants ---
def test_facets_constant_listing():
    assert set(FACETS) == {
        FACET_MISSING_EVIDENCE, FACET_STALE_POLICY, FACET_WEAK_AUTHORITY_CHAIN,
        FACET_UNCLEAR_JURISDICTION, FACET_MODEL_DERIVED_ONLY_PROOF,
    }


def test_finding_and_assessment_roundtrip():
    ev = [EvidenceSource("e1", "x", "model_inference")]
    r = assess_uncertainty(_act(), _sit(intent=Intent.DELETE, domains=frozenset({RegulatoryDomain.GDPR})),
                            authority_chain=(), evidence_sources=ev)
    r2 = UncertaintyAssessment.from_dict(r.to_dict())
    assert r == r2


def test_finding_roundtrip():
    f = UncertaintyFinding(facet=FACET_STALE_POLICY, level=Severity.MODERATE,
                           detail="x", evidence_refs=("a", "b"))
    f2 = UncertaintyFinding.from_dict(f.to_dict())
    assert f == f2
