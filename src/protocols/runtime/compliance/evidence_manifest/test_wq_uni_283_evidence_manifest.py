"""Tests for WQ-UNI-283 — Evidence Manifest Endpoint.

Coverage target: 100% line + branch.
"""
from __future__ import annotations

import hashlib
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from fastapi.testclient import TestClient

# ---------------------------------------------------------------------------
# Imports under test
# ---------------------------------------------------------------------------
from src.protocols.runtime.compliance.evidence_manifest.frameworks import (
    FRAMEWORK_REGISTRY,
    FrameworkRequirement,
)
from src.protocols.runtime.compliance.evidence_manifest.manifest import (
    ArtifactRecord,
    EvidenceManifest,
    ManifestEngine,
    RequirementEvidence,
    _artifact_is_stale,
    _match_artifacts,
    _parse_timestamp,
)
from src.protocols.runtime.compliance.evidence_manifest import collector as _collector
from src.protocols.runtime.compliance.evidence_manifest import api as _api_module
from src.protocols.runtime.compliance.evidence_manifest.api import app


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fresh_artifact(kind: str = "audit", days_old: int = 0) -> dict:
    ts = (datetime.now(timezone.utc) - timedelta(days=days_old)).isoformat()
    return {
        "path": f"/fake/{kind}.txt",
        "sha256": "abc123",
        "timestamp": ts,
        "owner": "tester",
        "kind": kind,
        "source": "runtime_state",
    }


# ---------------------------------------------------------------------------
# FrameworkRequirement
# ---------------------------------------------------------------------------

class TestFrameworkRequirement:
    def test_fields_frozen(self):
        req = FrameworkRequirement(
            req_id="T1", title="Test", artifact_kinds=("audit",)
        )
        with pytest.raises((AttributeError, TypeError)):
            req.req_id = "X"  # type: ignore[misc]

    def test_default_staleness_days(self):
        req = FrameworkRequirement(req_id="T1", title="T", artifact_kinds=())
        assert req.staleness_days == 90


# ---------------------------------------------------------------------------
# FRAMEWORK_REGISTRY
# ---------------------------------------------------------------------------

class TestFrameworkRegistry:
    def test_all_five_frameworks_present(self):
        expected = {"SOC2_TSC", "EU_AI_ACT_ART12", "EU_AI_ACT_ART14", "HIPAA", "LGPD"}
        assert expected.issubset(set(FRAMEWORK_REGISTRY.keys()))

    def test_each_framework_has_requirements(self):
        for fid, reqs in FRAMEWORK_REGISTRY.items():
            assert len(reqs) > 0, f"{fid} has no requirements"

    def test_all_requirement_kinds_are_strings(self):
        for fid, reqs in FRAMEWORK_REGISTRY.items():
            for req in reqs:
                for k in req.artifact_kinds:
                    assert isinstance(k, str)


# ---------------------------------------------------------------------------
# ArtifactRecord
# ---------------------------------------------------------------------------

class TestArtifactRecord:
    def test_as_dict_contains_required_keys(self):
        rec = ArtifactRecord(
            path="/a/b", sha256="abc", timestamp="2026-01-01T00:00:00+00:00",
            owner="u", kind="audit", source="notes", stale=False,
        )
        d = rec.as_dict()
        for key in ("path", "sha256", "timestamp", "owner", "kind", "source", "stale"):
            assert key in d

    def test_stale_flag_reflected_in_dict(self):
        rec = ArtifactRecord(
            path="/x", sha256="def", timestamp="2020-01-01T00:00:00+00:00",
            owner="u", kind="audit", source="notes", stale=True,
        )
        assert rec.as_dict()["stale"] is True


# ---------------------------------------------------------------------------
# RequirementEvidence
# ---------------------------------------------------------------------------

class TestRequirementEvidence:
    def test_as_dict_structure(self):
        ev = RequirementEvidence(req_id="CC6.1", title="Access", status="missing")
        d = ev.as_dict()
        assert d["req_id"] == "CC6.1"
        assert d["status"] == "missing"
        assert d["artifacts"] == []

    def test_artifacts_serialised(self):
        rec = ArtifactRecord(
            path="/p", sha256="h", timestamp="2026-01-01T00:00:00+00:00",
            owner="o", kind="audit", source="notes",
        )
        ev = RequirementEvidence(req_id="R1", title="T", status="satisfied", artifacts=[rec])
        d = ev.as_dict()
        assert len(d["artifacts"]) == 1


