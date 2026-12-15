"""
Tests for WQ-317 Compliance Attestation Engine.
WQ-UNI-066: No hardcoded HMAC key; key loaded from ORIN_ATTESTATION_HMAC_KEY env var.
"""

import json
import os
import tempfile

import pytest

from src.protocols.runtime.compliance.attestation import AttestationEngine


WINDOW_START = "2026-01-01T00:00:00+00:00"
WINDOW_END   = "2026-01-31T23:59:59+00:00"

_TEST_HMAC_KEY = "test-hmac-key-for-wq317"


@pytest.fixture(autouse=True)
def set_attestation_hmac_key(monkeypatch):
    """Ensure ORIN_ATTESTATION_HMAC_KEY is set for every test in this module."""
    monkeypatch.setenv("ORIN_ATTESTATION_HMAC_KEY", _TEST_HMAC_KEY)


def make_engine(tmp_dir, violation_log_path=None):
    return AttestationEngine(
        attestations_dir=tmp_dir,
        secret=b"test-secret",
        violation_log_path=violation_log_path,
    )


# ---------------------------------------------------------------------------
# generate_attestation
# ---------------------------------------------------------------------------

def test_generate_attestation_clean_window():
    """A window with no violation log produces status no_violations."""
    with tempfile.TemporaryDirectory() as tmp:
        engine = make_engine(tmp)
        attestation = engine.generate_attestation(WINDOW_START, WINDOW_END)

        assert attestation["status"] == "no_violations"
        assert attestation["violation_count"] == 0
        assert attestation["violations"] == []
        assert attestation["window_start"] == WINDOW_START
        assert attestation["window_end"] == WINDOW_END
        assert attestation["attestation_id"]
        assert attestation["generated_at"]
        assert attestation["verifiable"] is False
        assert attestation["signature"] is None


def test_generate_attestation_with_violations():
    """A window that overlaps violation timestamps produces violations_found."""
    with tempfile.TemporaryDirectory() as tmp:
        log_path = os.path.join(tmp, "violations.json")
        violations = [
            {"actor_id": "alice", "action": "approve", "attempted_at": "2026-01-15T10:00:00+00:00", "blocked": True},
            {"actor_id": "bob",   "action": "approve", "attempted_at": "2026-02-01T10:00:00+00:00", "blocked": True},
        ]
        with open(log_path, "w") as f:
            json.dump(violations, f)

        engine = make_engine(tmp, violation_log_path=log_path)
        attestation = engine.generate_attestation(WINDOW_START, WINDOW_END)

        assert attestation["status"] == "violations_found"
        assert attestation["violation_count"] == 1  # only the Jan record is in window


# ---------------------------------------------------------------------------
# sign_attestation / verify_attestation
# ---------------------------------------------------------------------------

def test_sign_and_verify():
    """Signed attestation passes verification."""
    with tempfile.TemporaryDirectory() as tmp:
        engine = make_engine(tmp)
        attestation = engine.generate_attestation(WINDOW_START, WINDOW_END)
        engine.sign_attestation(attestation)

        assert attestation["verifiable"] is True
        assert attestation["signature"] is not None
        assert engine.verify_attestation(attestation) is True


def test_verify_fails_on_tampered_attestation():
    """Modifying a field after signing causes verification to fail."""
    with tempfile.TemporaryDirectory() as tmp:
        engine = make_engine(tmp)
        attestation = engine.generate_attestation(WINDOW_START, WINDOW_END)
        engine.sign_attestation(attestation)

        attestation["status"] = "no_violations_TAMPERED"
        assert engine.verify_attestation(attestation) is False


def test_verify_fails_without_signature():
    """Unsigned attestation fails verification."""
    with tempfile.TemporaryDirectory() as tmp:
        engine = make_engine(tmp)
        attestation = engine.generate_attestation(WINDOW_START, WINDOW_END)
        assert engine.verify_attestation(attestation) is False


# ---------------------------------------------------------------------------
# store_attestation
# ---------------------------------------------------------------------------

def test_store_attestation_writes_file():
    """store_attestation creates a JSON file in the tmp directory."""
    with tempfile.TemporaryDirectory() as tmp:
        engine = make_engine(tmp)
        attestation = engine.generate_attestation(WINDOW_START, WINDOW_END)
        engine.sign_attestation(attestation)

        path = engine.store_attestation(attestation)

        assert os.path.exists(path)
        assert path.startswith(tmp)
        with open(path) as f:
            on_disk = json.load(f)
        assert on_disk["attestation_id"] == attestation["attestation_id"]
        assert on_disk["status"] == "no_violations"


def test_store_attestation_creates_dir_if_missing():
    """store_attestation creates missing subdirectories."""
    with tempfile.TemporaryDirectory() as tmp:
        sub = os.path.join(tmp, "nested", "attestations")
        engine = make_engine(sub)
        attestation = engine.generate_attestation(WINDOW_START, WINDOW_END)
        path = engine.store_attestation(attestation)
        assert os.path.exists(path)


