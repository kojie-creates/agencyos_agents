"""
Tests for WQ-266: External Evidence Ingestion Layer (Architect-ratified schema).

Coverage:
1. ExternalEvidenceRecord.to_dict() round-trip (legacy schema preserved)
2. EvidenceIngester.ingest() returns correct record with all fields set
3. Each ExternalEventKind value accepted
4. decision_id=None allowed
5. Log write failure is swallowed (fire-and-forget)
6. NormalizedEvent construction and to_dict() round-trip
7. NormalizedEventStore.save() standalone path (no correlation_id)
8. NormalizedEventStore.save() attaches linked_evidence when correlation_id resolves
9. NormalizedEventStore.save() falls back to standalone when correlation_id unresolved
10. POST /api/events/ingest 202 with valid body (Architect contract)
11. POST /api/events/ingest 401 with missing/wrong token
12. POST /api/events/ingest 422 with missing required field
13. POST /api/events/ingest 202 response shape: event_id, status, trace_attached
"""

from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Ensure repo root is on path
REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.protocols.runtime.evidence.schema import (
    ExternalEvidenceRecord,
    ExternalEventKind,
    NormalizedEvent,
    NORMALIZATION_VERSION,
)
from src.protocols.runtime.evidence.ingester import EvidenceIngester
from src.protocols.runtime.evidence.store import NormalizedEventStore


# ---------------------------------------------------------------------------
# 1. ExternalEvidenceRecord.to_dict() round-trip (legacy)
# ---------------------------------------------------------------------------

def test_to_dict_round_trip():
    record = ExternalEvidenceRecord(
        evidence_id=str(uuid.uuid4()),
        kind=ExternalEventKind.model_output,
        source="test_source",
        payload={"key": "value"},
        ingested_at="2026-04-12T00:00:00+00:00",
        decision_id="dec-123",
    )
    d = record.to_dict()
    assert d["evidence_id"] == record.evidence_id
    assert d["kind"] == "model_output"
    assert d["source"] == "test_source"
    assert d["payload"] == {"key": "value"}
    assert d["ingested_at"] == "2026-04-12T00:00:00+00:00"
    assert d["decision_id"] == "dec-123"


# ---------------------------------------------------------------------------
# 2. EvidenceIngester.ingest() returns correct record
# ---------------------------------------------------------------------------

def test_ingest_returns_record():
    mock_log = MagicMock()
    ingester = EvidenceIngester(event_log=mock_log)
    record = ingester.ingest(
        kind=ExternalEventKind.human_override,
        source="human_reviewer",
        payload={"note": "approved"},
        decision_id="dec-456",
    )
    assert isinstance(record, ExternalEvidenceRecord)
    assert record.kind == ExternalEventKind.human_override
    assert record.source == "human_reviewer"
    assert record.payload == {"note": "approved"}
    assert record.decision_id == "dec-456"
    uuid.UUID(record.evidence_id, version=4)
    assert record.ingested_at  # non-empty ISO timestamp


# ---------------------------------------------------------------------------
# 3. Each ExternalEventKind accepted
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("kind", list(ExternalEventKind))
def test_all_kinds_accepted(kind):
    mock_log = MagicMock()
    ingester = EvidenceIngester(event_log=mock_log)
    record = ingester.ingest(kind=kind, source="src", payload={})
    assert record.kind == kind


# ---------------------------------------------------------------------------
# 4. decision_id=None allowed
# ---------------------------------------------------------------------------

def test_decision_id_none():
    mock_log = MagicMock()
    ingester = EvidenceIngester(event_log=mock_log)
    record = ingester.ingest(
        kind=ExternalEventKind.system_log,
        source="syslog",
        payload={"msg": "ok"},
    )
    assert record.decision_id is None


# ---------------------------------------------------------------------------
# 5. Log write failure swallowed
# ---------------------------------------------------------------------------

def test_log_write_failure_swallowed():
    mock_log = MagicMock()
    mock_log.append_event.side_effect = RuntimeError("disk full")
    ingester = EvidenceIngester(event_log=mock_log)
    record = ingester.ingest(
        kind=ExternalEventKind.model_output,
        source="model_x",
        payload={"out": "test"},
    )
    assert record is not None


