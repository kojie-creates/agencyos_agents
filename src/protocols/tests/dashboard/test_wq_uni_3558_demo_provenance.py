"""WQ-UNI-3558 Group A — demo-data provenance markers at origin.

REQ-3558-001  every public seed_data payload function stamps data_provenance
REQ-3558-002  dev_event_store.append stamps demo_trigger (incl. decisions merge)
REQ-3558-003  marker present iff DEMO_MODE across seeded endpoints
REQ-3558-004  seeded SSE events carry the per-event marker on the wire
REQ-3558-005  GET /api/system/page-status reports top-level demo_mode
"""
from __future__ import annotations

import inspect
import io
import json
import sys
from pathlib import Path
from unittest.mock import patch
from urllib.parse import ParseResult

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
DASHBOARD_DIR = _PROJECT_ROOT / "dashboard"
if str(DASHBOARD_DIR) not in sys.path:
    sys.path.insert(0, str(DASHBOARD_DIR))

import dashboard.server as ds  # noqa: E402
import seed_data  # noqa: E402  — top-level import, same module server.py uses
import dev_event_store  # noqa: E402


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _clean_state():
    dev_event_store.reset()
    ds._LAST_DISCOVERY_SCAN.clear()
    yield
    dev_event_store.reset()
    ds._LAST_DISCOVERY_SCAN.clear()


@pytest.fixture
def demo_on(monkeypatch):
    monkeypatch.setattr(ds, "DEMO_MODE", True)
    # server.py only imports seed_data under DEMO_MODE at module import;
    # inject it so DEMO branches resolve when the flag is forced on.
    monkeypatch.setattr(ds, "seed_data", seed_data, raising=False)


@pytest.fixture
def demo_off(monkeypatch):
    monkeypatch.setattr(ds, "DEMO_MODE", False)


# ---------------------------------------------------------------------------
# Capturing handler (pattern from test_criticality_queue_handler.py)
# ---------------------------------------------------------------------------

class _CapturingHandler(ds.Handler):
    """Handler subclass that captures responses without sockets."""

    def __init__(self, body: bytes = b"", session=("u1", "org-1", [])):
        self.headers = {}
        self.rfile = io.BytesIO(body)
        self._body_len = len(body)
        self.wfile = io.BytesIO()
        self.json_payload = None
        self.error_status = None
        self.error_payload = None
        self._session = session
        if body:
            self.headers = {"Content-Length": str(len(body))}

    def _authenticate_session(self):
        return self._session

    def _cors(self):
        pass

    def send_response(self, status):
        pass

    def send_header(self, k, v):
        pass

    def end_headers(self):
        pass

    def _serve_json(self, data):
        self.json_payload = data

    def _serve_error(self, status, data):
        self.error_status = status
        self.error_payload = data


def _serialized(handler: _CapturingHandler) -> str:
    return json.dumps(
        {
            "json": handler.json_payload,
            "error": handler.error_payload,
        },
        default=str,
    )


def _parsed(query: str = "") -> ParseResult:
    return ParseResult(
        scheme="", netloc="", path="/api/test", params="", query=query, fragment=""
    )


# ---------------------------------------------------------------------------
# REQ-3558-001 — seed_data functions stamped at origin
# ---------------------------------------------------------------------------

_HELPERS = {"now", "iso_ts"}

_ENVELOPE_CALLS = {
    "discovery_last_scan": (),
    "discovery_scan_result": (),
    "enforcement_status": (),
    "enforcement_decisions": (),
    "exception_registry": (),
    "appeal_registry": (),
    "criticality_queue": (),
    "wave_orchestrator": (),
    "escalation_contracts": (),
    "violation_map": (),
    "shadow_mode": (),
    "admissibility_status": (),
    "denial_aggregation": (),
    "adversarial_inputs": (),
    "external_actions": (),
    "external_action_holds": (),
    "proof_emitter": (),
    "cap_enforcement": (),
    "execution_boundary": (),
    "admissibility_queue": (),
    "metering_usage": ("org-acme",),
    "metering_trends": (),
    "metering_orgs": (),
}

_EVENT_LIST_CALLS = {"reflect_events": (), "discovery_events": ()}


def test_req001_public_function_inventory_is_complete():
    """Every public callable in seed_data is a helper or covered below."""
    public = {
        name
        for name, obj in vars(seed_data).items()
        if inspect.isfunction(obj) and not name.startswith("_")
    }
    covered = _HELPERS | set(_ENVELOPE_CALLS) | set(_EVENT_LIST_CALLS)
    assert public == covered, f"uncovered: {public ^ covered}"


