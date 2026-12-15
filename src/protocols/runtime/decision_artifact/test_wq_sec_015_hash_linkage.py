"""WQ-SEC-015 — Receipt↔artifact content-hash linkage drift-guard.

Pins the convention that a TrustReceipt's artifact_content_hash equals the
content hash of the real CanonicalDecisionArtifact it summarises — and that
the hash MOVES when the sealed reasoning (rule_set, evaluation_chain_tip,
document_refs) changes. A failure here is a real drift discovery: STOP and
route to architect (per ADR), do not patch the test.
"""
from __future__ import annotations

import dataclasses

from src.protocols.runtime.decision_artifact.schema import (
    CanonicalDecisionArtifact,
    compute_artifact_content_hash,
    compute_input_hash,
    compute_trace_hash,
    generate_decision_id,
    generate_timestamp,
)
from src.protocols.runtime.decision_artifact.tca_receipt_mapper import build_tca_receipt
from src.protocols.runtime.decision_artifact.trust_receipt import BoundaryState


def _artifact(**overrides) -> CanonicalDecisionArtifact:
    base = dict(
        decision_id=generate_decision_id(),
        timestamp=generate_timestamp(),
        input_hash=compute_input_hash({"claim_id": "C-1", "amount": 120}),
        rule_set=({"rule_id": "art12", "version": "1.0"},),
        trace_hash=compute_trace_hash([{"step": 1, "rule": "art12", "outcome": "fail"}]),
        decision="block",
        execution_metadata={"host": "test", "git_sha": "deadbeef"},
        artifact_metadata={"generator": "test_wq_sec_015"},
        issuer_id="orin-system",
        key_id="orin-decision-artifact-key-2026",
        algorithm="Ed25519",
        signature="",  # content hash excludes signature by design (schema.py)
        evaluation_chain_tip="a" * 64,
    )
    base.update(overrides)
    return CanonicalDecisionArtifact(**base)


def _receipt_for(artifact: CanonicalDecisionArtifact):
    return build_tca_receipt(
        receipt_id="r-1",
        decision_id=artifact.decision_id,
        action_id="act-1",
        trace_id="tr-1",
        boundary_state=BoundaryState.deny,
        production_event=True,
        simulated=False,
        action_type="claim_decision",
        reason_code="rule_fail_art12",
        decision_outcome="denied",
        artifact_content_hash=compute_artifact_content_hash(artifact.to_dict()),
    )


class TestLinkage:
    def test_receipt_hash_equals_artifact_content_hash_both_paths(self):
        artifact = _artifact()
        receipt = _receipt_for(artifact)
        expected = compute_artifact_content_hash(artifact.to_dict())
        assert receipt.artifact_content_hash == expected
        assert artifact.for_export()["content_hash"] == expected


class TestDriftGuards:
    def test_rule_set_change_moves_hash(self):
        artifact = _artifact()
        drifted = dataclasses.replace(
            artifact, rule_set=({"rule_id": "art12", "version": "2.0"},)
        )
        assert compute_artifact_content_hash(
            artifact.to_dict()
        ) != compute_artifact_content_hash(drifted.to_dict())

    def test_evaluation_chain_tip_change_moves_hash(self):
        artifact = _artifact()
        h = compute_artifact_content_hash(artifact.to_dict())
        for new_tip in (None, "b" * 64):
            drifted = dataclasses.replace(artifact, evaluation_chain_tip=new_tip)
            assert compute_artifact_content_hash(drifted.to_dict()) != h

    def test_document_refs_change_moves_hash(self):
        artifact = _artifact()
        drifted = dataclasses.replace(
            artifact,
            document_refs={"f1": {"object_key": "k", "sha256": "c" * 64,
                                  "content_type": "application/pdf",
                                  "size": 1, "filename": "x.pdf"}},
        )
        assert compute_artifact_content_hash(
            artifact.to_dict()
        ) != compute_artifact_content_hash(drifted.to_dict())

    def test_signature_change_does_not_move_content_hash(self):
        # signature is integrity proof, not content (schema.py:224) — the
        # content hash must be stable across signing.
        artifact = _artifact()
        signed = dataclasses.replace(artifact, signature="f" * 128)
        assert compute_artifact_content_hash(
            artifact.to_dict()
        ) == compute_artifact_content_hash(signed.to_dict())
