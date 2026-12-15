"""
WQ-293 tests: Cryptographic Signing Authority & Trust Model.

Tests the new issuer_id and key_id fields in CanonicalDecisionArtifact,
the trust endpoint, and the verify_artifact script.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import pytest

from src.protocols.runtime.decision_artifact.schema import (
    CanonicalDecisionArtifact,
    SIGNING_AUTHORITY,
    CURRENT_KEY_ID,
    ALGORITHM,
    build_canonical_artifact_bytes,
)
from src.protocols.runtime.decision_artifact.verifier import (
    verify_artifact_dict,
    verify_integrity,
    PhaseOutcome,
)


class TestSchemaFields:
    """New schema fields introduced by WQ-293."""

    def test_artifact_has_issuer_id_and_key_id_fields(self):
        """CanonicalDecisionArtifact must carry issuer_id and key_id."""
        artifact = CanonicalDecisionArtifact(
            decision_id="dec-test-001",
            timestamp="2026-04-12T00:00:00Z",
            input_hash="a" * 64,
            rule_set=( {"rule_id": "R001", "version": "1.0.0"},),
            trace_hash="b" * 64,
            decision="pass",
            execution_metadata={},
            artifact_metadata={},
            issuer_id=SIGNING_AUTHORITY,
            key_id=CURRENT_KEY_ID,
            algorithm=ALGORITHM,
            signature="c" * 128,
        )
        d = artifact.to_dict()
        assert d["issuer_id"] == SIGNING_AUTHORITY
        assert d["key_id"] == CURRENT_KEY_ID

    def test_issuer_id_constant(self):
        """SIGNING_AUTHORITY constant must be 'orin-system'."""
        assert SIGNING_AUTHORITY == "orin-system"

    def test_key_id_constant(self):
        """CURRENT_KEY_ID constant must be 'orin-decision-artifact-key-2026'."""
        assert CURRENT_KEY_ID == "orin-decision-artifact-key-2026"


class TestBuildCanonicalBytes:
    """build_canonical_artifact_bytes includes issuer_id and key_id."""

    def test_includes_issuer_id_and_key_id_in_bytes(self):
        """The canonical bytes construction must include issuer_id and key_id."""
        rule_set = ({"rule_id": "R001", "version": "1.0.0"},)
        canonical_bytes = build_canonical_artifact_bytes(
            decision_id="dec-test-001",
            timestamp="2026-04-12T00:00:00Z",
            input_hash="a" * 64,
            rule_set=rule_set,
            trace_hash="b" * 64,
            decision="pass",
            execution_metadata={},
            artifact_metadata={},
            issuer_id=SIGNING_AUTHORITY,
            key_id=CURRENT_KEY_ID,
            algorithm=ALGORITHM,
        )
        text = canonical_bytes.decode("utf-8")
        assert f"{SIGNING_AUTHORITY}\n" in text
        assert f"{CURRENT_KEY_ID}\n" in text


class TestVerifyIntegrityTrustFields:
    """verify_integrity phase-3 checks issuer_id and key_id."""

    def _minimal_dict(self, **overrides) -> dict:
        base = {
            "decision_id": "dec-test-001",
            "timestamp": "2026-04-12T00:00:00Z",
            "input_hash": "a" * 64,
            "rule_set": [{"rule_id": "R001", "version": "1.0.0"}],
            "trace_hash": "b" * 64,
            "decision": "pass",
            "execution_metadata": {},
            "artifact_metadata": {},
            "issuer_id": SIGNING_AUTHORITY,
            "key_id": CURRENT_KEY_ID,
            "algorithm": "Ed25519",
            "signature": "c" * 128,
        }
        base.update(overrides)
        return base

    def test_issuer_id_empty_fails_integrity(self):
        d = self._minimal_dict(issuer_id="")
        result = verify_integrity(d)
        assert result.outcome == PhaseOutcome.FAIL
        assert "issuer_id" in result.message

    def test_key_id_empty_fails_integrity(self):
        d = self._minimal_dict(key_id="")
        result = verify_integrity(d)
        assert result.outcome == PhaseOutcome.FAIL
        assert "key_id" in result.message

    def test_valid_issuer_id_and_key_id_pass_integrity(self):
        d = self._minimal_dict()
        result = verify_integrity(d)
        assert result.outcome == PhaseOutcome.PASS


class TestVerifyArtifactDict:
    """Integration: full three-phase verification with trust fields."""

    def test_verify_artifact_dict_with_trust_fields(self):
        """A well-formed artifact with trust fields passes all three phases."""
        from unittest.mock import patch
        from src.protocols.runtime.decision_artifact.verifier import PhaseResult, PhaseOutcome

        artifact_dict = {
            "decision_id": "dec-test-001",
            "timestamp": "2026-04-12T00:00:00Z",
            "input_hash": "a" * 64,
            "rule_set": [{"rule_id": "R001", "version": "1.0.0"}],
            "trace_hash": "b" * 64,
            "decision": "pass",
            "execution_metadata": {},
            "artifact_metadata": {},
            "issuer_id": SIGNING_AUTHORITY,
            "key_id": CURRENT_KEY_ID,
            "algorithm": "Ed25519",
            "signature": "c" * 128,
        }
        # Phase 1 (Signature) requires the private key to produce a valid
        # signature. Mock verify_signature to PASS so Phases 2 and 3 are
        # exercised against the well-formed trust fields.
        phase1_pass = PhaseResult(phase=1, name="Signature", outcome=PhaseOutcome.PASS, message="Signature valid")
        with patch("runtime.decision_artifact.verifier.verify_signature", return_value=phase1_pass):
            result = verify_artifact_dict(artifact_dict)
        assert result.all_passed, result


class TestPublicKeyEndpoint:
    """GET /api/trust/public-key endpoint."""

    def test_endpoint_returns_key_metadata(self):
        """The endpoint returns key_id, issuer_id, algorithm, and public_key."""
        from fastapi.testclient import TestClient
        import sys

        # Only run if server.main can be imported
        try:
            from tools.mcp.server.main import app, _VERIFICATION_KEY_PATH
        except ImportError as e:
            pytest.skip(f"Cannot import server.main: {e}")

        # Bootstrap a temp verification key
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".pub", delete=False
        ) as f:
            f.write("00" * 32 + "\n")  # 64-char hex public key
            temp_key_path = Path(f.name)

        try:
            # Patch the key path for this test
            import tools.mcp.server.main as server_main
            original_key_path = server_main._VERIFICATION_KEY_PATH
            server_main._VERIFICATION_KEY_PATH = temp_key_path

            client = TestClient(server_main.app)
            response = client.get("/api/trust/public-key")

            assert response.status_code == 200
            response_json = response.json()
            # The versioning middleware wraps responses in {"api_version": "v1", "data": {...}}
            data = response_json.get("data", response_json)
            assert data["key_id"] == "orin-decision-artifact-key-2026"
            assert data["issuer_id"] == "orin-system"
            assert data["algorithm"] == "Ed25519"
            assert "public_key" in data
        finally:
            server_main._VERIFICATION_KEY_PATH = original_key_path
            temp_key_path.unlink(missing_ok=True)
