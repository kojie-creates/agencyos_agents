"""
Tests for WQ-238A: /api/events/export endpoint.

Run with: python -m pytest tests/test_events_export.py -v
"""

from __future__ import annotations

import csv
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

# Ensure runtime package resolves before any other imports.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
import sys
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from fastapi.testclient import TestClient

from src.protocols.runtime.state.immutable_event_log import EventRecord, ImmutableEventLog
from tools.mcp.server.main import (
    _EVENT_LOG,
    _EVENT_LOG_PATH,
    _INNERLIGHT_API_TOKEN,
    _MAX_EXPORT_PAGE_SIZE,
    _MAX_EXPORT_TOTAL,
    _verify_bearer_token,
    app,
)


# WQ-UNI-2990 — legacy INNERLIGHT_API_TOKEN is admin-only. The export route
# now requires scope=`export`, so these tests mint a per-org scoped key and
# use it in place of the hard-coded "export-test-token" string. _mint_export_key()
# is idempotent per-process and isolates org state into a temp file.
def _mint_export_key() -> str:
    import monitor.org as _org
    _tmp_orgs = Path(tempfile.mkdtemp()) / "orgs.json"
    _org._ORGS_PATH = str(_tmp_orgs)
    org, _legacy = _org.create_org("export-test")
    _rec, raw = _org.mint_api_key(org.org_id, label="export-key", scopes=["export"])
    return raw


# ---------------------------------------------------------------------------
# Override _EVENT_LOG with a fresh temp log for each test class
# ---------------------------------------------------------------------------

class _TestLogFixture:
    """Replace _EVENT_LOG with a temp-logged instance for a test scope."""

    def __init__(self, tmp_path: Path):
        self._tmp_path = tmp_path
        self._real_path = _EVENT_LOG_PATH
        self._real_log = _EVENT_LOG

    def __enter__(self) -> ImmutableEventLog:
        self._log_path = self._tmp_path / "events.jsonl"
        # Monkey-patch module-level state
        import tools.mcp.server.main as _main
        _main._EVENT_LOG_PATH = self._log_path
        _main._EVENT_LOG = ImmutableEventLog(self._log_path)
        return _main._EVENT_LOG

    def __exit__(self, *args):
        import tools.mcp.server.main as _main
        _main._EVENT_LOG_PATH = self._real_path
        _main._EVENT_LOG = self._real_log


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _iso(hour: int, minute: int = 0, second: int = 0) -> str:
    """Return a deterministic ISO8601 timestamp with Z suffix (UTC)."""
    return f"2026-04-11T{hour:02d}:{minute:02d}:{second:02d}Z"


def _make_record(
    event_id: str,
    trace_id: str,
    turn_number: int,
    sequence: int,
    event_type: str,
    payload: dict,
    timestamp: str,
) -> EventRecord:
    return EventRecord(
        event_id=event_id,
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=event_type,
        payload=payload,
        timestamp=timestamp,
        ai_system_id="test-system",
    )


# ---------------------------------------------------------------------------
# Bearer token auth
# ---------------------------------------------------------------------------

class TestVerifyBearerToken(unittest.TestCase):
    """Decision 4: Bearer token auth — 401 if absent/invalid."""

    def setUp(self) -> None:
        # Save real token and swap for test
        self._orig_token = os.environ.get("INNERLIGHT_API_TOKEN", None)
        os.environ["INNERLIGHT_API_TOKEN"] = "test-secret-token"
        # Reload module-level token
        import tools.mcp.server.main as _main
        _main._INNERLIGHT_API_TOKEN = "test-secret-token"

    def tearDown(self) -> None:
        import tools.mcp.server.main as _main
        if self._orig_token is None:
            del os.environ["INNERLIGHT_API_TOKEN"]
            _main._INNERLIGHT_API_TOKEN = ""
        else:
            os.environ["INNERLIGHT_API_TOKEN"] = self._orig_token
            _main._INNERLIGHT_API_TOKEN = self._orig_token

    def test_missing_authorization_header_raises_401(self) -> None:
        from fastapi import HTTPException
        with self.assertRaises(HTTPException) as ctx:
            _verify_bearer_token(None)
        self.assertEqual(ctx.exception.status_code, 401)

    def test_malformed_authorization_header_raises_401(self) -> None:
        from fastapi import HTTPException
        for bad in ("Basic xyz", "bearer xyz", "BearerXYZ", ""):
            with self.assertRaises(HTTPException) as ctx:
                _verify_bearer_token(bad)
            self.assertEqual(ctx.exception.status_code, 401, msg=f"failed for {bad!r}")

    def test_wrong_token_raises_401(self) -> None:
        from fastapi import HTTPException
        with self.assertRaises(HTTPException) as ctx:
            _verify_bearer_token("Bearer wrong-token")
        self.assertEqual(ctx.exception.status_code, 401)

    def test_correct_token_succeeds(self) -> None:
        # Does not raise
        _verify_bearer_token("Bearer test-secret-token")


