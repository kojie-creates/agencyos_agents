"""Tests for WQ-UI-110c: Evidence hashes by trace_id REST endpoint."""

from __future__ import annotations

from unittest.mock import MagicMock
from fastapi.testclient import TestClient

from src.protocols.runtime.audit.evidence_rest import (
    register_evidence_routes,
    ERR_EVIDENCE_NOT_AUTHORIZED,
    ERR_EVIDENCE_PERSISTENCE_UNAVAILABLE,
)
from src.protocols.runtime.decision_artifact.truth_record import (
    TruthRecord,
    TruthStatus,
    EvidenceStatus,
    generate_truth_record,
)


class TestEvidenceByTrace:
    """GET /v1/audit/evidence-by-trace/{trace_id}"""

    def _make_app(self, artifact_store, chain_store):
        from fastapi import FastAPI
        app = FastAPI()
        app.state.decision_artifact_store = artifact_store
        app.state.chain_store = chain_store
        app.state.witness_super_admin_check = lambda _: True
        register_evidence_routes(app)
        return app

    def test_returns_evidence_hashes_for_known_trace(self):
        """Full resolution path: trace_id -> decision_id -> TruthRecord -> hashes."""
        truth = generate_truth_record(
            decision_id="dec_001",
            truth_status=TruthStatus.verified,
            evidence_status=EvidenceStatus.present,
            evidence_hashes=("hash_001", "hash_002", "hash_003"),
        )
        chain_mock = MagicMock()
        chain_mock.decision_id = "dec_001"

        artifact_store = MagicMock()
        artifact_store.get_truth.return_value = truth

        chain_store = MagicMock()
        chain_store.find_by_trace_id.return_value = chain_mock

        client = TestClient(self._make_app(artifact_store, chain_store))
        res = client.get("/v1/audit/evidence-by-trace/trace_abc")
        assert res.status_code == 200
        data = res.json()
        assert data["trace_id"] == "trace_abc"
        assert data["decision_id"] == "dec_001"
        assert data["evidence_hashes"] == ["hash_001", "hash_002", "hash_003"]
        chain_store.find_by_trace_id.assert_called_once_with("trace_abc")
        artifact_store.get_truth.assert_called_once_with("dec_001")

    def test_returns_empty_when_trace_not_found(self):
        """Unknown trace_id should return empty hashes with decision_id=None."""
        artifact_store = MagicMock()
        chain_store = MagicMock()
        chain_store.find_by_trace_id.return_value = None

        client = TestClient(self._make_app(artifact_store, chain_store))
        res = client.get("/v1/audit/evidence-by-trace/trace_unknown")
        assert res.status_code == 200
        data = res.json()
        assert data["trace_id"] == "trace_unknown"
        assert data["decision_id"] is None
        assert data["evidence_hashes"] == []

    def test_returns_empty_when_truth_record_missing(self):
        """Known trace_id but no TruthRecord should return empty hashes."""
        chain_mock = MagicMock()
        chain_mock.decision_id = "dec_001"

        artifact_store = MagicMock()
        artifact_store.get_truth.return_value = None

        chain_store = MagicMock()
        chain_store.find_by_trace_id.return_value = chain_mock

        client = TestClient(self._make_app(artifact_store, chain_store))
        res = client.get("/v1/audit/evidence-by-trace/trace_abc")
        assert res.status_code == 200
        data = res.json()
        assert data["trace_id"] == "trace_abc"
        assert data["decision_id"] == "dec_001"
        assert data["evidence_hashes"] == []

    def test_returns_503_when_stores_unavailable(self):
        """None stores should return 503."""
        from fastapi import FastAPI
        app = FastAPI()
        app.state.decision_artifact_store = None
        app.state.chain_store = None
        app.state.witness_super_admin_check = lambda _: True
        register_evidence_routes(app)
        client = TestClient(app)
        res = client.get("/v1/audit/evidence-by-trace/trace_abc")
        assert res.status_code == 503
        assert res.json()["error"] == ERR_EVIDENCE_PERSISTENCE_UNAVAILABLE

    def test_returns_403_when_not_super_admin(self):
        """Non-super-admin should return 403."""
        from fastapi import FastAPI
        app = FastAPI()
        artifact_store = MagicMock()
        chain_store = MagicMock()
        app.state.decision_artifact_store = artifact_store
        app.state.chain_store = chain_store
        app.state.witness_super_admin_check = lambda _: False
        register_evidence_routes(app)
        client = TestClient(app)
        res = client.get("/v1/audit/evidence-by-trace/trace_abc")
        assert res.status_code == 403
        assert res.json()["error"] == ERR_EVIDENCE_NOT_AUTHORIZED
