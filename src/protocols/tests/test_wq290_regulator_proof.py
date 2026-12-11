"""
WQ-290 — Formal Admissibility Proof Artifact Tests.

Tests:
  - RegulatorProofArtifact schema and dict round-trip
  - CustodyEvent chain hash computation
  - RegulatorProofGenerator.generate() with in-memory store
  - JSON export round-trip
  - 3-phase verification (signature, custody, replay)
  - PDF text export fallback
"""

from __future__ import annotations

import json
import tempfile
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

_ORIN_ROOT = Path(__file__).resolve().parents[1]


class _DummyArtifactStore:
    """Minimal in-memory store for CanonicalDecisionArtifact."""

    def __init__(self) -> None:
        import uuid
        from dataclasses import dataclass, field
        from src.protocols.runtime.decision_artifact.schema import CanonicalDecisionArtifact

        @dataclass(frozen=True)
        class _FakeArtifact:
            decision_id: str
            timestamp: str
            input_hash: str
            rule_set: tuple
            trace_hash: str
            decision: str
            execution_metadata: dict
            artifact_metadata: dict
            algorithm: str
            signature: str

            def to_dict(self) -> dict:
                return {
                    "decision_id": self.decision_id,
                    "timestamp": self.timestamp,
                    "input_hash": self.input_hash,
                    "rule_set": list(self.rule_set),
                    "trace_hash": self.trace_hash,
                    "decision": self.decision,
                    "execution_metadata": dict(self.execution_metadata),
                    "artifact_metadata": dict(self.artifact_metadata),
                    "algorithm": self.algorithm,
                    "signature": self.signature,
                }

        self._FakeArtifact = _FakeArtifact
        self._store: dict[str, _FakeArtifact] = {}
        self._signing_key_set = False

    def put(self, artifact: _FakeArtifact) -> None:
        self._store[artifact.decision_id] = artifact

    def get(self, decision_id: str) -> _FakeArtifact | None:
        return self._store.get(decision_id)

    def list_all(self) -> list:
        return list(self._store.values())


@pytest.fixture
def dummy_store():
    return _DummyArtifactStore()


@pytest.fixture
def populated_store(dummy_store):
    """Store with one CanonicalDecisionArtifact."""
    from src.protocols.runtime.decision_artifact.schema import CanonicalDecisionArtifact

    art = CanonicalDecisionArtifact(
        decision_id="dec-test-001",
        timestamp=datetime.now(timezone.utc).isoformat(),
        input_hash="a" * 64,
        rule_set=( {"rule_id": "R001", "version": "1.0"}, ),
        trace_hash="b" * 64,
        decision="pass",
        execution_metadata={"host": "test"},
        artifact_metadata={"generator": "test"},
        issuer_id="test-issuer",
        key_id="test-key-001",
        algorithm="Ed25519",
        signature="abcd" * 32,
    )
    dummy_store.put(art)
    return dummy_store


@pytest.fixture
def signing_key():
    """Set a temporary Ed25519 signing key for tests.  # WQ-UNI-118: uses ORIN_REGULATOR_PROOF_SIGNING_KEY"""
    import nacl.signing
    seed = nacl.signing.SigningKey.generate()
    os.environ["ORIN_REGULATOR_PROOF_SIGNING_KEY"] = seed.encode().hex()
    yield seed.encode().hex()
    os.environ.pop("ORIN_REGULATOR_PROOF_SIGNING_KEY", None)


# ---------------------------------------------------------------------------
# Schema tests
# ---------------------------------------------------------------------------

def test_regulator_proof_artifact_to_dict():
    from src.protocols.runtime.regulator_proof.schema import (
        RegulatorProofArtifact,
        CustodyEvent,
        ReplayEvidence,
        generate_admissibility_id,
        generate_timestamp,
    )

    proof = RegulatorProofArtifact(
        admissibility_id="proof-001",
        generated_at=datetime.now(timezone.utc).isoformat(),
        regulatory_framework="EU_AI_ACT",
        submission_metadata={"submission_id": "REQ-001"},
        decision_artifacts=("dec-001",),
        replay_evidence=ReplayEvidence(replay_available=False),
        custody_chain=(
            CustodyEvent(
                occurred_at=datetime.now(timezone.utc).isoformat(),
                actor="test",
                action="generated",
                signature="sig1",
            ),
        ),
        custody_chain_hash="c" * 64,
        algorithm="Ed25519",
        signature="sig",
    )
    d = proof.to_dict()
    assert d["admissibility_id"] == "proof-001"
    assert d["regulatory_framework"] == "EU_AI_ACT"
    assert d["decision_artifacts"] == ["dec-001"]
    assert d["replay_evidence"]["replay_available"] is False
    assert len(d["custody_chain"]) == 1
    assert d["signature"] == "sig"


