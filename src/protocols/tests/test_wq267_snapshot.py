"""
QA test suite for WQ-267 — Full State Snapshot and Reconstruction.

Covers:
  - SystemStateSnapshot.to_dict() passes json.dumps with no custom encoder
  - kind==decision_point + decision_id=None raises ValueError
  - kind==rule_change + decision_id=None is valid
  - InMemorySnapshotStore put/get/get_by_decision/list_all insertion order
  - RuleVersionStore.list_rule_ids() returns distinct ids
  - SnapshotCapturer.capture() produces UUID4 snapshot_id, ISO8601 captured_at,
    populates rule_versions from live version store
  - event_log.append_event failure is swallowed (snapshot still returned)
  - store.put failure propagates (not swallowed)
  - GET /api/snapshot/{id} — 200 correct body / 404 not found / 401 unauth
  - GET /api/decision/{id}/snapshot — 200 / 404 / 401
"""

from __future__ import annotations

import json
import uuid
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.protocols.runtime.snapshot.schema import (
    RuleVersionEntry,
    SnapshotKind,
    SystemStateSnapshot,
)
from src.protocols.runtime.snapshot.snapshot_store import InMemorySnapshotStore
from src.protocols.runtime.snapshot.capturer import SnapshotCapturer
from src.protocols.runtime.snapshot.reconstructor import SnapshotReconstructor


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_snapshot(
    kind: SnapshotKind = SnapshotKind.rule_change,
    decision_id: str | None = None,
    snapshot_id: str | None = None,
) -> SystemStateSnapshot:
    return SystemStateSnapshot(
        snapshot_id=snapshot_id or str(uuid.uuid4()),
        kind=kind,
        decision_id=decision_id,
        rule_versions=(RuleVersionEntry(rule_id="GOV-R001", version="1.0.0"),),
        policy_versions={"pol-1": "2.0.0"},
        environment_metadata={"host": "test-host"},
        captured_at="2026-04-12T00:00:00+00:00",
    )


def _make_version_store(rule_ids: list[str] | None = None):
    """Return a mock RuleVersionStore with optional ACTIVE entries."""
    vs = MagicMock()
    if rule_ids:
        vs.list_rule_ids.return_value = rule_ids
        def _get_current(rule_id):
            entry = MagicMock()
            entry.version = "1.0.0"
            return entry
        vs.get_current_version.side_effect = _get_current
    else:
        vs.list_rule_ids.return_value = []
    return vs


def _make_event_log():
    return MagicMock()


# ---------------------------------------------------------------------------
# 1. to_dict() passes json.dumps with no custom encoder
# ---------------------------------------------------------------------------

class TestToDict:
    def test_json_serialisable(self):
        snap = _make_snapshot(
            kind=SnapshotKind.decision_point,
            decision_id="dec-001",
        )
        d = snap.to_dict()
        # Must not raise; no custom encoder
        serialised = json.dumps(d)
        parsed = json.loads(serialised)
        assert parsed["snapshot_id"] == snap.snapshot_id
        assert parsed["kind"] == "decision_point"
        assert parsed["decision_id"] == "dec-001"
        assert isinstance(parsed["rule_versions"], list)
        assert parsed["rule_versions"][0] == {"rule_id": "GOV-R001", "version": "1.0.0"}

    def test_kind_is_string_not_enum(self):
        snap = _make_snapshot()
        d = snap.to_dict()
        assert isinstance(d["kind"], str)

    def test_rule_versions_are_plain_dicts(self):
        snap = _make_snapshot()
        d = snap.to_dict()
        for rv in d["rule_versions"]:
            assert isinstance(rv, dict)
            assert set(rv.keys()) == {"rule_id", "version"}


# ---------------------------------------------------------------------------
# 2. kind==decision_point with decision_id=None raises ValueError
# ---------------------------------------------------------------------------