# ---------------------------------------------------------------------------
# EvidenceManifest
# ---------------------------------------------------------------------------

class TestEvidenceManifest:
    def _make_manifest(self):
        reqs = [
            RequirementEvidence("R1", "T1", "satisfied"),
            RequirementEvidence("R2", "T2", "missing"),
            RequirementEvidence("R3", "T3", "stale"),
        ]
        return EvidenceManifest(
            framework_id="TEST",
            generated_at="2026-01-01T00:00:00+00:00",
            requirements=reqs,
        )

    def test_counts(self):
        m = self._make_manifest()
        assert m.satisfied_count == 1
        assert m.missing_count == 1
        assert m.stale_count == 1

    def test_as_dict_structure(self):
        m = self._make_manifest()
        d = m.as_dict()
        assert d["framework_id"] == "TEST"
        assert d["summary"]["total"] == 3
        assert "requirements" in d


# ---------------------------------------------------------------------------
# _parse_timestamp
# ---------------------------------------------------------------------------

class TestParseTimestamp:
    def test_iso_with_offset(self):
        dt = _parse_timestamp("2026-01-15T12:00:00+00:00")
        assert dt is not None
        assert dt.tzinfo is not None

    def test_iso_z_suffix(self):
        dt = _parse_timestamp("2026-01-15T12:00:00Z")
        assert dt is not None

    def test_iso_with_microseconds(self):
        dt = _parse_timestamp("2026-01-15T12:00:00.123456Z")
        assert dt is not None

    def test_empty_string_returns_none(self):
        assert _parse_timestamp("") is None

    def test_unparseable_returns_none(self):
        assert _parse_timestamp("not-a-date") is None

    def test_iso_microseconds_with_offset(self):
        dt = _parse_timestamp("2026-01-15T12:00:00.123456+00:00")
        assert dt is not None

    def test_naive_datetime_gets_utc_tzinfo(self):
        """Formats like %Y-%m-%dT%H:%M:%SZ produce naive datetimes; branch adds UTC."""
        dt = _parse_timestamp("2026-01-15T12:00:00Z")
        assert dt is not None
        assert dt.tzinfo is not None


# ---------------------------------------------------------------------------
# _artifact_is_stale
# ---------------------------------------------------------------------------

class TestArtifactIsStale:
    def test_recent_artifact_not_stale(self):
        ts = datetime.now(timezone.utc).isoformat()
        assert _artifact_is_stale(ts, 90) is False

    def test_old_artifact_is_stale(self):
        ts = (datetime.now(timezone.utc) - timedelta(days=100)).isoformat()
        assert _artifact_is_stale(ts, 90) is True

    def test_unparseable_not_stale(self):
        assert _artifact_is_stale("bad", 90) is False


# ---------------------------------------------------------------------------
# _match_artifacts
# ---------------------------------------------------------------------------

class TestMatchArtifacts:
    def test_matching_kind(self):
        req = FrameworkRequirement("R1", "T", artifact_kinds=("audit",))
        arts = [_fresh_artifact("audit"), _fresh_artifact("qa_audit")]
        matched = _match_artifacts(req, arts)
        assert len(matched) == 1
        assert matched[0].kind == "audit"

    def test_no_match_returns_empty(self):
        req = FrameworkRequirement("R1", "T", artifact_kinds=("rtk_audit",))
        arts = [_fresh_artifact("audit")]
        assert _match_artifacts(req, arts) == []

    def test_stale_artifact_flagged(self):
        req = FrameworkRequirement("R1", "T", artifact_kinds=("audit",), staleness_days=30)
        arts = [_fresh_artifact("audit", days_old=60)]
        matched = _match_artifacts(req, arts)
        assert matched[0].stale is True

    def test_source_match(self):
        req = FrameworkRequirement("R1", "T", artifact_kinds=("runtime_state",))
        arts = [{"path": "/x", "sha256": "h", "timestamp": datetime.now(timezone.utc).isoformat(),
                 "owner": "u", "kind": "file", "source": "runtime_state"}]
        matched = _match_artifacts(req, arts)
        assert len(matched) == 1


# ---------------------------------------------------------------------------
# ManifestEngine
# ---------------------------------------------------------------------------