@pytest.mark.parametrize("fn_name,args", sorted(_ENVELOPE_CALLS.items()))
def test_req001_envelope_functions_stamped(fn_name, args):
    payload = getattr(seed_data, fn_name)(*args)
    assert payload["data_provenance"] == "demo_seed"


@pytest.mark.parametrize("fn_name,args", sorted(_EVENT_LIST_CALLS.items()))
def test_req001_event_list_functions_stamped_per_event(fn_name, args):
    events = getattr(seed_data, fn_name)(*args)
    assert len(events) > 0
    for event in events:
        assert event["data_provenance"] == "demo_seed"


def test_req001_marker_vocabulary_is_exact():
    assert seed_data._PROVENANCE_SEED == "demo_seed"
    assert seed_data._PROVENANCE_KEY == "data_provenance"


def test_req001_trends_filtered_branch_stamped():
    assert seed_data.metering_trends("org-beta")["data_provenance"] == "demo_seed"


# ---------------------------------------------------------------------------
# REQ-3558-002 — dev_event_store stamps demo_trigger
# ---------------------------------------------------------------------------

def test_req002_append_stamps_demo_trigger():
    dev_event_store.append("decisions", {"action": "block"})
    rows = dev_event_store.store("decisions")
    assert rows == [{"action": "block", "data_provenance": "demo_trigger"}]


def test_req002_snapshot_carries_marker():
    dev_event_store.append("exceptions", {"id": "x1"})
    snap = dev_event_store.snapshot()
    assert snap["exceptions"][0]["data_provenance"] == "demo_trigger"


def test_req002_decisions_merge_preserves_marker(demo_on):
    dev_event_store.append("decisions", {"action": "block", "decision_id": "dev-1"})
    h = _CapturingHandler()
    h._handle_enforcement_decisions(_parsed())
    merged = h.json_payload["decisions"][0]
    assert merged["decision_id"] == "dev-1"
    assert merged["data_provenance"] == "demo_trigger"
    # cleanup: the merge inserts into the module-level seed list
    seed_data.SEED_DECISIONS[:] = [
        d for d in seed_data.SEED_DECISIONS if d.get("decision_id") != "dev-1"
    ]


def test_req002_exceptions_merge_preserves_marker(demo_on):
    dev_event_store.append("exceptions", {"id": "dev-exc-1"})
    h = _CapturingHandler()
    h._handle_exception_registry()
    rows = [e for e in h.json_payload["exceptions"] if e.get("id") == "dev-exc-1"]
    assert rows and rows[0]["data_provenance"] == "demo_trigger"
    # cleanup: seed lists are module-level and mutated by the merge
    seed_data.SEED_EXCEPTIONS[:] = [
        e for e in seed_data.SEED_EXCEPTIONS if e.get("id") != "dev-exc-1"
    ]


# ---------------------------------------------------------------------------
# REQ-3558-003 — marker present iff DEMO_MODE (seeded endpoints)
# ---------------------------------------------------------------------------

_ZERO_ARG_HANDLERS = [
    "_handle_enforcement_status",
    "_handle_shadow_mode",
    "_handle_exception_registry",
    "_handle_appeal_registry",
    "_handle_criticality_queue",
    "_handle_wave_orchestrator",
    "_handle_escalation_contracts",
    "_handle_violation_map",
    "_handle_admissibility_status",
    "_handle_denial_aggregation",
    "_handle_adversarial_inputs",
    "_handle_external_actions",
    "_handle_external_action_holds",
    "_handle_admissibility_queue",
    "_handle_proof_emitter",
    "_handle_cap_enforcement",
    "_handle_execution_boundary",
    "_handle_metering_orgs",
    "_handle_discovery_last",
]

_PARSED_ARG_HANDLERS = [
    ("_handle_enforcement_decisions", ""),
    ("_handle_metering_usage", "org_id=org-acme"),
    ("_handle_metering_trends", ""),
]


@pytest.mark.parametrize("method", _ZERO_ARG_HANDLERS)
def test_req003_demo_on_marker_present_zero_arg(demo_on, method):
    h = _CapturingHandler()
    getattr(h, method)()
    assert h.json_payload is not None, f"{method} errored: {h.error_payload}"
    assert "demo_seed" in _serialized(h)


@pytest.mark.parametrize("method,query", _PARSED_ARG_HANDLERS)
def test_req003_demo_on_marker_present_parsed_arg(demo_on, method, query):
    h = _CapturingHandler()
    getattr(h, method)(_parsed(query))
    assert h.json_payload is not None, f"{method} errored: {h.error_payload}"
    assert "demo_seed" in _serialized(h)