# ---------------------------------------------------------------------------
# link_artifacts
# ---------------------------------------------------------------------------

def test_link_artifacts():
    """link_artifacts appends artifact IDs and deduplicates."""
    with tempfile.TemporaryDirectory() as tmp:
        engine = make_engine(tmp)
        attestation = engine.generate_attestation(WINDOW_START, WINDOW_END)

        artifact_ids = ["ev-001", "snap-002", "dec-003"]
        engine.link_artifacts(attestation, artifact_ids)

        assert set(attestation["linked_artifact_ids"]) == set(artifact_ids)

        # Re-linking same IDs does not duplicate
        engine.link_artifacts(attestation, ["ev-001", "snap-002"])
        assert len(attestation["linked_artifact_ids"]) == 3


def test_link_artifacts_in_stored_attestation():
    """Artifacts linked before storage appear in persisted file."""
    with tempfile.TemporaryDirectory() as tmp:
        engine = make_engine(tmp)
        attestation = engine.generate_attestation(WINDOW_START, WINDOW_END)
        engine.link_artifacts(attestation, ["decision-abc", "snapshot-xyz"])
        engine.sign_attestation(attestation)
        path = engine.store_attestation(attestation)

        with open(path) as f:
            on_disk = json.load(f)
        assert "decision-abc" in on_disk["linked_artifact_ids"]
        assert "snapshot-xyz" in on_disk["linked_artifact_ids"]


# ---------------------------------------------------------------------------
# WQ-UNI-066 — No hardcoded default key; key loaded from env var
# ---------------------------------------------------------------------------

def test_missing_env_var_raises_value_error(monkeypatch):
    """AttestationEngine(secret=None) raises ValueError when env var is absent."""
    monkeypatch.delenv("ORIN_ATTESTATION_HMAC_KEY", raising=False)
    with tempfile.TemporaryDirectory() as tmp:
        with pytest.raises(ValueError, match="ORIN_ATTESTATION_HMAC_KEY"):
            AttestationEngine(attestations_dir=tmp)


def test_secret_none_loads_from_env_var():
    """AttestationEngine(secret=None) succeeds when ORIN_ATTESTATION_HMAC_KEY is set."""
    with tempfile.TemporaryDirectory() as tmp:
        # autouse fixture sets the env var, so no secret arg needed
        engine = AttestationEngine(attestations_dir=tmp)
        attestation = engine.generate_attestation(WINDOW_START, WINDOW_END)
        engine.sign_attestation(attestation)
        assert engine.verify_attestation(attestation) is True


def test_from_env_factory_creates_working_engine():
    """from_env() classmethod builds a working engine from the env var."""
    with tempfile.TemporaryDirectory() as tmp:
        engine = AttestationEngine.from_env(attestations_dir=tmp)
        attestation = engine.generate_attestation(WINDOW_START, WINDOW_END)
        engine.sign_attestation(attestation)
        assert attestation["verifiable"] is True
        assert engine.verify_attestation(attestation) is True


def test_from_env_raises_when_env_var_missing(monkeypatch):
    """from_env() raises ValueError when ORIN_ATTESTATION_HMAC_KEY is absent."""
    monkeypatch.delenv("ORIN_ATTESTATION_HMAC_KEY", raising=False)
    with tempfile.TemporaryDirectory() as tmp:
        with pytest.raises(ValueError, match="ORIN_ATTESTATION_HMAC_KEY"):
            AttestationEngine.from_env(attestations_dir=tmp)


def test_from_key_store_constructs_and_signs():
    """from_key_store() builds a working engine with a key-store-sourced secret."""
    from unittest.mock import patch

    with tempfile.TemporaryDirectory() as tmp:
        # Provide a master key so DekManager can encrypt DEKs
        with patch.dict(os.environ, {"INNERLIGHT_MASTER_KEY": "test-master-key", "INNERLIGHT_DATA_DIR": tmp}):
            engine = AttestationEngine.from_key_store(attestations_dir=tmp)
            attestation = engine.generate_attestation(WINDOW_START, WINDOW_END)
            engine.sign_attestation(attestation)
            assert attestation["verifiable"] is True
            assert engine.verify_attestation(attestation) is True


def test_from_key_store_uses_deterministic_key():
    """Two engines from the same key store produce compatible signatures."""
    from unittest.mock import patch

    with tempfile.TemporaryDirectory() as tmp:
        with patch.dict(os.environ, {"INNERLIGHT_MASTER_KEY": "test-master-key", "INNERLIGHT_DATA_DIR": tmp}):
            engine1 = AttestationEngine.from_key_store(attestations_dir=tmp)
            engine2 = AttestationEngine.from_key_store(attestations_dir=tmp)
            attestation = engine1.generate_attestation(WINDOW_START, WINDOW_END)
            engine1.sign_attestation(attestation)
            assert engine2.verify_attestation(attestation) is True