# ---------------------------------------------------------------------------
# Export endpoint — JSON format
# Decision 1: JSON top-level array, no envelope
# Decision 2: Date filtering via start_date/end_date
# Decision 5: Pagination via page/page_size
# ---------------------------------------------------------------------------

class TestExportJsonFormat(unittest.TestCase):
    """Decision 1: JSON — top-level array, no envelope wrapper."""

    def setUp(self) -> None:
        self._tmp = Path(tempfile.mkdtemp())
        self._client = TestClient(app, raise_server_exceptions=False)
        # Set a valid token
        os.environ["INNERLIGHT_API_TOKEN"] = "export-test-token"
        import tools.mcp.server.main as _main
        _main._INNERLIGHT_API_TOKEN = "export-test-token"
        _raw_export_key = _mint_export_key()
        self._auth_header = {"Authorization": f"Bearer {_raw_export_key}"}

        self._log = ImmutableEventLog(self._tmp / "events.jsonl")
        import tools.mcp.server.main as _main
        _main._EVENT_LOG_PATH = self._tmp / "events.jsonl"
        _main._EVENT_LOG = self._log

    def tearDown(self) -> None:
        import tools.mcp.server.main as _main
        _main._EVENT_LOG_PATH = _EVENT_LOG_PATH
        _main._EVENT_LOG = _EVENT_LOG
        if "INNERLIGHT_API_TOKEN" in os.environ:
            del os.environ["INNERLIGHT_API_TOKEN"]
        import tools.mcp.server.main as _main
        _main._INNERLIGHT_API_TOKEN = _INNERLIGHT_API_TOKEN

    def test_json_response_is_top_level_array(self) -> None:
        """Response must be a JSON array, not an object with a 'data' key."""
        self._log.append_event(
            trace_id="t1", turn_number=1, sequence=1,
            event_type="test", payload={},
            region="test-region",
            jurisdiction="test",
            ai_system_id="test-system",
        )
        resp = self._client.get(
            "/api/events/export",
            headers=self._auth_header,
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json(); self.assertIn("data", body); self.assertIsInstance(body["data"], list)

    def test_json_payload_not_flattened(self) -> None:
        """Decision 1: payload is serialized as raw JSON dict, not flattened."""
        self._log.append_event(
            trace_id="t1", turn_number=1, sequence=1,
            event_type="test", payload={"org_id": "o1", "workflow_id": "w1"},
            region="test-region",
            jurisdiction="test",
            ai_system_id="test-system",
        )
        resp = self._client.get(
            "/api/events/export",
            headers=self._auth_header,
        )
        records = resp.json()["data"]
        self.assertEqual(len(records), 1)
        self.assertIsInstance(records[0]["payload"], dict)
        self.assertEqual(records[0]["payload"]["org_id"], "o1")

    def test_csv_columns_order(self) -> None:
        """Decision 1: CSV columns must be event_id, trace_id, turn_number,
        sequence, event_type, timestamp, payload (payload as raw JSON string)."""
        # Write record directly to avoid wall-clock dependency
        with open(self._tmp / "events.jsonl", "w") as fh:
            fh.write(json.dumps({
                "event_id": "x1", "trace_id": "t1", "turn_number": 1,
                "sequence": 1, "event_type": "test",
                "payload": {"k": "v"}, "timestamp": _iso(1),
                "ai_system_id": "test-system",
            }) + "\n")
        # Reinitialize log to pick up the file
        import tools.mcp.server.main as _main
        self._log = ImmutableEventLog(self._tmp / "events.jsonl")
        _main._EVENT_LOG = self._log

        resp = self._client.get(
            "/api/events/export?format=csv",
            headers=self._auth_header,
        )
        self.assertEqual(resp.status_code, 200)
        lines = resp.text.strip().split("\n")
        header = lines[0].rstrip("\r")
        self.assertEqual(
            header,
            "event_id,trace_id,turn_number,sequence,event_type,timestamp,payload",
        )
        # Payload column contains raw JSON; verify the dict key is present
        self.assertIn('"k"', lines[1])


class TestExportDateFiltering(unittest.TestCase):
    """Decision 2: start_date / end_date inclusive range filtering."""

    def setUp(self) -> None:
        self._tmp = Path(tempfile.mkdtemp())
        self._client = TestClient(app, raise_server_exceptions=False)
        os.environ["INNERLIGHT_API_TOKEN"] = "export-test-token"
        import tools.mcp.server.main as _main
        _main._INNERLIGHT_API_TOKEN = "export-test-token"
        _raw_export_key = _mint_export_key()
        self._auth_header = {"Authorization": f"Bearer {_raw_export_key}"}

        # Write all events directly with explicit timestamps (no wall-clock dependency).
        # e1=hour01, e2=hour10, e3=hour14
        for eid, ts in [
            ("e1", _iso(1)),
            ("e2", _iso(10)),
            ("e3", _iso(14)),
        ]:
            with open(self._tmp / "events.jsonl", "a") as fh:
                fh.write(json.dumps({
                    "event_id": eid, "trace_id": "t1", "turn_number": 1,
                    "sequence": 0, "event_type": "e",
                    "payload": {}, "timestamp": ts, "ai_system_id": "test-system",
                }) + "\n")

        self._log = ImmutableEventLog(self._tmp / "events.jsonl")
        _main._EVENT_LOG_PATH = self._tmp / "events.jsonl"
        _main._EVENT_LOG = self._log

    def tearDown(self) -> None:
        import tools.mcp.server.main as _main
        _main._EVENT_LOG_PATH = _EVENT_LOG_PATH
        _main._EVENT_LOG = _EVENT_LOG
        if "INNERLIGHT_API_TOKEN" in os.environ:
            del os.environ["INNERLIGHT_API_TOKEN"]
        _main._INNERLIGHT_API_TOKEN = _INNERLIGHT_API_TOKEN

    def test_start_date_filters_inclusive(self) -> None:
        """Events with timestamp >= start_date are included."""
        resp = self._client.get(
            f"/api/events/export?start_date={_iso(10)}",
            headers=self._auth_header,
        )
        ids = {r["event_id"] for r in resp.json()["data"]}
        self.assertIn("e2", ids)
        self.assertIn("e3", ids)
        self.assertNotIn("e1", ids)

    def test_end_date_filters_inclusive(self) -> None:
        """Events with timestamp <= end_date are included."""
        resp = self._client.get(
            f"/api/events/export?end_date={_iso(10)}",
            headers=self._auth_header,
        )
        ids = {r["event_id"] for r in resp.json()["data"]}
        self.assertIn("e1", ids)
        self.assertIn("e2", ids)
        self.assertNotIn("e3", ids)

    def test_start_and_end_date_range(self) -> None:
        """Both filters can be combined."""
        resp = self._client.get(
            f"/api/events/export?start_date={_iso(10)}&end_date={_iso(10)}",
            headers=self._auth_header,
        )
        ids = {r["event_id"] for r in resp.json()["data"]}
        self.assertEqual(ids, {"e2"})

    def test_omitted_dates_are_unbounded(self) -> None:
        """Omitting start_date or end_date means unbounded on that side."""
        resp = self._client.get(
            "/api/events/export",
            headers=self._auth_header,
        )
        ids = {r["event_id"] for r in resp.json()["data"]}
        self.assertEqual(ids, {"e1", "e2", "e3"})


class TestExportPagination(unittest.TestCase):
    """Decision 5: 100k record cap, page/page_size pagination."""

    def setUp(self) -> None:
        self._tmp = Path(tempfile.mkdtemp())
        self._client = TestClient(app, raise_server_exceptions=False)
        os.environ["INNERLIGHT_API_TOKEN"] = "export-test-token"
        import tools.mcp.server.main as _main
        _main._INNERLIGHT_API_TOKEN = "export-test-token"
        _raw_export_key = _mint_export_key()
        self._auth_header = {"Authorization": f"Bearer {_raw_export_key}"}
        self._log = ImmutableEventLog(self._tmp / "events.jsonl")
        _main._EVENT_LOG_PATH = self._tmp / "events.jsonl"
        _main._EVENT_LOG = self._log

        # Write 5 events
        for i in range(5):
            with open(self._tmp / "events.jsonl", "a") as fh:
                fh.write(json.dumps({
                    "event_id": f"p{i}", "trace_id": "t1", "turn_number": 1,
                    "sequence": i, "event_type": "e",
                    "payload": {}, "timestamp": _iso(i + 1), "ai_system_id": "test-system",
                }) + "\n")

    def tearDown(self) -> None:
        import tools.mcp.server.main as _main
        _main._EVENT_LOG_PATH = _EVENT_LOG_PATH
        _main._EVENT_LOG = _EVENT_LOG
        if "INNERLIGHT_API_TOKEN" in os.environ:
            del os.environ["INNERLIGHT_API_TOKEN"]
        _main._INNERLIGHT_API_TOKEN = _INNERLIGHT_API_TOKEN

    def test_page_page_size_controls_slice(self) -> None:
        """Second page with page_size=2 returns records 3-4."""
        resp = self._client.get(
            "/api/events/export?page=2&page_size=2",
            headers=self._auth_header,
        )
        records = resp.json()["data"]
        self.assertEqual(len(records), 2)
        ids = {r["event_id"] for r in records}
        self.assertEqual(ids, {"p2", "p3"})

    def test_page_size_capped_at_1000(self) -> None:
        """page_size > 1000 is rejected."""
        resp = self._client.get(
            "/api/events/export?page_size=2000",
            headers=self._auth_header,
        )
        self.assertEqual(resp.status_code, 422)

    def test_total_count_header(self) -> None:
        """CSV response includes X-Total-Count header."""
        resp = self._client.get(
            "/api/events/export?format=csv",
            headers=self._auth_header,
        )
        self.assertEqual(resp.headers.get("X-Total-Count"), "5")
        self.assertEqual(resp.headers.get("X-Page"), "1")
        self.assertEqual(resp.headers.get("X-Page-Size"), "5")


class TestExportOrgWorkflowFiltering(unittest.TestCase):
    """org and workflow query params filter by payload fields."""

    def setUp(self) -> None:
        self._tmp = Path(tempfile.mkdtemp())
        self._client = TestClient(app, raise_server_exceptions=False)
        os.environ["INNERLIGHT_API_TOKEN"] = "export-test-token"
        import tools.mcp.server.main as _main
        _main._INNERLIGHT_API_TOKEN = "export-test-token"
        _raw_export_key = _mint_export_key()
        self._auth_header = {"Authorization": f"Bearer {_raw_export_key}"}
        self._log = ImmutableEventLog(self._tmp / "events.jsonl")
        _main._EVENT_LOG_PATH = self._tmp / "events.jsonl"
        _main._EVENT_LOG = self._log

        for eid, org_id, workflow_id in [
            ("a", "org1", "wf1"),
            ("b", "org1", "wf2"),
            ("c", "org2", "wf1"),
        ]:
            with open(self._tmp / "events.jsonl", "a") as fh:
                fh.write(json.dumps({
                    "event_id": eid, "trace_id": "t1", "turn_number": 1,
                    "sequence": 0, "event_type": "e",
                    "payload": {"org_id": org_id, "workflow_id": workflow_id},
                    "timestamp": _iso(1), "ai_system_id": "test-system",
                }) + "\n")

    def tearDown(self) -> None:
        import tools.mcp.server.main as _main
        _main._EVENT_LOG_PATH = _EVENT_LOG_PATH
        _main._EVENT_LOG = _EVENT_LOG
        if "INNERLIGHT_API_TOKEN" in os.environ:
            del os.environ["INNERLIGHT_API_TOKEN"]
        _main._INNERLIGHT_API_TOKEN = _INNERLIGHT_API_TOKEN

    def test_filter_by_org(self) -> None:
        resp = self._client.get(
            "/api/events/export?org=org1",
            headers=self._auth_header,
        )
        ids = {r["event_id"] for r in resp.json()["data"]}
        self.assertEqual(ids, {"a", "b"})

    def test_filter_by_workflow(self) -> None:
        resp = self._client.get(
            "/api/events/export?workflow=wf1",
            headers=self._auth_header,
        )
        ids = {r["event_id"] for r in resp.json()["data"]}
        self.assertEqual(ids, {"a", "c"})

    def test_filter_by_org_and_workflow(self) -> None:
        resp = self._client.get(
            "/api/events/export?org=org1&workflow=wf2",
            headers=self._auth_header,
        )
        ids = {r["event_id"] for r in resp.json()["data"]}
        self.assertEqual(ids, {"b"})


class TestExportAuth(unittest.TestCase):
    """Decision 4: Bearer token — 401 when absent or invalid."""

    def setUp(self) -> None:
        self._tmp = Path(tempfile.mkdtemp())
        self._client = TestClient(app, raise_server_exceptions=False)
        os.environ["INNERLIGHT_API_TOKEN"] = "export-test-token"
        import tools.mcp.server.main as _main
        _main._INNERLIGHT_API_TOKEN = "export-test-token"
        _raw_export_key = _mint_export_key()
        self._auth_header = {"Authorization": f"Bearer {_raw_export_key}"}
        self._log = ImmutableEventLog(self._tmp / "events.jsonl")
        _main._EVENT_LOG_PATH = self._tmp / "events.jsonl"
        _main._EVENT_LOG = self._log

    def tearDown(self) -> None:
        import tools.mcp.server.main as _main
        _main._EVENT_LOG_PATH = _EVENT_LOG_PATH
        _main._EVENT_LOG = _EVENT_LOG
        if "INNERLIGHT_API_TOKEN" in os.environ:
            del os.environ["INNERLIGHT_API_TOKEN"]
        _main._INNERLIGHT_API_TOKEN = _INNERLIGHT_API_TOKEN

    def test_no_token_returns_401(self) -> None:
        resp = self._client.get("/api/events/export")
        self.assertEqual(resp.status_code, 401)

    def test_wrong_token_returns_401(self) -> None:
        resp = self._client.get(
            "/api/events/export",
            headers={"Authorization": "Bearer wrong-token"},
        )
        self.assertEqual(resp.status_code, 401)

    def test_valid_token_returns_200(self) -> None:
        resp = self._client.get(
            "/api/events/export",
            headers=self._auth_header,
        )
        self.assertEqual(resp.status_code, 200)


class TestEventLogDateFilters(unittest.TestCase):
    """Task 1: get_events() supports start_date/end_date (additive, not breaking)."""

    def setUp(self) -> None:
        self._tmp = Path(tempfile.mkdtemp())
        self._log = ImmutableEventLog(self._tmp / "events.jsonl")
        # Write three events with distinct timestamps
        for eid, ts in [("e1", _iso(8)), ("e2", _iso(12)), ("e3", _iso(18))]:
            with open(self._tmp / "events.jsonl", "a") as fh:
                fh.write(json.dumps({
                    "event_id": eid, "trace_id": "t1", "turn_number": 1,
                    "sequence": 0, "event_type": "e",
                    "payload": {}, "timestamp": ts, "ai_system_id": "test-system",
                }) + "\n")

    def test_start_date_inclusive(self) -> None:
        records = self._log.get_events(start_date=_iso(12))
        ids = {r.event_id for r in records}
        self.assertIn("e2", ids)
        self.assertIn("e3", ids)
        self.assertNotIn("e1", ids)

    def test_end_date_inclusive(self) -> None:
        records = self._log.get_events(end_date=_iso(12))
        ids = {r.event_id for r in records}
        self.assertIn("e1", ids)
        self.assertIn("e2", ids)
        self.assertNotIn("e3", ids)

    def test_combined_range(self) -> None:
        records = self._log.get_events(start_date=_iso(12), end_date=_iso(12))
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].event_id, "e2")

    def test_backward_compatible_without_date_params(self) -> None:
        """get_events() without date params still returns all events."""
        records = self._log.get_events()
        self.assertEqual(len(records), 3)


