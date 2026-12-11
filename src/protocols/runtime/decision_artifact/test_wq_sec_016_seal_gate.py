"""WQ-SEC-016 — Reasoning-seal enforcement on high-risk decisions.

High-risk = gate mode + boundary in {block, deny, escalate} + production.
Such a decision may not seal without a populated evaluation_chain_tip
(the granular "why this evidence outweighed that" chain, WQ-319).
"""
from __future__ import annotations

import dataclasses

import pytest

from src.protocols.runtime.decision_artifact.schema import (
    CanonicalDecisionArtifact,
    compute_artifact_content_hash,
    compute_input_hash,
    compute_trace_hash,
    generate_decision_id,
    generate_timestamp,
)
from src.protocols.runtime.decision_artifact.seal_gate import (
    ReasoningSealError,
    enforce_reasoning_seal,
    is_high_risk,
)
from src.protocols.runtime.decision_artifact.tca_receipt_mapper import build_tca_receipt
from src.protocols.runtime.decision_artifact.trust_receipt import (
    BoundaryState,
    TrustReceipt,
    generate_trust_receipt,
)


def _artifact(evaluation_chain_tip="a" * 64, **overrides) -> CanonicalDecisionArtifact:
    base = dict(
        decision_id="d-fixed-1",
        timestamp=generate_timestamp(),
        input_hash=compute_input_hash({"claim_id": "C-1"}),
        rule_set=({"rule_id": "art12", "version": "1.0"},),
        trace_hash=compute_trace_hash([{"step": 1}]),
        decision="block",
        execution_metadata={"host": "test"},
        artifact_metadata={"generator": "test_wq_sec_016"},
        issuer_id="orin-system",
        key_id="orin-decision-artifact-key-2026",
        algorithm="Ed25519",
        signature="",
        evaluation_chain_tip=evaluation_chain_tip,
    )
    base.update(overrides)
    return CanonicalDecisionArtifact(**base)


def _receipt(mode="gate", boundary_state=BoundaryState.deny,
             production_event=True, simulated=False,
             decision_id="d-fixed-1", artifact_content_hash="h" * 64) -> TrustReceipt:
    return generate_trust_receipt(
        receipt_id="r-1",
        decision_id=decision_id,
        action_id="act-1",
        trace_id="tr-1",
        boundary_state=boundary_state,
        production_event=production_event,
        simulated=simulated,
        action_type="claim_decision",
        reason_code="rule_fail",
        decision_outcome="denied",
        artifact_content_hash=artifact_content_hash,
        mode=mode,
    )


# ---------------------------------------------------------------------------
# Predicate
# ---------------------------------------------------------------------------

class TestHighRiskPredicate:
    @pytest.mark.parametrize("bs", [BoundaryState.block, BoundaryState.deny,
                                    BoundaryState.escalate])
    def test_gate_production_consequential_is_high_risk(self, bs):
        assert is_high_risk(_receipt(boundary_state=bs)) is True

    @pytest.mark.parametrize("bs", [BoundaryState.approve, BoundaryState.hold,
                                    BoundaryState.observe, BoundaryState.override])
    def test_non_consequential_boundary_is_not_high_risk(self, bs):
        assert is_high_risk(_receipt(boundary_state=bs)) is False

    def test_observe_mode_is_not_high_risk(self):
        # observe-mode receipts cannot carry block/deny (mode entitlement),
        # so use escalate — still exempt because mode != gate.
        assert is_high_risk(
            _receipt(mode="observe", boundary_state=BoundaryState.escalate)
        ) is False

    def test_simulated_is_not_high_risk(self):
        r = _receipt(production_event=False, simulated=True)
        assert is_high_risk(r) is False


# ---------------------------------------------------------------------------
# Enforcement
# ---------------------------------------------------------------------------

class TestEnforceReasoningSeal:
    def test_high_risk_without_chain_tip_refused(self):
        with pytest.raises(ReasoningSealError, match="evaluation_chain_tip"):
            enforce_reasoning_seal(_artifact(evaluation_chain_tip=None), _receipt())

    def test_high_risk_with_chain_tip_seals(self):
        assert enforce_reasoning_seal(_artifact(), _receipt()) is None

    def test_low_risk_without_chain_tip_exempt(self):
        r = _receipt(mode="warn", boundary_state=BoundaryState.escalate)
        assert enforce_reasoning_seal(
            _artifact(evaluation_chain_tip=None), r
        ) is None


# ---------------------------------------------------------------------------
# Mapper seam (artifact= kwarg on build_tca_receipt)
# ---------------------------------------------------------------------------

def _build(artifact=None, mode="gate", boundary_state=BoundaryState.deny, **kw):
    content_hash = kw.pop(
        "artifact_content_hash",
        compute_artifact_content_hash(artifact.to_dict()) if artifact else "h" * 64,
    )
    return build_tca_receipt(
        receipt_id="r-1",
        decision_id="d-fixed-1",
        action_id="act-1",
        trace_id="tr-1",
        boundary_state=boundary_state,
        production_event=True,
        simulated=False,
        action_type="claim_decision",
        reason_code="rule_fail",
        decision_outcome="denied",
        artifact_content_hash=content_hash,
        artifact=artifact,
        mode=mode,
        **kw,
    )


class TestMapperSeam:
    def test_legacy_call_without_artifact_unchanged(self):
        receipt = _build(artifact=None)
        assert receipt.artifact_content_hash == "h" * 64
        assert receipt.mode == "gate"

    def test_high_risk_artifact_without_chain_tip_refused_at_build(self):
        with pytest.raises(ReasoningSealError):
            _build(artifact=_artifact(evaluation_chain_tip=None))

    def test_high_risk_artifact_with_chain_tip_builds(self):
        artifact = _artifact()
        receipt = _build(artifact=artifact)
        assert receipt.artifact_content_hash == compute_artifact_content_hash(
            artifact.to_dict()
        )

    def test_hash_mismatch_with_artifact_refused(self):
        with pytest.raises(ValueError, match="artifact_content_hash"):
            _build(artifact=_artifact(), artifact_content_hash="0" * 64)

    def test_decision_id_mismatch_with_artifact_refused(self):
        artifact = _artifact(decision_id="d-OTHER")
        with pytest.raises(ValueError, match="decision_id"):
            _build(artifact=artifact)

    def test_low_risk_artifact_without_chain_tip_builds(self):
        artifact = _artifact(evaluation_chain_tip=None)
        receipt = _build(artifact=artifact, mode="warn",
                         boundary_state=BoundaryState.escalate)
        assert receipt.artifact_content_hash == compute_artifact_content_hash(
            artifact.to_dict()
        )
