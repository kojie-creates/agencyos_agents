from __future__ import annotations

import pytest
from datetime import datetime, timezone
from src.protocols.runtime.substrate.schema import SubstrateManifest, GateVerdict, StageResult, IntegrityReport


class TestSubstrateManifest:
    def test_construct_minimal(self):
        m = SubstrateManifest(
            source_channel="docx_upload",
            source_id="session-123",
            submitted_at="2026-04-27T12:00:00Z",
        )
        assert m.source_channel == "docx_upload"
        assert m.source_id == "session-123"
        assert m.checksum_sha256 is None
        assert m.schema_version == "1.0"

    def test_construct_with_checksum(self):
        m = SubstrateManifest(
            source_channel="emr_api",
            source_id="emr-42",
            submitted_at="2026-04-27T12:00:00Z",
            checksum_sha256="abc123",
            schema_version="2.0",
        )
        assert m.checksum_sha256 == "abc123"
        assert m.schema_version == "2.0"

    def test_frozen(self):
        m = SubstrateManifest(
            source_channel="docx_upload",
            source_id="sess-1",
            submitted_at="2026-04-27T12:00:00Z",
        )
        with pytest.raises(AttributeError):
            m.source_channel = "changed"  # type: ignore[misc]


class TestGateVerdict:
    def test_values(self):
        assert GateVerdict.PASS.value == "pass"
        assert GateVerdict.BLOCK.value == "block"
        assert GateVerdict.FLAG.value == "flag"

    def test_all_members_present(self):
        assert {v.value for v in GateVerdict} == {"pass", "block", "flag"}


class TestStageResult:
    def test_construct(self):
        r = StageResult(stage="fidelity", passed=True, detail="ok", context={"bytes": 1024})
        assert r.stage == "fidelity"
        assert r.passed is True
        assert r.context["bytes"] == 1024

    def test_frozen(self):
        r = StageResult(stage="fidelity", passed=True, detail="ok", context={})
        with pytest.raises(AttributeError):
            r.passed = False  # type: ignore[misc]


class TestIntegrityReport:
    def test_construct_pass(self):
        now = datetime.now(timezone.utc).isoformat()
        stage = StageResult(stage="fidelity", passed=True, detail="ok", context={})
        manifest = SubstrateManifest(source_channel="docx_upload", source_id="sess-1", submitted_at=now)
        report = IntegrityReport(verdict=GateVerdict.PASS, stage_results=(stage,), blocked_at=None, evaluated_at=now, manifest=manifest)
        assert report.verdict == GateVerdict.PASS
        assert report.blocked_at is None

    def test_construct_blocked(self):
        now = datetime.now(timezone.utc).isoformat()
        stage = StageResult(stage="epistemic", passed=False, detail="origin mismatch", context={})
        manifest = SubstrateManifest(source_channel="emr_api", source_id="emr-99", submitted_at=now)
        report = IntegrityReport(verdict=GateVerdict.BLOCK, stage_results=(stage,), blocked_at="epistemic", evaluated_at=now, manifest=manifest)
        assert report.blocked_at == "epistemic"

    def test_to_dict(self):
        now = datetime.now(timezone.utc).isoformat()
        stage = StageResult(stage="fidelity", passed=True, detail="ok", context={"bytes": 42})
        manifest = SubstrateManifest(source_channel="docx_upload", source_id="sess-1", submitted_at=now)
        report = IntegrityReport(verdict=GateVerdict.PASS, stage_results=(stage,), blocked_at=None, evaluated_at=now, manifest=manifest)
        d = report.to_dict()
        assert d["verdict"] == "pass"
        assert len(d["stage_results"]) == 1
        assert d["stage_results"][0]["stage"] == "fidelity"