# ---------------------------------------------------------------------------
# 6. NormalizedEvent construction and to_dict() round-trip
# ---------------------------------------------------------------------------

def test_normalized_event_to_dict():
    event = NormalizedEvent(
        event_id=str(uuid.uuid4()),
        source="model_output",
        event_type="decision",
        occurred_at="2026-04-12T10:00:00+00:00",
        received_at="2026-04-12T10:00:01+00:00",
        payload={"result": "approved"},
        correlation_id="trace-abc",
        submitted_by="agent_x",
        normalization_version=NORMALIZATION_VERSION,
    )
    d = event.to_dict()
    assert d["event_id"] == event.event_id
    assert d["source"] == "model_output"
    assert d["event_type"] == "decision"
    assert d["occurred_at"] == "2026-04-12T10:00:00+00:00"
    assert d["received_at"] == "2026-04-12T10:00:01+00:00"
    assert d["payload"] == {"result": "approved"}
    assert d["correlation_id"] == "trace-abc"
    assert d["submitted_by"] == "agent_x"
    assert d["normalization_version"] == NORMALIZATION_VERSION


# ---------------------------------------------------------------------------
# 7. NormalizedEventStore.save() standalone path (no correlation_id)
# ---------------------------------------------------------------------------

def test_store_standalone_no_correlation(tmp_path):
    mock_log = MagicMock()
    mock_resolver = MagicMock(return_value=[])
    store_path = tmp_path / "evidence_store.jsonl"

    store = NormalizedEventStore(
        event_log=mock_log,
        causal_trace_resolver=mock_resolver,
        store_path=store_path,
    )
    event = NormalizedEvent(
        event_id=str(uuid.uuid4()),
        source="system_log",
        event_type="log_entry",
        occurred_at="2026-04-12T09:00:00+00:00",
        received_at="2026-04-12T09:00:01+00:00",
        payload={"msg": "boot"},
        correlation_id=None,
        submitted_by=None,
        normalization_version=NORMALIZATION_VERSION,
    )
    trace_attached = store.save(event)
    assert trace_attached is False
    # Resolver must not be called when no correlation_id
    mock_resolver.assert_not_called()
    # Standalone file must contain the record
    assert store_path.exists()
    import json
    records = [json.loads(l) for l in store_path.read_text().splitlines() if l.strip()]
    assert len(records) == 1
    assert records[0]["event_id"] == event.event_id


# ---------------------------------------------------------------------------
# 8. NormalizedEventStore.save() attaches when correlation_id resolves
# ---------------------------------------------------------------------------

def test_store_attaches_when_trace_found(tmp_path):
    mock_log = MagicMock()
    # Resolver returns non-empty list — trace exists
    mock_resolver = MagicMock(return_value=[{"trace_id": "trace-123"}])
    store_path = tmp_path / "evidence_store.jsonl"

    store = NormalizedEventStore(
        event_log=mock_log,
        causal_trace_resolver=mock_resolver,
        store_path=store_path,
    )
    event = NormalizedEvent(
        event_id=str(uuid.uuid4()),
        source="human_override",
        event_type="override",
        occurred_at="2026-04-12T09:00:00+00:00",
        received_at="2026-04-12T09:00:01+00:00",
        payload={"approved": True},
        correlation_id="trace-123",
        submitted_by="reviewer",
        normalization_version=NORMALIZATION_VERSION,
    )
    trace_attached = store.save(event)
    assert trace_attached is True
    # linked_evidence must be written to event_log
    mock_log.append_event.assert_called_once()
    call_kwargs = mock_log.append_event.call_args[1]
    assert call_kwargs["event_type"] == "linked_evidence"
    assert call_kwargs["trace_id"] == "trace-123"
    # Standalone file must NOT exist (event was attached, not stored standalone)
    assert not store_path.exists()


# ---------------------------------------------------------------------------
# 9. NormalizedEventStore.save() falls back to standalone when unresolved
# ---------------------------------------------------------------------------

