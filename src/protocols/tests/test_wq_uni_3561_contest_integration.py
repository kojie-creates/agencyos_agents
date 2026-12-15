"""WQ-UNI-3561 REQ-3561-009 — contest submission reaches the wired PRISM chain.

Integration proof only — no edits to runtime/prism/contestability/*. A
receipt-shaped payload POSTed to the existing ``/api/v1/contestations``
endpoint must reach ``ContestationWorkflow.file_contestation``, emit a
``contestation_filed`` Witness event, and be retrievable via GET.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.protocols.runtime.prism.contestability.rest_api import create_router
from src.protocols.runtime.prism.contestability.workflow import ContestationWorkflow
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


def _make_client(tmp_path):
    log_path = tmp_path / "witness_events.jsonl"
    event_log = ImmutableEventLog(log_path, enable_crypto=False)
    workflow = ContestationWorkflow(event_log=event_log)
    app = FastAPI()
    app.include_router(create_router(workflow=workflow))
    return TestClient(app), log_path


# Receipt-shaped prefill: exactly what ContestDecisionForm sends —
# trace_id/decision_id from the TrustReceiptRow, filed_by from the session.
RECEIPT_SHAPED_PAYLOAD = {
    "trace_id": "trace_block_001",
    "decision_id": "dec_block_001",
    "filed_by": "operator@example.com",
    "evidence": "The consent record was updated before the action ran.",
}


def test_contest_post_files_and_emits_witness_event(tmp_path):
    client, log_path = _make_client(tmp_path)

    res = client.post("/api/v1/contestations", json=RECEIPT_SHAPED_PAYLOAD)
    assert res.status_code == 201
    body = res.json()
    assert body["status"] == "filed"
    assert body["decision_id"] == "dec_block_001"
    assert body["contestation_id"]
    assert body["subject_explanation"]["summary"]
    assert body["subject_explanation"]["next_steps"]

    # contestation_filed Witness event emitted through ImmutableEventLog.
    log_text = log_path.read_text(encoding="utf-8")
    assert "contestation_filed" in log_text
    assert body["contestation_id"] in log_text
    assert "trace_block_001" in log_text


def test_filed_contestation_retrievable_via_get(tmp_path):
    client, _ = _make_client(tmp_path)

    posted = client.post("/api/v1/contestations", json=RECEIPT_SHAPED_PAYLOAD).json()
    res = client.get(f"/api/v1/contestations/{posted['contestation_id']}")
    assert res.status_code == 200
    body = res.json()
    assert body["contestation_id"] == posted["contestation_id"]
    assert body["status"] == "filed"
    assert body["filed_by"] == "operator@example.com"
    assert body["deadline"]