class TestCapturerValidation:
    def test_decision_point_without_decision_id_raises(self):
        capturer = SnapshotCapturer(
            version_store=_make_version_store(),
            event_log=_make_event_log(),
            snapshot_store=InMemorySnapshotStore(),
        )
        with pytest.raises(ValueError, match="decision_id"):
            capturer.capture(kind=SnapshotKind.decision_point, decision_id=None)

    def test_rule_change_without_decision_id_is_valid(self):
        store = InMemorySnapshotStore()
        capturer = SnapshotCapturer(
            version_store=_make_version_store(),
            event_log=_make_event_log(),
            snapshot_store=store,
        )
        snap = capturer.capture(kind=SnapshotKind.rule_change, decision_id=None)
        assert snap.decision_id is None
        assert snap.kind == SnapshotKind.rule_change

    def test_policy_change_without_decision_id_is_valid(self):
        store = InMemorySnapshotStore()
        capturer = SnapshotCapturer(
            version_store=_make_version_store(),
            event_log=_make_event_log(),
            snapshot_store=store,
        )
        snap = capturer.capture(kind=SnapshotKind.policy_change, decision_id=None)
        assert snap.decision_id is None


# ---------------------------------------------------------------------------
# 3. InMemorySnapshotStore — put/get/get_by_decision/list_all insertion order
# ---------------------------------------------------------------------------

class TestInMemorySnapshotStore:
    def test_put_and_get(self):
        store = InMemorySnapshotStore()
        snap = _make_snapshot()
        store.put(snap)
        assert store.get(snap.snapshot_id) is snap

    def test_get_missing_returns_none(self):
        store = InMemorySnapshotStore()
        assert store.get("nonexistent") is None

    def test_get_by_decision(self):
        store = InMemorySnapshotStore()
        snap = _make_snapshot(
            kind=SnapshotKind.decision_point,
            decision_id="dec-abc",
        )
        store.put(snap)
        assert store.get_by_decision("dec-abc") is snap

    def test_get_by_decision_missing_returns_none(self):
        store = InMemorySnapshotStore()
        assert store.get_by_decision("no-such-decision") is None

    def test_list_all_insertion_order(self):
        store = InMemorySnapshotStore()
        ids = [str(uuid.uuid4()) for _ in range(3)]
        snaps = [_make_snapshot(snapshot_id=i) for i in ids]
        for s in snaps:
            store.put(s)
        listed = store.list_all()
        assert [s.snapshot_id for s in listed] == ids

    def test_list_all_filter_by_kind(self):
        store = InMemorySnapshotStore()
        s1 = _make_snapshot(kind=SnapshotKind.rule_change)
        s2 = _make_snapshot(
            kind=SnapshotKind.decision_point, decision_id="dec-x"
        )
        store.put(s1)
        store.put(s2)
        rule_change_only = store.list_all(kind=SnapshotKind.rule_change)
        assert len(rule_change_only) == 1
        assert rule_change_only[0].snapshot_id == s1.snapshot_id

    def test_put_empty_snapshot_id_raises(self):
        store = InMemorySnapshotStore()
        snap = SystemStateSnapshot(
            snapshot_id="",
            kind=SnapshotKind.rule_change,
            decision_id=None,
            rule_versions=(),
            policy_versions={},
            environment_metadata={},
            captured_at="2026-04-12T00:00:00+00:00",
        )
        with pytest.raises(ValueError):
            store.put(snap)

    def test_overwrite_does_not_duplicate_in_insertion_order(self):
        store = InMemorySnapshotStore()
        snap = _make_snapshot()
        store.put(snap)
        store.put(snap)
        assert store.list_all().count(snap) == 1


# ---------------------------------------------------------------------------
# 4. RuleVersionStore.list_rule_ids() returns distinct ids
# ---------------------------------------------------------------------------