class TestManifestEngine:
    def test_supported_frameworks_sorted(self):
        engine = ManifestEngine(artifacts=[])
        frameworks = engine.supported_frameworks()
        assert frameworks == sorted(frameworks)
        assert "SOC2_TSC" in frameworks

    def test_generate_unknown_framework_raises(self):
        engine = ManifestEngine(artifacts=[])
        with pytest.raises(ValueError, match="Unknown framework"):
            engine.generate("NONEXISTENT")

    def test_generate_missing_requirements(self):
        engine = ManifestEngine(artifacts=[])
        manifest = engine.generate("SOC2_TSC")
        assert manifest.framework_id == "SOC2_TSC"
        assert manifest.missing_count > 0
        assert manifest.satisfied_count == 0

    def test_generate_satisfied_requirements(self):
        arts = [_fresh_artifact("audit"), _fresh_artifact("rtk_audit"), _fresh_artifact("qa_audit")]
        engine = ManifestEngine(artifacts=arts)
        manifest = engine.generate("SOC2_TSC")
        assert manifest.satisfied_count > 0

    def test_generate_stale_requirements(self):
        arts = [_fresh_artifact("audit", days_old=100)]
        engine = ManifestEngine(artifacts=arts)
        manifest = engine.generate("SOC2_TSC")
        # CC1.1 requires audit — should be stale (100 > 90)
        stale_reqs = [r for r in manifest.requirements if r.status == "stale"]
        assert len(stale_reqs) > 0

    def test_generate_with_live_collectors(self):
        """ManifestEngine with no pre-loaded artifacts calls collectors."""
        engine = ManifestEngine()  # no preloaded — will call collect_all()
        with patch.object(
            _collector, "collect_all", return_value=[]
        ) as mock_collect:
            manifest = engine.generate("HIPAA")
        mock_collect.assert_called_once()
        assert manifest.framework_id == "HIPAA"

    def test_all_frameworks_generate(self):
        engine = ManifestEngine(artifacts=[])
        for fid in FRAMEWORK_REGISTRY:
            manifest = engine.generate(fid)
            assert manifest.framework_id == fid
            assert len(manifest.requirements) > 0

    def test_as_dict_summary_keys(self):
        engine = ManifestEngine(artifacts=[])
        manifest = engine.generate("LGPD")
        d = manifest.as_dict()
        assert set(d["summary"].keys()) == {"total", "satisfied", "missing", "stale"}


# ---------------------------------------------------------------------------
# Collector — unit tests
# ---------------------------------------------------------------------------