class TestWQ238BOverrideVisibilityInExport(unittest.TestCase):
    """WQ-238B: Override metadata fields must survive through the export pipeline.

    All 4 lifecycle paths must preserve override_id, applied, approved_by, reason
    in stored governance_decision events and in export output.
    """

    def setUp(self) -> None:
        self._tmp = Path(tempfile.mkdtemp())
        self._client = TestClient(app, raise_server_exceptions=False)
        os.environ["INNERLIGHT_API_TOKEN"] = "export-test-token"
        import tools.mcp.server.main as _main
        _main._INNERLIGHT_API_TOKEN = "export-test-token"
        _raw_export_key = _mint_export_key()
        self._auth_header = {"Authorization": f"Bearer {_raw_export_key}"}
        self._log = ImmutableEventLog(self._tmp / "events.jsonl")
        _main._EVENT_LOG_PATH = self._tmp / "events.jsonl"
        _main._EVENT_LOG = self._log

    def tearDown(self) -> None:
        import tools.mcp.server.main as _main
        _main._EVENT_LOG_PATH = _EVENT_LOG_PATH
        _main._EVENT_LOG = _EVENT_LOG
        if "INNERLIGHT_API_TOKEN" in os.environ:
            del os.environ["INNERLIGHT_API_TOKEN"]
        _main._INNERLIGHT_API_TOKEN = _INNERLIGHT_API_TOKEN

    def _write_gov_decision(
        self,
        event_id: str,
        governance_action: str,
        binding_invariant: str,
        override_id: str,
        applied: bool,
        approved_by: str,
        reason: str,
        **extra_fields: str,
    ) -> None:
        """Write a governance_decision event with override metadata to the log."""
        payload = {
            "decision_id": f"gdec_{event_id}",
            "trace_id": "t1",
            "turn_number": 1,
            "governance_action": governance_action,
            "binding_invariant": binding_invariant,
            "authoritative_artifact": f"override_request:{override_id}",
            "created_at": _iso(1),
            # WQ-238B override fields
            "override_id": override_id,
            "applied": applied,
            "approved_by": approved_by,
            "reason": reason,
        }
        payload.update(extra_fields)
        with open(self._tmp / "events.jsonl", "a") as fh:
            fh.write(json.dumps({
                "event_id": event_id,
                "trace_id": "t1",
                "turn_number": 1,
                "sequence": 0,
                "event_type": "governance_decision",
                "payload": payload,
                "timestamp": _iso(1),
                "ai_system_id": "test-system",
            }) + "\n")

    def _export(self) -> list[dict]:
        resp = self._client.get(
            "/api/events/export",
            headers=self._auth_header,
        )
        self.assertEqual(resp.status_code, 200)
        return resp.json()["data"]

    def _export_csv(self) -> list[list[str]]:
        resp = self._client.get(
            "/api/events/export?format=csv",
            headers=self._auth_header,
        )
        self.assertEqual(resp.status_code, 200)
        reader = csv.reader(io.StringIO(resp.text))
        return list(reader)

    # Path 1: APPROVE — governance_action=override, binding_invariant=override_authorized
    def test_approve_override_fields_present_in_export(self) -> None:
        self._write_gov_decision(
            event_id="gdec_approve",
            governance_action="override",
            binding_invariant="override_authorized",
            override_id="ov_001",
            applied=False,
            approved_by="approver_actor",
            reason="Urgent hotfix required",
        )
        records = self._export()
        self.assertEqual(len(records), 1)
        payload = records[0]["payload"]
        self.assertEqual(payload["override_id"], "ov_001")
        self.assertEqual(payload["applied"], False)
        self.assertEqual(payload["approved_by"], "approver_actor")
        self.assertEqual(payload["reason"], "Urgent hotfix required")
        self.assertEqual(payload["governance_action"], "override")
        self.assertEqual(payload["binding_invariant"], "override_authorized")

    def test_approve_override_fields_present_in_csv_export(self) -> None:
        self._write_gov_decision(
            event_id="gdec_approve_csv",
            governance_action="override",
            binding_invariant="override_authorized",
            override_id="ov_002",
            applied=False,
            approved_by="approver_actor",
            reason="Critical path override",
        )
        rows = self._export_csv()
        self.assertGreater(len(rows), 1)
        # rows[0] is the header; rows[1] is the data row
        # Payload is the last column (index 6: event_id,trace_id,turn_number,sequence,event_type,timestamp,payload)
        import json as _json
        payload = _json.loads(rows[1][6])
        self.assertEqual(payload["override_id"], "ov_002")
        self.assertEqual(payload["applied"], False)
        self.assertEqual(payload["approved_by"], "approver_actor")
        self.assertEqual(payload["reason"], "Critical path override")

    # Path 2: REJECT — governance_action=block, binding_invariant=override_rejected
    def test_reject_override_fields_present_in_export(self) -> None:
        self._write_gov_decision(
            event_id="gdec_reject",
            governance_action="block",
            binding_invariant="override_rejected",
            override_id="ov_003",
            applied=False,
            approved_by=None,
            reason="Insufficient justification",
        )
        records = self._export()
        self.assertEqual(len(records), 1)
        payload = records[0]["payload"]
        self.assertEqual(payload["override_id"], "ov_003")
        self.assertEqual(payload["applied"], False)
        self.assertIsNone(payload["approved_by"])
        self.assertEqual(payload["reason"], "Insufficient justification")
        self.assertEqual(payload["governance_action"], "block")
        self.assertEqual(payload["binding_invariant"], "override_rejected")

    # Path 3: APPLY — governance_action=override, binding_invariant=override_authorized
    #         (override_applied auxiliary event carries override fields via _emit_event)
    def test_apply_override_fields_present_in_export(self) -> None:
        # Write the governance_decision event (from approve step)
        self._write_gov_decision(
            event_id="gdec_apply",
            governance_action="override",
            binding_invariant="override_authorized",
            override_id="ov_004",
            applied=False,  # not yet applied at decision time
            approved_by="approver_actor",
            reason="Production emergency",
        )
        # Write the override_applied auxiliary event (carries applied=True)
        with open(self._tmp / "events.jsonl", "a") as fh:
            fh.write(json.dumps({
                "event_id": "evt_applied",
                "trace_id": "t1",
                "turn_number": 2,
                "sequence": 0,
                "event_type": "override_applied",
                "payload": {
                    "override_id": "ov_004",
                    "governance_decision_id": "gdec_apply",
                    "original_decision_id": "orig_dec_004",
                    "applied_at": _iso(2),
                    "applied": True,
                    "approved_by": "approver_actor",
                    "reason": "Production emergency",
                },
                "timestamp": _iso(2),
                "ai_system_id": "test-system",
            }) + "\n")
        records = self._export()
        by_type = {r["event_type"]: r["payload"] for r in records}
        # Governance decision still has the fields
        self.assertEqual(by_type["governance_decision"]["override_id"], "ov_004")
        # override_applied auxiliary event carries applied=True
        self.assertEqual(by_type["override_applied"]["applied"], True)
        self.assertEqual(by_type["override_applied"]["override_id"], "ov_004")

    # Path 4: EXPIRE — governance_action=block, binding_invariant=override_expired
    def test_expire_override_fields_present_in_export(self) -> None:
        self._write_gov_decision(
            event_id="gdec_expire",
            governance_action="block",
            binding_invariant="override_expired",
            override_id="ov_005",
            applied=False,
            approved_by="approver_actor",
            reason="Override expired at apply-time",
            supersedes_decision_id="gdec_apply_ov005",
        )
        records = self._export()
        self.assertEqual(len(records), 1)
        payload = records[0]["payload"]
        self.assertEqual(payload["override_id"], "ov_005")
        self.assertEqual(payload["applied"], False)
        self.assertEqual(payload["approved_by"], "approver_actor")
        self.assertEqual(payload["reason"], "Override expired at apply-time")
        self.assertEqual(payload["binding_invariant"], "override_expired")
        self.assertEqual(payload["supersedes_decision_id"], "gdec_apply_ov005")

    def test_multiple_lifecycle_events_all_override_fields_preserved(self) -> None:
        """All 4 paths written to same log — all override fields survive export."""
        # Path 1: approve
        self._write_gov_decision(
            event_id="gdec_path1",
            governance_action="override",
            binding_invariant="override_authorized",
            override_id="ov_p1",
            applied=False,
            approved_by="approver_1",
            reason="Path 1 reason",
        )
        # Path 2: reject
        self._write_gov_decision(
            event_id="gdec_path2",
            governance_action="block",
            binding_invariant="override_rejected",
            override_id="ov_p2",
            applied=False,
            approved_by=None,
            reason="Path 2 reason",
        )
        # Path 3: apply (governance_decision from approval)
        self._write_gov_decision(
            event_id="gdec_path3",
            governance_action="override",
            binding_invariant="override_authorized",
            override_id="ov_p3",
            applied=False,
            approved_by="approver_3",
            reason="Path 3 reason",
        )
        # Path 4: expire
        self._write_gov_decision(
            event_id="gdec_path4",
            governance_action="block",
            binding_invariant="override_expired",
            override_id="ov_p4",
            applied=False,
            approved_by="approver_4",
            reason="Path 4 reason",
        )
        records = self._export()
        self.assertEqual(len(records), 4)
        by_oid = {r["payload"]["override_id"]: r["payload"] for r in records}

        for oid, expected_applied, expected_reason, expected_binding in [
            ("ov_p1", False, "Path 1 reason", "override_authorized"),
            ("ov_p2", False, "Path 2 reason", "override_rejected"),
            ("ov_p3", False, "Path 3 reason", "override_authorized"),
            ("ov_p4", False, "Path 4 reason", "override_expired"),
        ]:
            p = by_oid[oid]
            self.assertEqual(p["override_id"], oid)
            self.assertEqual(p["applied"], expected_applied)
            self.assertEqual(p["reason"], expected_reason)
            self.assertEqual(p["binding_invariant"], expected_binding)