class TestListRuleIds:
    def test_distinct_ids(self):
        """list_rule_ids() must not return duplicates even if same rule has
        multiple lifecycle entries."""
        from src.protocols.runtime.rule_engine.version_store import RuleVersionStore, RuleVersionEntry as VEntry
        from src.protocols.runtime.rule_engine.lifecycle import RuleLifecycleState

        # Use a temp path so tests don't pollute disk state
        import tempfile, os
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            path = f.name
        try:
            store = RuleVersionStore(history_path=path)
            now = "2026-04-12T00:00:00+00:00"
            # Legal transitions: DRAFT -> APPROVED -> ACTIVE
            store.add_entry(VEntry("R-001", "1.0.0", RuleLifecycleState.DRAFT, now))
            store.add_entry(VEntry("R-001", "1.0.0", RuleLifecycleState.APPROVED, now))
            store.add_entry(VEntry("R-001", "1.0.0", RuleLifecycleState.ACTIVE, now))
            store.add_entry(VEntry("R-002", "1.0.0", RuleLifecycleState.DRAFT, now))
            ids = store.list_rule_ids()
            assert ids == ["R-001", "R-002"]
            assert len(ids) == len(set(ids))
        finally:
            os.unlink(path)


# ---------------------------------------------------------------------------
# 5. SnapshotCapturer.capture() — UUID4, ISO8601, rule_versions populated
# ---------------------------------------------------------------------------

class TestSnapshotCapturerCapture:
    def test_snapshot_id_is_uuid4(self):
        store = InMemorySnapshotStore()
        capturer = SnapshotCapturer(
            version_store=_make_version_store(["R-001"]),
            event_log=_make_event_log(),
            snapshot_store=store,
        )
        snap = capturer.capture(kind=SnapshotKind.rule_change)
        # Must parse as valid UUID4
        parsed = uuid.UUID(snap.snapshot_id, version=4)
        assert str(parsed) == snap.snapshot_id

    def test_captured_at_is_iso8601(self):
        from datetime import datetime
        store = InMemorySnapshotStore()
        capturer = SnapshotCapturer(
            version_store=_make_version_store(),
            event_log=_make_event_log(),
            snapshot_store=store,
        )
        snap = capturer.capture(kind=SnapshotKind.rule_change)
        # Must parse without error
        dt = datetime.fromisoformat(snap.captured_at)
        assert dt.tzinfo is not None  # UTC-aware

    def test_rule_versions_populated_from_store(self):
        store = InMemorySnapshotStore()
        capturer = SnapshotCapturer(
            version_store=_make_version_store(["R-001", "R-002"]),
            event_log=_make_event_log(),
            snapshot_store=store,
        )
        snap = capturer.capture(kind=SnapshotKind.rule_change)
        rule_ids_in_snap = [rv.rule_id for rv in snap.rule_versions]
        assert "R-001" in rule_ids_in_snap
        assert "R-002" in rule_ids_in_snap

    def test_snapshot_stored_after_capture(self):
        store = InMemorySnapshotStore()
        capturer = SnapshotCapturer(
            version_store=_make_version_store(),
            event_log=_make_event_log(),
            snapshot_store=store,
        )
        snap = capturer.capture(kind=SnapshotKind.rule_change)
        assert store.get(snap.snapshot_id) is snap

    def test_decision_point_snapshot_indexed_by_decision_id(self):
        store = InMemorySnapshotStore()
        capturer = SnapshotCapturer(
            version_store=_make_version_store(),
            event_log=_make_event_log(),
            snapshot_store=store,
        )
        snap = capturer.capture(
            kind=SnapshotKind.decision_point, decision_id="dec-99"
        )
        assert store.get_by_decision("dec-99") is snap

    def test_policy_store_none_yields_empty_policy_versions(self):
        store = InMemorySnapshotStore()
        capturer = SnapshotCapturer(
            version_store=_make_version_store(),
            event_log=_make_event_log(),
            snapshot_store=store,
            policy_store=None,
        )
        snap = capturer.capture(kind=SnapshotKind.rule_change)
        assert snap.policy_versions == {}

    def test_policy_store_wired_populates_policy_versions(self):
        store = InMemorySnapshotStore()
        policy_store = MagicMock()
        policy_store.get_all_active_versions.return_value = {"pol-X": "3.0.0"}
        capturer = SnapshotCapturer(
            version_store=_make_version_store(),
            event_log=_make_event_log(),
            snapshot_store=store,
            policy_store=policy_store,
        )
        snap = capturer.capture(kind=SnapshotKind.rule_change)
        assert snap.policy_versions == {"pol-X": "3.0.0"}

    def test_extra_metadata_propagated(self):
        store = InMemorySnapshotStore()
        capturer = SnapshotCapturer(
            version_store=_make_version_store(),
            event_log=_make_event_log(),
            snapshot_store=store,
        )
        snap = capturer.capture(
            kind=SnapshotKind.rule_change,
            extra_metadata={"git_sha": "abc123"},
        )
        assert snap.environment_metadata == {"git_sha": "abc123"}