def test_store_standalone_when_unresolved(tmp_path):
    mock_log = MagicMock()
    mock_resolver = MagicMock(return_value=[])  # empty — trace not found
    store_path = tmp_path / "evidence_store.jsonl"

    store = NormalizedEventStore(
        event_log=mock_log,
        causal_trace_resolver=mock_resolver,
        store_path=store_path,
    )
    event = NormalizedEvent(
        event_id=str(uuid.uuid4()),
        source="model_output",
        event_type="decision",
        occurred_at="2026-04-12T09:00:00+00:00",
        received_at="2026-04-12T09:00:01+00:00",
        payload={"val": 1},
        correlation_id="nonexistent-trace",
        submitted_by=None,
        normalization_version=NORMALIZATION_VERSION,
    )
    trace_attached = store.save(event)
    assert trace_attached is False
    # No attachment written
    mock_log.append_event.assert_not_called()
    # Standalone record persisted
    assert store_path.exists()


# ---------------------------------------------------------------------------
# FastAPI endpoint tests (10, 11, 12, 13)
# ---------------------------------------------------------------------------

@pytest.fixture
def api_client():
    """Create a fresh TestClient per test (prevents CSRF cookie persistence)."""
    with patch.dict(os.environ, {"INNERLIGHT_API_TOKEN": "test-token-abc"}):
        import importlib
        import tempfile
        from pathlib import Path as _P
        import tools.mcp.server.main as _main_mod
        importlib.reload(_main_mod)
        _main_mod._INNERLIGHT_API_TOKEN = "test-token-abc"
        # WQ-UNI-2990 — /api/events/ingest now requires scope=`submit`. Legacy
        # env token is admin-only, so mint a per-org submit-scoped key and
        # expose it on the TestClient instance.
        import monitor.org as _org
        _org._ORGS_PATH = str(_P(tempfile.mkdtemp()) / "orgs.json")
        _test_org, _ = _org.create_org("ingest-test")
        _rec, _raw = _org.mint_api_key(
            _test_org.org_id, label="ingest-key", scopes=["submit"]
        )
        from fastapi.testclient import TestClient
        client = TestClient(_main_mod.app, raise_server_exceptions=False)
        client._wq_uni_2990_submit_key = _raw  # type: ignore[attr-defined]
        yield client


_VALID_BODY = {
    "source": "model_output",
    "event_type": "decision",
    "occurred_at": "2026-04-12T10:00:00+00:00",
    "payload": {"result": "ok"},
}


# 10. 202 with valid body
def test_ingest_endpoint_202(api_client):
    resp = api_client.post(
        "/api/events/ingest",
        json=_VALID_BODY,
        headers={"Authorization": f"Bearer {api_client._wq_uni_2990_submit_key}"},
    )
    assert resp.status_code == 202


# 13. 202 response shape
def test_ingest_endpoint_response_shape(api_client):
    resp = api_client.post(
        "/api/events/ingest",
        json=_VALID_BODY,
        headers={"Authorization": f"Bearer {api_client._wq_uni_2990_submit_key}"},
    )
    assert resp.status_code == 202
    data = resp.json()
    assert data["status"] == "accepted"
    assert "event_id" in data
    assert "trace_attached" in data
    uuid.UUID(data["event_id"], version=4)
    assert isinstance(data["trace_attached"], bool)


# 11. 401 with missing/wrong token
def test_ingest_endpoint_401_missing(api_client):
    resp = api_client.post(
        "/api/events/ingest",
        json=_VALID_BODY,
    )
    assert resp.status_code == 401


def test_ingest_endpoint_401_wrong_token(api_client):
    resp = api_client.post(
        "/api/events/ingest",
        json=_VALID_BODY,
        headers={"Authorization": "Bearer wrong-token"},
    )
    assert resp.status_code == 401