def test_regulator_proof_artifact_for_export():
    from src.protocols.runtime.regulator_proof.schema import (
        RegulatorProofArtifact,
        CustodyEvent,
        ReplayEvidence,
    )

    proof = RegulatorProofArtifact(
        admissibility_id="proof-002",
        generated_at=datetime.now(timezone.utc).isoformat(),
        regulatory_framework="GDPR",
        submission_metadata={},
        decision_artifacts=("dec-001",),
        replay_evidence=ReplayEvidence(replay_available=False),
        custody_chain=(
            CustodyEvent(
                occurred_at=datetime.now(timezone.utc).isoformat(),
                actor="test",
                action="generated",
                signature="sig",
            ),
        ),
        custody_chain_hash="d" * 64,
        algorithm="Ed25519",
        signature="sig",
    )
    exported = proof.for_export()
    assert "content_hash" in exported
    assert exported["content_hash"] != ""


def test_replay_evidence_to_dict():
    from src.protocols.runtime.regulator_proof.schema import ReplayEvidence

    re = ReplayEvidence(
        replay_available=True,
        matched=True,
        original_hash="h" * 64,
        computed_hash="h" * 64,
        hash_verified=True,
        original_decision="pass",
        replay_decision="pass",
        mismatch_reason="",
        criteria_versions={"provenance": "1.0"},
    )
    d = re.to_dict()
    assert d["matched"] is True
    assert d["hash_verified"] is True
    assert d["criteria_versions"] == {"provenance": "1.0"}


def test_custody_event_hash():
    from src.protocols.runtime.regulator_proof.schema import (
        CustodyEvent,
        compute_custody_event_hash,
    )

    events = [
        CustodyEvent(
            occurred_at="2026-04-12T00:00:00Z",
            actor="system",
            action="generated",
            signature="sig1",
        ),
        CustodyEvent(
            occurred_at="2026-04-12T00:01:00Z",
            actor="system",
            action="exported",
            signature="sig2",
        ),
    ]
    h1 = compute_custody_event_hash(events)
    assert len(h1) == 64  # SHA-256 hex
    # Empty chain returns a fixed hash
    h_empty = compute_custody_event_hash([])
    assert len(h_empty) == 64


def test_generate_admissibility_id():
    from src.protocols.runtime.regulator_proof.schema import generate_admissibility_id

    id1 = generate_admissibility_id()
    id2 = generate_admissibility_id()
    assert id1 != id2
    assert len(id1) == 36  # UUID4


def test_generate_timestamp():
    from src.protocols.runtime.regulator_proof.schema import generate_timestamp

    ts = generate_timestamp()
    assert "T" in ts
    assert "Z" in ts or "+" in ts  # ISO8601 UTC


# ---------------------------------------------------------------------------
# Generator tests
# ---------------------------------------------------------------------------

def test_generator_requires_store():
    from src.protocols.runtime.regulator_proof.generator import RegulatorProofGenerator

    with pytest.raises(ValueError, match="artifact_store is required"):
        RegulatorProofGenerator(artifact_store=None)


def test_generator_decision_id_not_found(populated_store):
    from src.protocols.runtime.regulator_proof.generator import RegulatorProofGenerator

    generator = RegulatorProofGenerator(
        artifact_store=populated_store,
        regulatory_framework="EU_AI_ACT",
    )
    with pytest.raises(ValueError, match="not found"):
        generator.generate(decision_ids=["nonexistent-id"])


def test_generator_basic(populated_store, signing_key, monkeypatch):
    # Use a mock signing key path for testing
    from src.protocols.runtime.regulator_proof.generator import RegulatorProofGenerator

    monkeypatch.setenv("ORIN_REGULATOR_PROOF_SIGNING_KEY", signing_key)  # WQ-UNI-118

    generator = RegulatorProofGenerator(
        artifact_store=populated_store,
        regulatory_framework="EU_AI_ACT",
        submission_metadata={"submission_id": "TEST-001"},
    )
    proof = generator.generate(
        decision_ids=["dec-test-001"],
        actions=["generated", "exported"],
    )

    assert proof.admissibility_id != ""
    assert proof.regulatory_framework == "EU_AI_ACT"
    assert proof.decision_artifacts == ("dec-test-001",)
    assert len(proof.custody_chain) == 2
    assert proof.custody_chain_hash != ""
    assert proof.signature != ""  # Signed when key is available