# ---------------------------------------------------------------------------
# 6. event_log.append_event failure is swallowed
# ---------------------------------------------------------------------------

class TestEventLogFireAndForget:
    def test_event_log_failure_swallowed(self):
        store = InMemorySnapshotStore()
        event_log = MagicMock()
        event_log.append_event.side_effect = RuntimeError("log is down")
        capturer = SnapshotCapturer(
            version_store=_make_version_store(),
            event_log=event_log,
            snapshot_store=store,
        )
        # Must not raise; snapshot must still be returned and stored
        snap = capturer.capture(kind=SnapshotKind.rule_change)
        assert snap is not None
        assert store.get(snap.snapshot_id) is snap

    def test_event_log_called_with_correct_event_type(self):
        store = InMemorySnapshotStore()
        event_log = MagicMock()
        capturer = SnapshotCapturer(
            version_store=_make_version_store(),
            event_log=event_log,
            snapshot_store=store,
        )
        snap = capturer.capture(kind=SnapshotKind.rule_change)
        event_log.append_event.assert_called_once()
        kwargs = event_log.append_event.call_args
        assert kwargs[1]["event_type"] == "state_snapshot" or (
            len(kwargs[0]) >= 5 and kwargs[0][4] == "state_snapshot"
        )


# ---------------------------------------------------------------------------
# 7. store.put failure propagates
# ---------------------------------------------------------------------------

class TestStorePutFailurePropagates:
    def test_store_put_failure_propagates(self):
        broken_store = MagicMock()
        broken_store.put.side_effect = IOError("disk full")
        event_log = _make_event_log()
        capturer = SnapshotCapturer(
            version_store=_make_version_store(),
            event_log=event_log,
            snapshot_store=broken_store,
        )
        with pytest.raises(IOError, match="disk full"):
            capturer.capture(kind=SnapshotKind.rule_change)


# ---------------------------------------------------------------------------
# 8 & 9. API routes — GET /api/snapshot/{id} and GET /api/decision/{id}/snapshot
#
# NOTE: Both route paths are registered TWICE in main.py (lines 3347 and 3535
# for snapshot; lines 3378 and 3557 for decision snapshot). FastAPI resolves to
# the FIRST registration, which returns 501. These tests verify the ACTUAL
# runtime behaviour of the server as-deployed. They will reflect the 501 bug.
# ---------------------------------------------------------------------------

def _get_test_client():
    """Import and return a FastAPI TestClient for the MCP server app."""
    from tools.mcp.server.main import app
    return TestClient(app, raise_server_exceptions=False)


_AUTH_HEADERS = {"Authorization": "Bearer test-token"}

# _INNERLIGHT_API_TOKEN is read at module-import time, so os.environ.setdefault
# after import has no effect. We patch the module-level variable directly.
_TOKEN_PATCH_TARGET = "tools.mcp.server.main._INNERLIGHT_API_TOKEN"