@pytest.mark.parametrize("method", _ZERO_ARG_HANDLERS)
def test_req003_demo_off_marker_absent_zero_arg(demo_off, method):
    h = _CapturingHandler()
    getattr(h, method)()
    out = _serialized(h)
    assert "demo_seed" not in out
    assert "demo_trigger" not in out


@pytest.mark.parametrize("method,query", _PARSED_ARG_HANDLERS)
def test_req003_demo_off_marker_absent_parsed_arg(demo_off, method, query):
    h = _CapturingHandler()
    getattr(h, method)(_parsed(query))
    out = _serialized(h)
    assert "demo_seed" not in out
    assert "demo_trigger" not in out


def test_req003_discovery_scan_demo_response_and_cache_stamped(demo_on):
    with patch.object(ds, "_broadcast_sse"):
        h = _CapturingHandler(body=b"{}")
        h._handle_discovery_scan()
    assert h.json_payload["data_provenance"] == "demo_seed"
    assert ds._LAST_DISCOVERY_SCAN["data_provenance"] == "demo_seed"


def test_req003_discovery_scan_demo_off_no_marker(demo_off):
    # Empty body -> validation 400 on the live path; no marker anywhere.
    h = _CapturingHandler(body=b"{}")
    h._handle_discovery_scan()
    assert h.error_status == 400
    out = _serialized(h)
    assert "demo_seed" not in out and "demo_trigger" not in out


# ---------------------------------------------------------------------------
# REQ-3558-004 — seeded SSE events carry the marker on the wire
# ---------------------------------------------------------------------------

class _ExplodingFlushFile:
    """wfile stand-in: captures writes, raises BrokenPipeError on flush #2
    (after the demo-seed section) so the keep-alive loop never starts."""

    def __init__(self):
        self.data = b""
        self.flushes = 0

    def write(self, chunk: bytes):
        self.data += chunk

    def flush(self):
        self.flushes += 1
        if self.flushes >= 2:
            raise BrokenPipeError


def test_req004_sse_seeded_frames_carry_marker(demo_on):
    broadcasts = []
    with patch.object(ds, "_broadcast_sse", side_effect=lambda org, p: broadcasts.append(p)):
        h = _CapturingHandler()
        h.wfile = _ExplodingFlushFile()
        h._handle_sse_stream()

    raw = h.wfile.data.decode("utf-8")
    drift_frames = [
        json.loads(block.split("data: ", 1)[1].split("\n")[0])
        for block in raw.split("\n\n")
        if block.startswith("event: witness_drift.v1")
    ]
    assert len(drift_frames) == len(seed_data.SEED_DRIFT_EVENTS)
    for frame in drift_frames:
        assert frame["data_provenance"] == "demo_seed"

    discovery_broadcasts = [
        json.loads(p) for p in broadcasts
        if '"shadow_agent.discovered"' in p
    ]
    assert len(discovery_broadcasts) == len(seed_data.SEED_AGENTS)
    for ev in discovery_broadcasts:
        assert ev["data_provenance"] == "demo_seed"


def test_req004_sse_no_seed_frames_when_demo_off(demo_off):
    with patch.object(ds, "_broadcast_sse"):
        h = _CapturingHandler()
        h.wfile = _ExplodingFlushFile()
        # flush #1 (connected) succeeds; loop's first heartbeat write
        # triggers flush #2 -> BrokenPipeError exits. Avoid the 30s q.get
        # stall by patching Queue.get to raise Empty immediately.
        from queue import Empty
        with patch.object(ds, "Queue") as mock_q:
            mock_q.return_value.get.side_effect = Empty
            h._handle_sse_stream()
    raw = h.wfile.data.decode("utf-8")
    assert "witness_drift.v1" not in raw
    assert "demo_seed" not in raw


# ---------------------------------------------------------------------------
# REQ-3558-005 — /api/system/page-status reports demo_mode
# ---------------------------------------------------------------------------

class _PageStatusHandler(_CapturingHandler):
    def __init__(self, session=None):
        super().__init__(session=session)

    def _authenticate_session(self):
        return self._session


def test_req005_page_status_reports_demo_mode_true(demo_on):
    h = _PageStatusHandler()
    h._handle_system_page_status()
    assert h.json_payload["demo_mode"] is True


def test_req005_page_status_reports_demo_mode_false(demo_off):
    h = _PageStatusHandler()
    h._handle_system_page_status()
    assert h.json_payload["demo_mode"] is False


def test_req006_page_status_effective_demo_status(demo_on):
    h = _PageStatusHandler()
    h._handle_system_page_status()
    by_route = {p.route: p for p in h.json_payload["pages"]}
    assert by_route["/invariant/enforcement"].status.value == "demo"