def test_generator_without_signing_key(populated_store):
    os.environ.pop("ORIN_REGULATOR_PROOF_SIGNING_KEY", None)  # WQ-UNI-118
    from src.protocols.runtime.regulator_proof.generator import RegulatorProofGenerator

    generator = RegulatorProofGenerator(
        artifact_store=populated_store,
        regulatory_framework="SOX",
    )
    proof = generator.generate(decision_ids=["dec-test-001"])
    # No signing key — signature is empty
    assert proof.signature == ""


def test_generator_multiple_artifacts(dummy_store, signing_key, monkeypatch):
    from src.protocols.runtime.decision_artifact.schema import CanonicalDecisionArtifact
    from src.protocols.runtime.regulator_proof.generator import RegulatorProofGenerator

    # Add two artifacts
    for i in range(2):
        art = CanonicalDecisionArtifact(
            decision_id=f"dec-multi-{i}",
            timestamp=datetime.now(timezone.utc).isoformat(),
            input_hash="a" * 64,
            rule_set=(),
            trace_hash="b" * 64,
            decision="pass",
            execution_metadata={},
            artifact_metadata={},
            issuer_id="test-issuer",
            key_id="test-key-001",
            algorithm="Ed25519",
            signature="sig",
        )
        dummy_store.put(art)

    monkeypatch.setenv("ORIN_REGULATOR_PROOF_SIGNING_KEY", signing_key)  # WQ-UNI-118

    generator = RegulatorProofGenerator(artifact_store=dummy_store)
    proof = generator.generate(
        decision_ids=["dec-multi-0", "dec-multi-1"],
        actions=["batch_generated"],
    )
    assert len(proof.decision_artifacts) == 2
    assert proof.submission_metadata["artifact_count"] == 2


# ---------------------------------------------------------------------------
# Exporter tests
# ---------------------------------------------------------------------------

def test_export_proof_to_json(populated_store, signing_key, monkeypatch, tmp_path):
    from src.protocols.runtime.regulator_proof.generator import RegulatorProofGenerator
    from src.protocols.runtime.regulator_proof.exporter import export_proof_to_json

    monkeypatch.setenv("ORIN_REGULATOR_PROOF_SIGNING_KEY", signing_key)  # WQ-UNI-118

    generator = RegulatorProofGenerator(artifact_store=populated_store)
    proof = generator.generate(decision_ids=["dec-test-001"])

    out_path = tmp_path / "proof.json"
    exported_path = export_proof_to_json(proof, out_path)

    assert exported_path.exists()
    with open(exported_path) as fh:
        data = json.load(fh)
    assert data["admissibility_id"] == proof.admissibility_id
    assert "content_hash" in data


def test_export_proof_bundle(populated_store, signing_key, monkeypatch, tmp_path):
    from src.protocols.runtime.regulator_proof.generator import RegulatorProofGenerator
    from src.protocols.runtime.regulator_proof.exporter import export_proof

    monkeypatch.setenv("ORIN_REGULATOR_PROOF_SIGNING_KEY", signing_key)  # WQ-UNI-118

    generator = RegulatorProofGenerator(artifact_store=populated_store)
    proof = generator.generate(decision_ids=["dec-test-001"])

    out_dir = tmp_path / "exports"
    proof_path, manifest = export_proof(proof, output_dir=out_dir)

    assert proof_path.exists()
    assert manifest["decision_count"] == 1
    assert manifest["signature_algorithm"] == "Ed25519"


def test_pdf_text_export_fallback(populated_store, signing_key, monkeypatch):
    from src.protocols.runtime.regulator_proof.generator import RegulatorProofGenerator
    from src.protocols.runtime.regulator_proof.exporter import export_proof_to_pdf_text

    monkeypatch.setenv("ORIN_REGULATOR_PROOF_SIGNING_KEY", signing_key)  # WQ-UNI-118

    generator = RegulatorProofGenerator(artifact_store=populated_store)
    proof = generator.generate(decision_ids=["dec-test-001"])

    text = export_proof_to_pdf_text(proof)
    assert "FORMAL ADMISSIBILITY PROOF ARTIFACT" in text
    assert proof.admissibility_id in text
    assert "CHAIN OF CUSTODY" in text
    assert "REPLAY EVIDENCE" in text


# ---------------------------------------------------------------------------
# Verifier tests
# ---------------------------------------------------------------------------