class TestCollector:
    def test_collect_runtime_state_missing_dir(self, tmp_path):
        """Missing directory returns empty list."""
        result = _collector.collect_runtime_state("__nonexistent_subdir__")
        assert result == []

    def test_collect_runtime_state_with_files(self, tmp_path):
        """Files in runtime_state subdir are returned as artifacts."""
        subdir = tmp_path / "ci"
        subdir.mkdir()
        (subdir / "report.json").write_text('{"ok": true}')

        with patch.object(_collector, "_RUNTIME_STATE_ROOT", tmp_path):
            arts = _collector.collect_runtime_state("ci")

        assert len(arts) == 1
        assert arts[0]["source"] == "runtime_state"
        assert arts[0]["sha256"] != "unavailable"

    def test_collect_ci_outputs_combines(self, tmp_path):
        """collect_ci_outputs combines ci/ and invariant/ subdirs."""
        (tmp_path / "ci").mkdir()
        (tmp_path / "invariant").mkdir()
        (tmp_path / "ci" / "a.json").write_text("{}")
        (tmp_path / "invariant" / "b.json").write_text("{}")

        with patch.object(_collector, "_RUNTIME_STATE_ROOT", tmp_path):
            arts = _collector.collect_ci_outputs()

        assert len(arts) == 2

    def test_collect_cbom_artifacts(self, tmp_path):
        """collect_cbom_artifacts reads from runtime_state/cbom/."""
        (tmp_path / "cbom").mkdir()
        (tmp_path / "cbom" / "cbom-latest.json").write_text("{}")

        with patch.object(_collector, "_RUNTIME_STATE_ROOT", tmp_path):
            arts = _collector.collect_cbom_artifacts()

        assert len(arts) == 1

    def test_collect_notes_returns_empty_when_client_unavailable(self):
        """collect_notes gracefully returns [] if ticketing client raises."""
        with patch("tools.ticketing.default_client", side_effect=Exception("unavailable")):
            result = _collector.collect_notes()
        assert result == []

    def test_collect_notes_returns_empty_on_query_failure(self):
        """collect_notes gracefully returns [] if query_tickets raises."""
        mock_client = MagicMock()
        mock_client.query_tickets.side_effect = Exception("db error")
        with patch("tools.ticketing.default_client", return_value=mock_client):
            result = _collector.collect_notes()
        assert result == []

    def test_collect_notes_filters_by_kind(self):
        """collect_notes only returns notes whose kind is in the kinds set."""
        mock_note_audit = MagicMock()
        mock_note_audit.kind = "audit"
        mock_note_audit.body = "audit body"
        mock_note_audit.author = "tester"
        mock_note_audit.created_at = datetime.now(timezone.utc)
        mock_note_audit.id = 1

        mock_note_other = MagicMock()
        mock_note_other.kind = "implementation"
        mock_note_other.body = "impl body"
        mock_note_other.author = "tester"
        mock_note_other.created_at = datetime.now(timezone.utc)
        mock_note_other.id = 2

        mock_ticket = MagicMock()
        mock_ticket.wq_id = "WQ-TEST-001"

        mock_bundle = MagicMock()
        mock_bundle.notes = [mock_note_audit, mock_note_other]

        mock_client = MagicMock()
        mock_client.query_tickets.side_effect = lambda status: [mock_ticket] if status == "open" else []
        mock_client.get_ticket_full.return_value = mock_bundle

        with patch("tools.ticketing.default_client", return_value=mock_client):
            result = _collector.collect_notes(("audit",))

        assert len(result) == 1
        assert result[0]["kind"] == "audit"
        assert result[0]["source"] == "notes"

    def test_collect_notes_handles_get_ticket_full_error(self):
        """collect_notes skips tickets where get_ticket_full fails."""
        mock_ticket = MagicMock()
        mock_ticket.wq_id = "WQ-TEST-001"

        mock_client = MagicMock()
        mock_client.query_tickets.side_effect = lambda status: [mock_ticket] if status == "open" else []
        mock_client.get_ticket_full.side_effect = Exception("not found")

        with patch("tools.ticketing.default_client", return_value=mock_client):
            result = _collector.collect_notes()

        assert result == []

    def test_collect_notes_handles_dict_ticket(self):
        """collect_notes handles dict-form tickets (no .wq_id attribute)."""
        mock_ticket = {"wq_id": None}  # wq_id is None — should be skipped

        mock_client = MagicMock()
        mock_client.query_tickets.side_effect = lambda status: [mock_ticket] if status == "open" else []

        with patch("tools.ticketing.default_client", return_value=mock_client):
            result = _collector.collect_notes()

        assert result == []

    def test_collect_notes_datetime_string_timestamp(self):
        """collect_notes handles notes where created_at is a string."""
        mock_note = MagicMock()
        mock_note.kind = "rtk_audit"
        mock_note.body = "body"
        mock_note.author = "user"
        mock_note.created_at = "2026-01-01T00:00:00Z"
        mock_note.id = 99

        mock_ticket = MagicMock()
        mock_ticket.wq_id = "WQ-TEST-002"

        mock_bundle = MagicMock()
        mock_bundle.notes = [mock_note]

        mock_client = MagicMock()
        mock_client.query_tickets.side_effect = lambda status: [mock_ticket] if status == "open" else []
        mock_client.get_ticket_full.return_value = mock_bundle

        with patch("tools.ticketing.default_client", return_value=mock_client):
            result = _collector.collect_notes()

        assert len(result) == 1
        assert result[0]["timestamp"] == "2026-01-01T00:00:00Z"

    def test_collect_notes_no_created_at(self):
        """collect_notes handles notes where created_at is None."""
        mock_note = MagicMock()
        mock_note.kind = "qa_audit"
        mock_note.body = "body"
        mock_note.author = "user"
        mock_note.created_at = None
        mock_note.id = 77

        mock_ticket = MagicMock()
        mock_ticket.wq_id = "WQ-TEST-003"

        mock_bundle = MagicMock()
        mock_bundle.notes = [mock_note]

        mock_client = MagicMock()
        mock_client.query_tickets.side_effect = lambda status: [mock_ticket] if status == "open" else []
        mock_client.get_ticket_full.return_value = mock_bundle

        with patch("tools.ticketing.default_client", return_value=mock_client):
            result = _collector.collect_notes()

        assert len(result) == 1
        assert result[0]["timestamp"]  # some timestamp was assigned

    def test_collect_all_merges_sources(self, tmp_path):
        """collect_all merges notes + runtime_state + cbom."""
        (tmp_path / "cbom").mkdir()
        (tmp_path / "cbom" / "cbom.json").write_text("{}")

        with patch.object(_collector, "_RUNTIME_STATE_ROOT", tmp_path), \
             patch.object(_collector, "collect_notes", return_value=[{"kind": "audit"}]):
            result = _collector.collect_all()

        # At least one note artifact + one cbom file
        assert any(a.get("kind") == "audit" for a in result)
        assert any(a.get("source") == "runtime_state" for a in result)

    def test_file_sha256_unreadable(self, tmp_path):
        """_file_sha256 returns 'unavailable' if file cannot be read."""
        from src.protocols.runtime.compliance.evidence_manifest.collector import _file_sha256
        result = _file_sha256(tmp_path / "nonexistent.bin")
        assert result == "unavailable"

    def test_file_mtime_iso_nonexistent(self, tmp_path):
        """_file_mtime_iso returns epoch ISO string for nonexistent file."""
        from src.protocols.runtime.compliance.evidence_manifest.collector import _file_mtime_iso
        result = _file_mtime_iso(tmp_path / "ghost.txt")
        assert "1970" in result