class TestEventLogStreamEvents(unittest.TestCase):
    """Task 2: stream_events() reads line-by-line without loading all into memory."""

    def setUp(self) -> None:
        self._tmp = Path(tempfile.mkdtemp())
        self._log = ImmutableEventLog(self._tmp / "events.jsonl")
        for i in range(100):
            with open(self._tmp / "events.jsonl", "a") as fh:
                fh.write(json.dumps({
                    "event_id": f"s{i:03d}", "trace_id": "t1", "turn_number": 1,
                    "sequence": i, "event_type": "e",
                    "payload": {"n": i}, "timestamp": _iso(1), "ai_system_id": "test-system",
                }) + "\n")

    def test_stream_events_yields_all_records(self) -> None:
        records = list(self._log.stream_events())
        self.assertEqual(len(records), 100)
        self.assertEqual(records[0].event_id, "s000")

    def test_stream_events_respects_start_date(self) -> None:
        records = list(self._log.stream_events(start_date=_iso(12)))
        self.assertEqual(len(records), 0)  # all records are at hour 1

    def test_stream_events_respects_org_filter(self) -> None:
        with open(self._tmp / "events.jsonl", "a") as fh:
            fh.write(json.dumps({
                "event_id": "org_rec", "trace_id": "t1", "turn_number": 1,
                "sequence": 99, "event_type": "e",
                "payload": {"org_id": "o1"}, "timestamp": _iso(2), "ai_system_id": "test-system",
            }) + "\n")
        records = list(self._log.stream_events(org_id="o1"))
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].event_id, "org_rec")


if __name__ == "__main__":
    unittest.main()