# 12. 422 with missing required field (event_type omitted)
def test_ingest_endpoint_422_missing_event_type(api_client):
    resp = api_client.post(
        "/api/events/ingest",
        json={"source": "model_output", "occurred_at": "2026-04-12T10:00:00+00:00", "payload": {}},
        headers={"Authorization": f"Bearer {api_client._wq_uni_2990_submit_key}"},
    )
    assert resp.status_code == 422
    body = resp.json()
    assert "error" in body, f"Expected 'error' key in 422 body, got: {body}"
    assert "field" in body, f"Expected 'field' key in 422 body, got: {body}"
    assert body["field"] == "event_type"


# 422 with missing source
def test_ingest_endpoint_422_missing_source(api_client):
    resp = api_client.post(
        "/api/events/ingest",
        json={"event_type": "decision", "occurred_at": "2026-04-12T10:00:00+00:00", "payload": {}},
        headers={"Authorization": f"Bearer {api_client._wq_uni_2990_submit_key}"},
    )
    assert resp.status_code == 422
    body = resp.json()
    assert "error" in body, f"Expected 'error' key in 422 body, got: {body}"
    assert "field" in body, f"Expected 'field' key in 422 body, got: {body}"
    assert body["field"] == "source"


# 422 with missing occurred_at
def test_ingest_endpoint_422_missing_occurred_at(api_client):
    resp = api_client.post(
        "/api/events/ingest",
        json={"source": "model_output", "event_type": "decision", "payload": {}},
        headers={"Authorization": f"Bearer {api_client._wq_uni_2990_submit_key}"},
    )
    assert resp.status_code == 422
    body = resp.json()
    assert "error" in body, f"Expected 'error' key in 422 body, got: {body}"
    assert "field" in body, f"Expected 'field' key in 422 body, got: {body}"
    assert body["field"] == "occurred_at"


# 14. trace_attached=True when correlation_id resolves via endpoint
def test_ingest_endpoint_trace_attached_true(api_client):
    """
    Patch _NORMALIZED_EVIDENCE_STORE's causal_trace_resolver to return a non-empty
    list, then POST with a correlation_id and assert trace_attached is True.
    """
    import tools.mcp.server.main as _main_mod

    mock_resolver = MagicMock(return_value=[{"trace_id": "trace-endpoint-123"}])
    original_resolver = _main_mod._NORMALIZED_EVIDENCE_STORE._causal_trace_resolver
    _main_mod._NORMALIZED_EVIDENCE_STORE._causal_trace_resolver = mock_resolver
    try:
        resp = api_client.post(
            "/api/events/ingest",
            json={
                "source": "model_output",
                "event_type": "decision",
                "occurred_at": "2026-04-12T10:00:00+00:00",
                "payload": {"result": "ok"},
                "correlation_id": "trace-endpoint-123",
            },
            headers={"Authorization": f"Bearer {api_client._wq_uni_2990_submit_key}"},
        )
        assert resp.status_code == 202
        data = resp.json()
        assert data["trace_attached"] is True, f"Expected trace_attached=True, got: {data}"
    finally:
        _main_mod._NORMALIZED_EVIDENCE_STORE._causal_trace_resolver = original_resolver


# ============================================================================
# WQ-330 — Idempotency & Replay Protection
# ============================================================================

import json as _json

# ---------------------------------------------------------------------------
# NormalizedEventStore.is_duplicate / get_by_id
# ---------------------------------------------------------------------------

def test_is_duplicate_false_for_new_event(tmp_path):
    mock_log = MagicMock()
    mock_resolver = MagicMock(return_value=[])
    store = NormalizedEventStore(
        event_log=mock_log,
        causal_trace_resolver=mock_resolver,
        store_path=tmp_path / "evidence_store.jsonl",
    )
    assert store.is_duplicate("never-seen-id") is False


def test_is_duplicate_true_after_save(tmp_path):
    mock_log = MagicMock()
    mock_resolver = MagicMock(return_value=[])
    store_path = tmp_path / "evidence_store.jsonl"
    store = NormalizedEventStore(
        event_log=mock_log,
        causal_trace_resolver=mock_resolver,
        store_path=store_path,
    )
    event = NormalizedEvent(
        event_id="evt-abc123",
        source="test",
        event_type="decision",
        occurred_at="2026-04-13T00:00:00+00:00",
        received_at="2026-04-13T00:00:01+00:00",
        payload={},
        correlation_id=None,
        submitted_by=None,
        normalization_version=NORMALIZATION_VERSION,
    )
    store.save(event)
    assert store.is_duplicate("evt-abc123") is True
    assert store.is_duplicate("never-seen-id") is False


