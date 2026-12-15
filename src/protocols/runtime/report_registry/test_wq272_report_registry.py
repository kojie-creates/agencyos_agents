"""
Tests for WQ-272: Deterministic Compliance Report Reproducibility.

Covers:
  - ReportRecord schema (frozen, fields)
  - ReportRegistry: register, get, all, persistence, duplicate rejection
  - ReportRegistry: round-trip serialisation / deserialisation
  - ReportRegistry: missing file is treated as empty
  - ReportRegistry: malformed entries are skipped gracefully
  - ReportReproducer: missing report_id returns error result
  - ReportReproducer: regeneration failure returns error result
  - ReportReproducer: hash_matches=True when inputs reproduce same content
  - ReportReproducer: hash_matches=False when stored hash is tampered
  - compute_report_hash: deterministic for same report
  - compute_report_hash: strips report_id and generated_at
  - Full round-trip: generate → register → reproduce → verify
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

# Ensure repo root on path
REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from fastapi.testclient import TestClient

from src.protocols.runtime.report_registry.schema import ReportRecord
from src.protocols.runtime.report_registry.registry import ReportRegistry, _record_to_dict, _record_from_dict
from src.protocols.runtime.report_registry.reproducer import (
    ReportReproducer,
    ReproductionResult,
    compute_report_hash,
    _canonical_report_dict,
)
from src.protocols.runtime.determinism.hasher import ExecutionHasher


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_record(report_id: str | None = None, report_hash: str = "abc123") -> ReportRecord:
    return ReportRecord(
        report_id=report_id or str(uuid.uuid4()),
        generated_at=datetime(2026, 4, 12, 0, 0, 0, tzinfo=timezone.utc),
        query_params={
            "window_start_iso": "2026-01-01T00:00:00+00:00",
            "window_end_iso": "2026-04-01T00:00:00+00:00",
            "event_log_path": "runtime_state/wq236_event_log.jsonl",
        },
        event_log_snapshot_ref="sha256:deadbeef",
        rule_version_set=["GOV-R001@v2", "GOV-R006@v1"],
        report_hash=report_hash,
    )


def _tmp_registry_path(tmp_path: Path) -> Path:
    return tmp_path / "report_registry.json"


# ---------------------------------------------------------------------------
# 1. ReportRecord schema
# ---------------------------------------------------------------------------

def test_report_record_is_frozen():
    rec = _make_record()
    with pytest.raises((AttributeError, TypeError)):
        rec.report_id = "new-id"  # type: ignore[misc]


def test_report_record_fields():
    rid = str(uuid.uuid4())
    rec = _make_record(report_id=rid, report_hash="xyz")
    assert rec.report_id == rid
    assert rec.report_hash == "xyz"
    assert rec.rule_version_set == ["GOV-R001@v2", "GOV-R006@v1"]
    assert isinstance(rec.generated_at, datetime)
    assert isinstance(rec.query_params, dict)
    assert isinstance(rec.event_log_snapshot_ref, str)
    assert isinstance(rec.rule_version_set, list)


def test_report_record_empty_rule_version_set():
    rec = ReportRecord(
        report_id="r1",
        generated_at=datetime.now(timezone.utc),
        query_params={},
        event_log_snapshot_ref="",
        rule_version_set=[],
        report_hash="h",
    )
    assert rec.rule_version_set == []


# ---------------------------------------------------------------------------
# 2. Serialisation helpers
# ---------------------------------------------------------------------------

def test_record_to_dict_serialises_datetime_as_string():
    rec = _make_record()
    d = _record_to_dict(rec)
    assert isinstance(d["generated_at"], str)
    assert "2026" in d["generated_at"]


def test_record_round_trip_via_dict():
    rec = _make_record()
    d = _record_to_dict(rec)
    restored = _record_from_dict(d)
    assert restored.report_id == rec.report_id
    assert restored.report_hash == rec.report_hash
    assert restored.rule_version_set == rec.rule_version_set
    assert restored.generated_at == rec.generated_at


# ---------------------------------------------------------------------------
# 3. ReportRegistry — basic operations
# ---------------------------------------------------------------------------

def test_registry_register_and_get(tmp_path):
    registry = ReportRegistry(path=_tmp_registry_path(tmp_path))
    rec = _make_record()
    registry.register(rec)
    retrieved = registry.get(rec.report_id)
    assert retrieved is not None
    assert retrieved.report_id == rec.report_id


def test_registry_get_missing_returns_none(tmp_path):
    registry = ReportRegistry(path=_tmp_registry_path(tmp_path))
    assert registry.get("does-not-exist") is None


def test_registry_all_returns_all_records(tmp_path):
    registry = ReportRegistry(path=_tmp_registry_path(tmp_path))
    r1 = _make_record()
    r2 = _make_record()
    registry.register(r1)
    registry.register(r2)
    all_records = registry.all()
    assert len(all_records) == 2
    ids = {r.report_id for r in all_records}
    assert r1.report_id in ids
    assert r2.report_id in ids


def test_registry_len(tmp_path):
    registry = ReportRegistry(path=_tmp_registry_path(tmp_path))
    assert len(registry) == 0
    registry.register(_make_record())
    assert len(registry) == 1


def test_registry_duplicate_raises(tmp_path):
    registry = ReportRegistry(path=_tmp_registry_path(tmp_path))
    rec = _make_record(report_id="fixed-id")
    registry.register(rec)
    with pytest.raises(ValueError, match="already registered"):
        registry.register(rec)


# ---------------------------------------------------------------------------
# 4. ReportRegistry — persistence
# ---------------------------------------------------------------------------

def test_registry_persists_to_disk(tmp_path):
    path = _tmp_registry_path(tmp_path)
    rec = _make_record()
    registry = ReportRegistry(path=path)
    registry.register(rec)
    assert path.exists()
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert "records" in raw
    assert len(raw["records"]) == 1
    assert raw["records"][0]["report_id"] == rec.report_id


def test_registry_loads_from_existing_file(tmp_path):
    path = _tmp_registry_path(tmp_path)
    rec = _make_record()
    # Write via first instance
    reg1 = ReportRegistry(path=path)
    reg1.register(rec)
    # Read via second instance
    reg2 = ReportRegistry(path=path)
    assert reg2.get(rec.report_id) is not None


def test_registry_missing_file_is_empty(tmp_path):
    path = tmp_path / "nonexistent.json"
    registry = ReportRegistry(path=path)
    assert len(registry) == 0


def test_registry_malformed_entries_skipped(tmp_path):
    path = _tmp_registry_path(tmp_path)
    # Write a file with one good and one bad entry
    good = _record_to_dict(_make_record(report_id="good-id"))
    bad = {"broken": True}  # missing required fields
    path.write_text(
        json.dumps({"schema_version": "1.0", "records": [good, bad]}),
        encoding="utf-8",
    )
    registry = ReportRegistry(path=path)
    assert registry.get("good-id") is not None
    assert len(registry) == 1


# ---------------------------------------------------------------------------
# 5. compute_report_hash
# ---------------------------------------------------------------------------

def _make_mock_report(report_id: str = "r1", generated_at: str = "2026-01-01T00:00:00+00:00") -> MagicMock:
    """Build a minimal mock ComplianceReport whose to_dict() returns a stable dict."""
    report = MagicMock()
    report.to_dict.return_value = {
        "report_id": report_id,
        "generated_at": generated_at,
        "schema_version": "1.0",
        "summary_total_workflows": 10,
        "summary_allowed": 8,
        "summary_blocked": 2,
    }
    return report


def test_compute_report_hash_is_deterministic():
    hasher = ExecutionHasher()
    report = _make_mock_report()
    h1 = compute_report_hash(report, hasher)
    h2 = compute_report_hash(report, hasher)
    assert h1 == h2


def test_compute_report_hash_ignores_report_id_and_generated_at():
    hasher = ExecutionHasher()
    r1 = _make_mock_report(report_id="id-1", generated_at="2026-01-01T00:00:00+00:00")
    r2 = _make_mock_report(report_id="id-2", generated_at="2026-06-01T00:00:00+00:00")
    assert compute_report_hash(r1, hasher) == compute_report_hash(r2, hasher)


def test_compute_report_hash_differs_for_different_content():
    hasher = ExecutionHasher()
    r1 = _make_mock_report()
    r2 = _make_mock_report()
    r2.to_dict.return_value = dict(r2.to_dict(), summary_blocked=99)
    assert compute_report_hash(r1, hasher) != compute_report_hash(r2, hasher)


# ---------------------------------------------------------------------------
# 6. ReportReproducer — unit tests with mocked generate_compliance_report
# ---------------------------------------------------------------------------

def test_reproducer_missing_report_id(tmp_path):
    registry = ReportRegistry(path=_tmp_registry_path(tmp_path))
    reproducer = ReportReproducer(registry=registry)
    result = reproducer.reproduce("nonexistent-id")
    assert result.hash_matches is False
    assert result.error is not None
    assert "nonexistent-id" in result.error
    assert result.report is None


def test_reproducer_generation_failure(tmp_path):
    registry = ReportRegistry(path=_tmp_registry_path(tmp_path))
    rec = _make_record(report_id="fail-id", report_hash="stored_hash")
    registry.register(rec)

    reproducer = ReportReproducer(registry=registry)
    with patch(
        "runtime.report_registry.reproducer.generate_compliance_report",
        side_effect=ValueError("no events"),
    ):
        result = reproducer.reproduce("fail-id")

    assert result.hash_matches is False
    assert result.stored_hash == "stored_hash"
    assert result.reproduced_hash == ""
    assert result.error is not None
    assert "no events" in result.error
    assert result.report is None


def test_reproducer_hash_mismatch(tmp_path):
    registry = ReportRegistry(path=_tmp_registry_path(tmp_path))
    rec = _make_record(report_id="mismatch-id", report_hash="wrong_hash")
    registry.register(rec)

    mock_report = _make_mock_report()
    hasher = ExecutionHasher()
    real_hash = compute_report_hash(mock_report, hasher)

    reproducer = ReportReproducer(registry=registry, hasher=hasher)
    with patch(
        "runtime.report_registry.reproducer.generate_compliance_report",
        return_value=mock_report,
    ):
        result = reproducer.reproduce("mismatch-id")

    assert result.hash_matches is False
    assert result.stored_hash == "wrong_hash"
    assert result.reproduced_hash == real_hash
    assert result.error is None


def test_reproducer_hash_matches(tmp_path):
    registry = ReportRegistry(path=_tmp_registry_path(tmp_path))
    mock_report = _make_mock_report()
    hasher = ExecutionHasher()
    real_hash = compute_report_hash(mock_report, hasher)

    rec = _make_record(report_id="match-id", report_hash=real_hash)
    registry.register(rec)

    reproducer = ReportReproducer(registry=registry, hasher=hasher)
    with patch(
        "runtime.report_registry.reproducer.generate_compliance_report",
        return_value=mock_report,
    ):
        result = reproducer.reproduce("match-id")

    assert result.hash_matches is True
    assert result.stored_hash == real_hash
    assert result.reproduced_hash == real_hash
    assert result.error is None
    assert result.report is mock_report


# ---------------------------------------------------------------------------
# 7. HTTP endpoint — GET /api/reports/{report_id}/reproduce (WQ-272)
# ---------------------------------------------------------------------------

_API_TOKEN = "test-token-wq272"


def _make_client() -> TestClient:
    """Return a TestClient with a valid API token configured."""
    import tools.mcp.server.main as _main  # noqa: PLC0415
    _main._INNERLIGHT_API_TOKEN = _API_TOKEN
    from tools.mcp.server.main import app
    return TestClient(app, raise_server_exceptions=False)


def _auth_headers() -> dict:
    return {"Authorization": f"Bearer {_API_TOKEN}"}


def test_endpoint_reproduce_200_hash_matches(tmp_path):
    """200 — report found and hash matches after regeneration."""
    mock_report = _make_mock_report()
    hasher = ExecutionHasher()
    real_hash = compute_report_hash(mock_report, hasher)

    import tools.mcp.server.main as _main
    _main._INNERLIGHT_API_TOKEN = _API_TOKEN

    rid = str(uuid.uuid4())
    rec = _make_record(report_id=rid, report_hash=real_hash)

    reproducer = ReportReproducer(
        registry=_main._REPORT_REGISTRY,
        hasher=hasher,
    )
    _main._REPORT_REGISTRY.register(rec)

    client = _make_client()
    try:
        with patch(
            "runtime.report_registry.reproducer.generate_compliance_report",
            return_value=mock_report,
        ):
            resp = client.get(
                f"/api/reports/{rid}/reproduce",
                headers=_auth_headers(),
            )
        assert resp.status_code == 200
        body = resp.json()
        assert body["hash_matches"] is True
        assert body["stored_hash"] == real_hash
        assert body["reproduced_hash"] == real_hash
        assert body["report_id"] == rid
    finally:
        # Clean up: remove entry so it doesn't bleed into other tests
        _main._REPORT_REGISTRY._records.pop(rid, None)


def test_endpoint_reproduce_409_hash_mismatch(tmp_path):
    """409 — report found but regenerated hash does not match stored hash."""
    mock_report = _make_mock_report()
    hasher = ExecutionHasher()
    real_hash = compute_report_hash(mock_report, hasher)

    import tools.mcp.server.main as _main
    _main._INNERLIGHT_API_TOKEN = _API_TOKEN

    rid = str(uuid.uuid4())
    # Store a deliberately wrong hash so a mismatch is guaranteed
    rec = _make_record(report_id=rid, report_hash="tampered-hash-value")
    _main._REPORT_REGISTRY.register(rec)

    client = _make_client()
    try:
        with patch(
            "runtime.report_registry.reproducer.generate_compliance_report",
            return_value=mock_report,
        ):
            resp = client.get(
                f"/api/reports/{rid}/reproduce",
                headers=_auth_headers(),
            )
        assert resp.status_code == 409
        body = resp.json()
        # FastAPI wraps the detail dict under "detail"
        detail = body.get("detail", body)
        assert detail["hash_matches"] is False
        assert detail["stored_hash"] == "tampered-hash-value"
        assert detail["reproduced_hash"] == real_hash
    finally:
        _main._REPORT_REGISTRY._records.pop(rid, None)


def test_endpoint_reproduce_404_unknown_report_id():
    """404 — report_id not present in the registry."""
    import tools.mcp.server.main as _main
    _main._INNERLIGHT_API_TOKEN = _API_TOKEN

    client = _make_client()
    unknown_id = "does-not-exist-" + str(uuid.uuid4())
    resp = client.get(
        f"/api/reports/{unknown_id}/reproduce",
        headers=_auth_headers(),
    )
    assert resp.status_code == 404


def test_endpoint_reproduce_401_no_auth():
    """401 — request without Authorization header is rejected."""
    import tools.mcp.server.main as _main
    _main._INNERLIGHT_API_TOKEN = _API_TOKEN

    client = _make_client()
    resp = client.get("/api/reports/any-id/reproduce")
    assert resp.status_code == 401
