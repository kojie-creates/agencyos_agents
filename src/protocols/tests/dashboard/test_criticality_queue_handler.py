"""WQ-WIRE-02 — non-demo path test for _handle_criticality_queue.

The whole point of this ticket: prove the NON-DEMO handler no longer throws
(it previously called a non-existent .get_all() -> AttributeError -> 500) and
returns real serialized runtime queue data. A demo-mode pass proves nothing
because seed_data masks the bug.
"""
import importlib
import sys
from pathlib import Path

import pytest

# dashboard/ is imported as a top-level package path (server.py uses
# `from seed_data import DEMO_MODE`), so add dashboard/ to sys.path.
DASHBOARD_DIR = Path(__file__).resolve().parents[2] / "dashboard"
if str(DASHBOARD_DIR) not in sys.path:
    sys.path.insert(0, str(DASHBOARD_DIR))

import server as dashboard_server  # noqa: E402
from src.protocols.runtime.compliance.invariant.criticality_review_queue import (  # noqa: E402
    REVIEW_QUEUE,
    CriticalityReviewQueue,
)
from src.protocols.runtime.compliance.invariant.exception_registry import (  # noqa: E402
    ExceptionEscalationState,
)


class _CapturingHandler(dashboard_server.Handler):
    """Handler subclass that captures _serve_json / _serve_error without sockets."""

    def __init__(self):  # bypass BaseHTTPRequestHandler socket setup
        self.json_payload = None
        self.error_status = None
        self.error_payload = None

    def _serve_json(self, data):
        self.json_payload = data

    def _serve_error(self, status, data):
        self.error_status = status
        self.error_payload = data


@pytest.fixture
def non_demo(monkeypatch):
    monkeypatch.setattr(dashboard_server, "DEMO_MODE", False)
    yield


@pytest.fixture
def clean_queue(monkeypatch):
    """Use a fresh queue as the module singleton so the test is deterministic."""
    fresh = CriticalityReviewQueue()
    monkeypatch.setattr(
        "runtime.compliance.invariant.criticality_review_queue.REVIEW_QUEUE",
        fresh,
    )
    return fresh


def test_non_demo_empty_queue_returns_200_no_throw(non_demo, clean_queue):
    h = _CapturingHandler()
    h._handle_criticality_queue()
    # The bug used to raise AttributeError -> 500. Prove no error path taken.
    assert h.error_status is None, f"handler errored: {h.error_payload}"
    assert h.json_payload == {"queue": []}


def test_non_demo_returns_real_serialized_request(non_demo, clean_queue):
    clean_queue.add_request(
        control_id="UCL-001",
        trigger_pattern="REPEAT_VIOLATION",
        exception_count=3,
        escalation_state=ExceptionEscalationState.ELEVATED,
    )
    h = _CapturingHandler()
    h._handle_criticality_queue()
    assert h.error_status is None, f"handler errored: {h.error_payload}"
    queue = h.json_payload["queue"]
    assert len(queue) == 1
    item = queue[0]
    # Real CriticalityReviewRequest fields, enums serialized to .value strings.
    assert item["control_id"] == "UCL-001"
    assert item["trigger_pattern"] == "REPEAT_VIOLATION"
    assert item["exception_count"] == 3
    assert item["current_tier"] == "T1"  # UCL-001 tier, enum.value
    assert item["escalation_state"] == "elevated"
    assert item["status"] == "pending"
    assert "request_id" in item and item["request_id"]
    assert "requested_at" in item
    # All values must be JSON-safe (no enum/dataclass leaks).
    import json
    json.dumps(item)


def test_real_class_has_no_get_all_method():
    """Regression guard: the bug was calling a non-existent .get_all().
    Confirm the real read method exists and the bogus one does not."""
    assert hasattr(CriticalityReviewQueue, "get_all_requests")
    assert not hasattr(CriticalityReviewQueue, "get_all")
    assert REVIEW_QUEUE.__class__ is CriticalityReviewQueue
