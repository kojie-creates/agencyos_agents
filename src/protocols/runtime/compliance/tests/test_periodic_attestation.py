"""
WQ-UNI-3539 — Tests for PeriodicAttestation.
"""
from __future__ import annotations

import json

import pytest

from src.protocols.runtime.compliance.periodic_attestation import (
    AttestationAssertion,
    AttestationRecord,
    PeriodicAttestation,
)


SIGNING_KEY = "test-secret-key-3539"


class TestAttestationAssertion:
    def test_to_dict(self):
        a = AttestationAssertion(
            assertion_id="a1", framework="EU AI Act Art 10",
            claim="No violations", evidence_count=0, verified=True,
        )
        d = a.to_dict()
        assert d["assertion_id"] == "a1"
        assert d["verified"] is True


class TestAttestationRecord:
    def test_invalid_status_raises(self):
        with pytest.raises(ValueError, match="status must be one of"):
            AttestationRecord(
                attestation_id="a1", window_start="ws", window_end="we",
                generated_at="t", status="invalid", violation_count=0,
                decision_artifact_ids=(), framework_ids=(),
                assertions=(), content_hash="h", signature="s",
            )

    def test_to_dict_includes_signature(self):
        a = AttestationAssertion("a1", "F", "claim", 0, True)
        r = AttestationRecord(
            attestation_id="a1", window_start="ws", window_end="we",
            generated_at="t", status="compliant", violation_count=0,
            decision_artifact_ids=(), framework_ids=("F",),
            assertions=(a,), content_hash="h", signature="s",
        )
        d = r.to_dict(include_signature=True)
        assert "signature" in d
        assert d["signature"] == "s"

    def test_to_dict_excludes_signature(self):
        a = AttestationAssertion("a1", "F", "claim", 0, True)
        r = AttestationRecord(
            attestation_id="a1", window_start="ws", window_end="we",
            generated_at="t", status="compliant", violation_count=0,
            decision_artifact_ids=(), framework_ids=("F",),
            assertions=(a,), content_hash="h", signature="s",
        )
        d = r.to_dict(include_signature=False)
        assert "signature" not in d