def test_verify_proof_signature_pass(populated_store, signing_key, monkeypatch, tmp_path):
    from src.protocols.runtime.regulator_proof.generator import RegulatorProofGenerator
    from src.protocols.runtime.regulator_proof.verifier import verify_proof
    import runtime.decision_artifact.verifier as da_verifier
    import runtime.regulator_proof.generator as rp_generator
    import runtime.regulator_proof.verifier as rp_verifier

    # Patch both key paths so they write/read from a temp location
    temp_key = tmp_path / "test-verification.pub"
    monkeypatch.setenv("ORIN_REGULATOR_PROOF_SIGNING_KEY", signing_key)  # WQ-UNI-118
    monkeypatch.setenv("ORIN_VERIFICATION_KEY_PATH", str(temp_key))
    monkeypatch.setattr(da_verifier, "_VERIFICATION_KEY_PATH", temp_key)
    monkeypatch.setattr(rp_generator, "_VERIFICATION_KEY_PATH", temp_key)
    monkeypatch.setattr(rp_verifier, "_VERIFICATION_KEY_PATH", temp_key)

    generator = RegulatorProofGenerator(artifact_store=populated_store)
    proof = generator.generate(decision_ids=["dec-test-001"])

    result = verify_proof(proof)
    assert result.phase1.passed  # Signature valid
    assert result.phase2.passed  # Custody chain valid
    assert result.phase3.outcome.value == "skip"  # No replay evidence


def test_verify_proof_dict(populated_store, signing_key, monkeypatch, tmp_path):
    from src.protocols.runtime.regulator_proof.generator import RegulatorProofGenerator
    from src.protocols.runtime.regulator_proof.verifier import verify_proof_dict
    import runtime.decision_artifact.verifier as da_verifier
    import runtime.regulator_proof.generator as rp_generator
    import runtime.regulator_proof.verifier as rp_verifier

    temp_key = tmp_path / "test-verification.pub"
    monkeypatch.setenv("ORIN_REGULATOR_PROOF_SIGNING_KEY", signing_key)  # WQ-UNI-118
    monkeypatch.setattr(da_verifier, "_VERIFICATION_KEY_PATH", temp_key)
    monkeypatch.setattr(rp_generator, "_VERIFICATION_KEY_PATH", temp_key)
    monkeypatch.setattr(rp_verifier, "_VERIFICATION_KEY_PATH", temp_key)

    generator = RegulatorProofGenerator(artifact_store=populated_store)
    proof = generator.generate(decision_ids=["dec-test-001"])

    result = verify_proof_dict(proof.to_dict())
    # Phase 1 (signature) and Phase 2 (custody) pass; Phase 3 skips (no replay evidence)
    assert result.phase1.passed
    assert result.phase2.passed
    assert result.phase3.outcome.value == "skip"


def test_verify_proof_custody_chain_tampered(populated_store, signing_key, monkeypatch, tmp_path):
    from src.protocols.runtime.regulator_proof.generator import RegulatorProofGenerator
    from src.protocols.runtime.regulator_proof.verifier import verify_proof
    from src.protocols.runtime.regulator_proof.schema import RegulatorProofArtifact
    import runtime.decision_artifact.verifier as da_verifier
    import runtime.regulator_proof.generator as rp_generator
    import runtime.regulator_proof.verifier as rp_verifier

    temp_key = tmp_path / "test-verification.pub"
    monkeypatch.setenv("ORIN_REGULATOR_PROOF_SIGNING_KEY", signing_key)  # WQ-UNI-118
    monkeypatch.setattr(da_verifier, "_VERIFICATION_KEY_PATH", temp_key)
    monkeypatch.setattr(rp_generator, "_VERIFICATION_KEY_PATH", temp_key)
    monkeypatch.setattr(rp_verifier, "_VERIFICATION_KEY_PATH", temp_key)

    generator = RegulatorProofGenerator(artifact_store=populated_store)
    proof = generator.generate(decision_ids=["dec-test-001"])

    # Tamper with the custody chain hash
    tampered_dict = proof.to_dict()
    tampered_dict["custody_chain_hash"] = "0" * 64

    # Reconstruct, passing a dict for replay_evidence
    tampered = RegulatorProofArtifact(
        admissibility_id=tampered_dict["admissibility_id"],
        generated_at=tampered_dict["generated_at"],
        regulatory_framework=tampered_dict["regulatory_framework"],
        submission_metadata=tampered_dict["submission_metadata"],
        decision_artifacts=tuple(tampered_dict["decision_artifacts"]),
        replay_evidence=tampered_dict["replay_evidence"],
        custody_chain=tampered_dict["custody_chain"],
        custody_chain_hash=tampered_dict["custody_chain_hash"],
        algorithm=tampered_dict["algorithm"],
        signature=tampered_dict["signature"],
    )

    result = verify_proof(tampered)
    assert not result.phase2.passed  # Custody chain integrity violated