# ---------------------------------------------------------------------------
# API endpoint tests
# ---------------------------------------------------------------------------

# Use a pre-loaded engine so API tests never hit Supabase or the filesystem.
_test_engine = ManifestEngine(artifacts=[_fresh_artifact("audit"), _fresh_artifact("rtk_audit")])
client = TestClient(app)


@pytest.fixture(autouse=False)
def _patch_api_engine(monkeypatch):
    monkeypatch.setattr(_api_module, "_get_engine", lambda: _test_engine)


class TestGetEngineFunction:
    """Cover the _get_engine() function body directly (not via monkeypatch)."""

    def test_get_engine_returns_manifest_engine_instance(self):
        """_get_engine() returns the module-level ManifestEngine."""
        from src.protocols.runtime.compliance.evidence_manifest.api import _get_engine
        # We need to call the real function; patch collect_all so it doesn't
        # make network calls when the engine is later used.
        engine = _get_engine()
        assert isinstance(engine, ManifestEngine)


class TestAPI:
    @pytest.fixture(autouse=True)
    def _use_test_engine(self, monkeypatch):
        monkeypatch.setattr(_api_module, "_get_engine", lambda: _test_engine)

    def test_list_frameworks(self):
        resp = client.get("/api/evidence/frameworks")
        assert resp.status_code == 200
        data = resp.json()
        assert "frameworks" in data
        assert "SOC2_TSC" in data["frameworks"]

    def test_get_manifest_soc2(self):
        resp = client.get("/api/evidence/manifest?framework=SOC2_TSC")
        assert resp.status_code == 200
        data = resp.json()
        assert data["framework_id"] == "SOC2_TSC"
        assert "summary" in data
        assert "requirements" in data

    def test_get_manifest_hipaa(self):
        resp = client.get("/api/evidence/manifest?framework=HIPAA")
        assert resp.status_code == 200

    def test_get_manifest_lgpd(self):
        resp = client.get("/api/evidence/manifest?framework=LGPD")
        assert resp.status_code == 200

    def test_get_manifest_eu_ai_art12(self):
        resp = client.get("/api/evidence/manifest?framework=EU_AI_ACT_ART12")
        assert resp.status_code == 200

    def test_get_manifest_eu_ai_art14(self):
        resp = client.get("/api/evidence/manifest?framework=EU_AI_ACT_ART14")
        assert resp.status_code == 200

    def test_get_manifest_unknown_framework_returns_400(self):
        resp = client.get("/api/evidence/manifest?framework=UNKNOWN_FRAMEWORK")
        assert resp.status_code == 400
        assert "Unknown framework" in resp.json()["detail"]

    def test_get_manifest_missing_framework_param_returns_422(self):
        resp = client.get("/api/evidence/manifest")
        assert resp.status_code == 422

    def test_manifest_summary_keys(self):
        resp = client.get("/api/evidence/manifest?framework=LGPD")
        data = resp.json()
        assert set(data["summary"].keys()) == {"total", "satisfied", "missing", "stale"}

    def test_manifest_each_requirement_has_status(self):
        resp = client.get("/api/evidence/manifest?framework=EU_AI_ACT_ART12")
        data = resp.json()
        for req in data["requirements"]:
            assert req["status"] in ("satisfied", "missing", "stale")
