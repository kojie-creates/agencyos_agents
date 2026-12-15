"""WQ-UNI-3558 REQ-3558-010 (rev1) — audit bundle manifest demo_mode stamp.

Unit tests on export_audit_bundle with a stub AuditorAccessLayer (no server,
no network) plus the hash-safety proof: manifest.json is excluded from its
own bundle_content_hash. Endpoint test covers the tools/mcp/server/main.py
caller flag via FastAPI TestClient with a minted export-scoped key.
"""
from __future__ import annotations

import dataclasses
import io
import json
import sys
import zipfile
from pathlib import Path

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from src.protocols.runtime.audit.auditor import AuditorQueryFilter  # noqa: E402
from src.protocols.runtime.audit.bundle_export import (  # noqa: E402
    AuditBundleManifest,
    build_bundle_content_hash,
    export_audit_bundle,
)


class _StubAccessLayer:
    """Empty-store stub exposing the read methods export_audit_bundle uses."""

    def list_artifacts(self, **kwargs):
        return []

    def list_accountabilities(self, **kwargs):
        return []

    def get_access_log(self, **kwargs):
        return []

    def list_snapshots(self, **kwargs):
        return []

    def list_change_proposals(self, **kwargs):
        return []

    def list_change_approvals(self, **kwargs):
        return []

    def list_versioned_changes(self, **kwargs):
        return []

    def list_events(self, **kwargs):
        return []


def _export(tmp_path: Path, **kwargs):
    return export_audit_bundle(
        access_layer=_StubAccessLayer(),
        query=AuditorQueryFilter(org_id="org-test"),
        output_dir=tmp_path,
        **kwargs,
    )


@pytest.mark.parametrize("flag", [True, False])
def test_manifest_json_carries_demo_mode(tmp_path, flag):
    bundle_dir, manifest = _export(tmp_path, demo_mode=flag)
    written = json.loads((bundle_dir / "manifest.json").read_text(encoding="utf-8"))
    assert written["demo_mode"] is flag
    assert manifest.demo_mode is flag


def test_demo_mode_defaults_to_false(tmp_path):
    bundle_dir, manifest = _export(tmp_path)
    written = json.loads((bundle_dir / "manifest.json").read_text(encoding="utf-8"))
    assert written["demo_mode"] is False
    assert manifest.demo_mode is False


def test_dataclass_field_present_with_false_default():
    fields = {f.name: f for f in dataclasses.fields(AuditBundleManifest)}
    assert "demo_mode" in fields
    assert fields["demo_mode"].default is False


def test_manifest_object_matches_written_dict(tmp_path):
    bundle_dir, manifest = _export(tmp_path, demo_mode=True)
    written = json.loads((bundle_dir / "manifest.json").read_text(encoding="utf-8"))
    assert dataclasses.asdict(manifest) == written


def test_hash_safety_manifest_excluded_from_own_hash(tmp_path):
    """Delete manifest.json, recompute the content hash over the remainder,
    and it must equal the recorded bundle_content_hash."""
    bundle_dir, manifest = _export(tmp_path, demo_mode=True)
    recorded = manifest.bundle_content_hash
    (bundle_dir / "manifest.json").unlink()
    assert build_bundle_content_hash(bundle_dir) == recorded


# ---------------------------------------------------------------------------
# Endpoint: POST /api/audit/export-bundle stamps the :8000 process view
# ---------------------------------------------------------------------------

@pytest.fixture
def mcp_client(tmp_path, monkeypatch):
    import monitor.org as _org
    monkeypatch.setattr(_org, "_ORGS_PATH", str(tmp_path / "orgs.json"))
    monkeypatch.delenv("INNERLIGHT_API_TOKEN", raising=False)
    import tools.mcp.server.main as main
    from fastapi.testclient import TestClient
    return main, TestClient(main.app)


def _mint_export_key():
    from monitor.org import create_org, mint_api_key
    org, _legacy = create_org("wq3558-audit")
    _rec, raw = mint_api_key(org.org_id, label="wq3558-export", scopes=["export"])
    return raw


@pytest.mark.parametrize("flag", [True, False])
def test_export_bundle_endpoint_stamps_process_demo_mode(mcp_client, monkeypatch, flag):
    main, client = mcp_client
    monkeypatch.setattr(main, "_DEMO_MODE", flag)
    raw_key = _mint_export_key()
    r = client.post("/api/audit/export-bundle", headers={"X-API-Key": raw_key})
    assert r.status_code == 200, r.text
    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        manifest = json.loads(zf.read("manifest.json"))
    assert manifest["demo_mode"] is flag


def test_module_flag_matches_seed_data_parse_expression():
    """Guard against parse drift between the :7070 and :8000 processes."""
    main_src = (_PROJECT_ROOT / "tools" / "mcp" / "server" / "main.py").read_text(
        encoding="utf-8"
    )
    seed_src = (_PROJECT_ROOT / "dashboard" / "seed_data.py").read_text(
        encoding="utf-8"
    )
    expr = 'os.environ.get("DEMO_MODE", "0") in ("1", "true", "yes")'
    assert expr in main_src
    assert expr in seed_src