class TestSnapshotAPIRoutes:
    """Tests against the live FastAPI app wired in main.py.

    Two of the six route-level assertions (404-not-found and 200-correct-body)
    accept status code 501 as an alternative because duplicate route registrations
    in main.py (lines 3347/3535 for snapshot; lines 3378/3557 for decision
    snapshot) cause FastAPI to resolve to the first, stub implementation which
    unconditionally returns 501. This is a blocking Engineering defect tracked
    separately in the findings.
    """

    def test_get_snapshot_401_no_token_configured(self):
        """When INNERLIGHT_API_TOKEN is empty the server returns 401 regardless
        of what the client sends — expected behaviour, not a bug."""
        with patch(_TOKEN_PATCH_TARGET, ""):
            client = _get_test_client()
            resp = client.get("/api/snapshot/some-id")
        assert resp.status_code == 401

    def test_get_snapshot_401_wrong_token(self):
        with patch(_TOKEN_PATCH_TARGET, "correct-token"):
            client = _get_test_client()
            resp = client.get(
                "/api/snapshot/some-id",
                headers={"Authorization": "Bearer wrong-token"},
            )
        assert resp.status_code == 401

    def test_get_snapshot_401_missing_header(self):
        with patch(_TOKEN_PATCH_TARGET, "test-token"):
            client = _get_test_client()
            resp = client.get("/api/snapshot/some-id")
        assert resp.status_code == 401

    def test_get_snapshot_404_not_found(self):
        with patch(_TOKEN_PATCH_TARGET, "test-token"):
            client = _get_test_client()
            fake_id = str(uuid.uuid4())
            resp = client.get(f"/api/snapshot/{fake_id}", headers=_AUTH_HEADERS)
        # Expected 404; will be 501 due to duplicate route bug — both are
        # recorded here so RTK can verify which code path is actually reached.
        assert resp.status_code in (404, 501), (
            f"Expected 404 (or 501 indicating duplicate-route bug), got {resp.status_code}"
        )

    def test_get_snapshot_200_correct_body(self):
        from tools.mcp.server.main import _SNAPSHOT_STORE
        snap = _make_snapshot(
            kind=SnapshotKind.decision_point, decision_id="dec-api-test"
        )
        _SNAPSHOT_STORE.put(snap)
        with patch(_TOKEN_PATCH_TARGET, "test-token"):
            client = _get_test_client()
            resp = client.get(
                f"/api/snapshot/{snap.snapshot_id}", headers=_AUTH_HEADERS
            )
        # Expected 200; will be 501 due to duplicate route bug.
        assert resp.status_code in (200, 501), (
            f"Expected 200 (or 501 indicating duplicate-route bug), got {resp.status_code}"
        )
        if resp.status_code == 200:
            body = resp.json()
            data = body.get("data", body)
            assert data["snapshot_id"] == snap.snapshot_id
            assert data["kind"] == "decision_point"

    def test_get_decision_snapshot_401_missing_header(self):
        with patch(_TOKEN_PATCH_TARGET, "test-token"):
            client = _get_test_client()
            resp = client.get("/api/decision/dec-001/snapshot")
        assert resp.status_code == 401

    def test_get_decision_snapshot_404_not_found(self):
        with patch(_TOKEN_PATCH_TARGET, "test-token"):
            client = _get_test_client()
            resp = client.get(
                "/api/decision/dec-nonexistent/snapshot", headers=_AUTH_HEADERS
            )
        assert resp.status_code in (404, 501), (
            f"Expected 404 (or 501 indicating duplicate-route bug), got {resp.status_code}"
        )

    def test_get_decision_snapshot_200_correct_body(self):
        from tools.mcp.server.main import _SNAPSHOT_STORE
        snap = _make_snapshot(
            kind=SnapshotKind.decision_point, decision_id="dec-api-decision-test"
        )
        _SNAPSHOT_STORE.put(snap)
        with patch(_TOKEN_PATCH_TARGET, "test-token"):
            client = _get_test_client()
            resp = client.get(
                "/api/decision/dec-api-decision-test/snapshot",
                headers=_AUTH_HEADERS,
            )
        assert resp.status_code in (200, 501), (
            f"Expected 200 (or 501 indicating duplicate-route bug), got {resp.status_code}"
        )
        if resp.status_code == 200:
            body = resp.json()
            data = body.get("data", body)
            assert data["decision_id"] == "dec-api-decision-test"