def test_get_by_id_returns_event(tmp_path):
    mock_log = MagicMock()
    mock_resolver = MagicMock(return_value=[])
    store_path = tmp_path / "evidence_store.jsonl"
    store = NormalizedEventStore(
        event_log=mock_log,
        causal_trace_resolver=mock_resolver,
        store_path=store_path,
    )
    original_event = NormalizedEvent(
        event_id="evt-xyz789",
        source="test",
        event_type="override",
        occurred_at="2026-04-13T00:00:00+00:00",
        received_at="2026-04-13T00:00:01+00:00",
        payload={"approved": True},
        correlation_id=None,
        submitted_by="reviewer",
        normalization_version=NORMALIZATION_VERSION,
    )
    store.save(original_event)

    fetched = store.get_by_id("evt-xyz789")
    assert fetched is not None
    assert fetched.event_id == "evt-xyz789"
    assert fetched.event_type == "override"
    assert fetched.payload == {"approved": True}


def test_get_by_id_none_for_unknown(tmp_path):
    mock_log = MagicMock()
    mock_resolver = MagicMock(return_value=[])
    store = NormalizedEventStore(
        event_log=mock_log,
        causal_trace_resolver=mock_resolver,
        store_path=tmp_path / "evidence_store.jsonl",
    )
    assert store.get_by_id("unknown-id") is None


# ---------------------------------------------------------------------------
# Endpoint: idempotency_key supplied, duplicate rejected
# ---------------------------------------------------------------------------

def test_ingest_endpoint_duplicate_rejected(api_client):
    """POST with the same idempotency_key twice returns duplicate on second call."""
    idempotency_key = f"idem-{uuid.uuid4()}"
    body = {
        "source": "model_output",
        "event_type": "decision",
        "occurred_at": "2026-04-13T10:00:00+00:00",
        "payload": {"result": "ok"},
        "idempotency_key": idempotency_key,
    }
    resp1 = api_client.post(
        "/api/events/ingest",
        json=body,
        headers={"Authorization": f"Bearer {api_client._wq_uni_2990_submit_key}"},
    )
    assert resp1.status_code == 202, f"First call failed: {resp1.text}"
    data1 = resp1.json()
    assert data1["status"] == "accepted"
    assert data1["is_duplicate"] is False
    assert data1["event_id"] == idempotency_key

    resp2 = api_client.post(
        "/api/events/ingest",
        json=body,
        headers={"Authorization": f"Bearer {api_client._wq_uni_2990_submit_key}"},
    )
    assert resp2.status_code == 202, f"Duplicate call failed: {resp2.text}"
    data2 = resp2.json()
    assert data2["status"] == "duplicate"
    assert data2["is_duplicate"] is True
    assert data2["event_id"] == idempotency_key
    # No new record written — trace_attached must be False for duplicate
    assert data2["trace_attached"] is False


def test_ingest_endpoint_no_idempotency_key_generates_unique_ids(api_client):
    """Without idempotency_key, each call gets a fresh event_id."""
    body = {
        "source": "model_output",
        "event_type": "decision",
        "occurred_at": "2026-04-13T10:00:00+00:00",
        "payload": {"result": "ok"},
    }
    resp1 = api_client.post(
        "/api/events/ingest",
        json=body,
        headers={"Authorization": f"Bearer {api_client._wq_uni_2990_submit_key}"},
    )
    assert resp1.status_code == 202
    id1 = resp1.json()["event_id"]

    resp2 = api_client.post(
        "/api/events/ingest",
        json=body,
        headers={"Authorization": f"Bearer {api_client._wq_uni_2990_submit_key}"},
    )
    assert resp2.status_code == 202
    id2 = resp2.json()["event_id"]

    # Both IDs are valid UUIDs and distinct
    uuid.UUID(id1, version=4)
    uuid.UUID(id2, version=4)
    assert id1 != id2
