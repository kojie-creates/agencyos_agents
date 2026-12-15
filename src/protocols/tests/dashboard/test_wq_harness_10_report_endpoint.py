"""WQ-HARNESS-10 — /api/discovery/harness-report endpoint + locator tests."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import dashboard.server as ds
from src.protocols.runtime.discovery.harness.internal_run import find_latest_harness_report


class _FakeHeaders(dict):
    def get(self, name, default=None):
        for k, v in self.items():
            if k.lower() == name.lower():
                return v
        return default


class _FakeHandler:
    def __init__(self, session=object()):
        self.headers = _FakeHeaders()
        self._session = session
        self._sent_status: Optional[int] = None
        self._json_payload: Optional[dict] = None

    def send_response(self, status):
        self._sent_status = status

    def send_header(self, k, v):
        pass

    def end_headers(self):
        pass

    def _cors(self):
        pass

    def _authenticate_session(self):
        return self._session

    def _serve_json(self, payload):
        self._sent_status = 200
        self._json_payload = payload


_FakeHandler._handle_discovery_harness_report = (
    ds.Handler._handle_discovery_harness_report  # type: ignore[attr-defined]
)


# -- locator --

def test_locator_returns_none_when_absent(tmp_path):
    assert find_latest_harness_report(tmp_path) is None


def test_locator_returns_report_when_present(tmp_path):
    (tmp_path / "report.json").write_text(
        json.dumps({"schema_version": "shadow_discovery_report.v2"}),
        encoding="utf-8",
    )
    report = find_latest_harness_report(tmp_path)
    assert report["schema_version"] == "shadow_discovery_report.v2"


# -- endpoint --

def test_endpoint_unauthenticated_401():
    h = _FakeHandler(session=None)
    h._handle_discovery_harness_report()
    assert h._sent_status == 401


def test_endpoint_204_when_no_report(tmp_path, monkeypatch):
    monkeypatch.setattr(ds, "_HARNESS_REPORT_DIR", str(tmp_path))
    h = _FakeHandler()
    h._handle_discovery_harness_report()
    assert h._sent_status == 204
    assert h._json_payload is None


def test_endpoint_serves_persisted_v2_report(tmp_path, monkeypatch):
    (tmp_path / "report.json").write_text(
        json.dumps({
            "schema_version": "shadow_discovery_report.v2",
            "verification_summary": {"confirmed": 3, "refuted_dropped": 1, "unconfirmed": 0},
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(ds, "_HARNESS_REPORT_DIR", str(tmp_path))
    h = _FakeHandler()
    h._handle_discovery_harness_report()
    assert h._sent_status == 200
    assert h._json_payload["schema_version"] == "shadow_discovery_report.v2"
    assert h._json_payload["verification_summary"]["confirmed"] == 3