class TestPeriodicAttestation:
    def test_empty_signing_key_raises(self):
        with pytest.raises(ValueError, match="signing_key must not be empty"):
            PeriodicAttestation("")

    def test_generate_attestation_compliant_window(self):
        pa = PeriodicAttestation(SIGNING_KEY)
        record = pa.generate_attestation(
            window_start="2026-01-01T00:00:00Z",
            window_end="2026-01-02T00:00:00Z",
            violations=[],
            framework_ids=["EU AI Act Art 10"],
        )
        assert record.status == "compliant"
        assert record.violation_count == 0

    def test_generate_attestation_noncompliant_window(self):
        pa = PeriodicAttestation(SIGNING_KEY)
        record = pa.generate_attestation(
            window_start="2026-01-01T00:00:00Z",
            window_end="2026-01-02T00:00:00Z",
            violations=[{"framework": "EU AI Act Art 10", "detail": "breach"}],
            framework_ids=["EU AI Act Art 10"],
        )
        assert record.status == "non_compliant"
        assert record.violation_count == 1

    def test_generate_attestation_empty_window(self):
        pa = PeriodicAttestation(SIGNING_KEY)
        record = pa.generate_attestation(
            window_start="2026-01-01T00:00:00Z",
            window_end="2026-01-02T00:00:00Z",
        )
        assert record.status == "unknown"
        assert record.violation_count == 0

    def test_attestation_links_decision_artifacts(self):
        pa = PeriodicAttestation(SIGNING_KEY)
        record = pa.generate_attestation(
            window_start="ws", window_end="we",
            decision_artifact_ids=["d1", "d2"],
            framework_ids=["F"],
        )
        assert "d1" in record.decision_artifact_ids
        assert "d2" in record.decision_artifact_ids

    def test_content_hash_deterministic(self):
        pa = PeriodicAttestation(SIGNING_KEY)
        r1 = pa.generate_attestation(
            window_start="ws", window_end="we",
            violations=[], framework_ids=["F"],
        )
        r2 = pa.generate_attestation(
            window_start="ws", window_end="we",
            violations=[], framework_ids=["F"],
        )
        # content hashes differ because attestation_id and generated_at differ
        # But compute_content_hash on the same dict produces same result
        d = {"a": 1}
        assert PeriodicAttestation.compute_content_hash(d) == PeriodicAttestation.compute_content_hash(d)

    def test_content_hash_changes_with_data(self):
        h1 = PeriodicAttestation.compute_content_hash({"a": 1})
        h2 = PeriodicAttestation.compute_content_hash({"a": 2})
        assert h1 != h2

    def test_signature_verifies_with_correct_key(self):
        pa = PeriodicAttestation(SIGNING_KEY)
        record = pa.generate_attestation(
            window_start="ws", window_end="we",
            violations=[], framework_ids=["F"],
        )
        assert pa.verify_attestation(record) is True

    def test_signature_fails_with_wrong_key(self):
        pa1 = PeriodicAttestation("key-a")
        record = pa1.generate_attestation(
            window_start="ws", window_end="we",
            violations=[], framework_ids=["F"],
        )
        pa2 = PeriodicAttestation("key-b")
        assert pa2.verify_attestation(record) is False

    def test_signature_fails_on_tampered_content(self):
        pa = PeriodicAttestation(SIGNING_KEY)
        record = pa.generate_attestation(
            window_start="ws", window_end="we",
            violations=[], framework_ids=["F"],
        )
        # Tamper with violation_count
        tampered = AttestationRecord(
            attestation_id=record.attestation_id,
            window_start=record.window_start,
            window_end=record.window_end,
            generated_at=record.generated_at,
            status=record.status,
            violation_count=999,
            decision_artifact_ids=record.decision_artifact_ids,
            framework_ids=record.framework_ids,
            assertions=record.assertions,
            content_hash=record.content_hash,
            signature=record.signature,
        )
        assert pa.verify_attestation(tampered) is False

    def test_export_produces_valid_json(self):
        pa = PeriodicAttestation(SIGNING_KEY)
        record = pa.generate_attestation(
            window_start="ws", window_end="we",
            violations=[], framework_ids=["F"],
        )
        exported = pa.export_attestation(record)
        d = json.loads(exported)
        assert d["attestation_id"] == record.attestation_id
        assert "signature" in d

    def test_export_includes_all_fields(self):
        pa = PeriodicAttestation(SIGNING_KEY)
        record = pa.generate_attestation(
            window_start="ws", window_end="we",
            violations=[],
            decision_artifact_ids=["d1"],
            framework_ids=["F"],
        )
        exported = pa.export_attestation(record)
        d = json.loads(exported)
        for key in ["attestation_id", "window_start", "window_end", "generated_at",
                     "status", "violation_count", "content_hash", "signature"]:
            assert key in d, f"Missing key: {key}"

    def test_assertions_generated_per_framework(self):
        pa = PeriodicAttestation(SIGNING_KEY)
        record = pa.generate_attestation(
            window_start="ws", window_end="we",
            violations=[],
            framework_ids=["EU AI Act Art 10", "SOC 2"],
        )
        assert len(record.assertions) == 2
        frameworks = {a.framework for a in record.assertions}
        assert frameworks == {"EU AI Act Art 10", "SOC 2"}

    def test_window_timestamps_preserved(self):
        pa = PeriodicAttestation(SIGNING_KEY)
        record = pa.generate_attestation(
            window_start="2026-01-01T00:00:00Z",
            window_end="2026-01-31T23:59:59Z",
            violations=[], framework_ids=["F"],
        )
        assert record.window_start == "2026-01-01T00:00:00Z"
        assert record.window_end == "2026-01-31T23:59:59Z"

    def test_violation_count_matches_input(self):
        pa = PeriodicAttestation(SIGNING_KEY)
        violations = [
            {"framework": "F1", "detail": "x"},
            {"framework": "F1", "detail": "y"},
            {"framework": "F2", "detail": "z"},
        ]
        record = pa.generate_attestation(
            window_start="ws", window_end="we",
            violations=violations, framework_ids=["F1", "F2"],
        )
        assert record.violation_count == 3
        assert record.status == "non_compliant"

    def test_signature_format_is_hex(self):
        pa = PeriodicAttestation(SIGNING_KEY)
        record = pa.generate_attestation(
            window_start="ws", window_end="we",
            violations=[], framework_ids=["F"],
        )
        assert len(record.signature) == 64  # SHA-256 hex
        assert all(c in "0123456789abcdef" for c in record.signature)
