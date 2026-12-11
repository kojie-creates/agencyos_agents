"""
Tests for runtime/submission — WQ-326 Certification & Regulator Submission Package.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.submission import (
    CertificationSubmissionPackage,
    SectionRecord,
    VerificationResult,
    export_certification_package,
    verify_certification_package,
)


# ---------------------------------------------------------------------------
# Helpers — minimal source factories
# ---------------------------------------------------------------------------

def _make_rule_version_store(tmp_path: Path):
    from src.protocols.runtime.rule_engine.lifecycle import RuleLifecycleState
    from src.protocols.runtime.rule_engine.version_store import RuleVersionEntry, RuleVersionStore

    store = RuleVersionStore(history_path=str(tmp_path / "rule_history.json"))
    store.add_entry(
        RuleVersionEntry(
            rule_id="GOV-R001",
            version="1.0.0",
            lifecycle_state=RuleLifecycleState.DRAFT,
            timestamp=datetime.now(timezone.utc).isoformat(),
            author="alice",
        )
    )
    return store


def _make_report_registry(tmp_path: Path):
    from src.protocols.runtime.report_registry.registry import ReportRegistry
    from src.protocols.runtime.report_registry.schema import ReportRecord

    registry = ReportRegistry(path=tmp_path / "report_registry.json")
    registry.register(
        ReportRecord(
            report_id="rep-001",
            generated_at=datetime.now(timezone.utc),
            query_params={"window": "2026Q1"},
            event_log_snapshot_ref="sha256:abc",
            rule_version_set=["GOV-R001@1.0.0"],
            report_hash="deadbeef",
        )
    )
    return registry


def _make_auditor_source(tmp_path: Path):
    """
    Build a real AuditorAccessLayer over fresh in-memory stores.  All stores
    are empty so the bundle has empty-but-present subdirs, exercising the
    exporter without depending on the rest of the system.

    Returns None and skips the calling test if the auditor module itself is
    not importable in this environment (pre-existing module breakage that
    is out of scope for WQ-326).
    """
    try:
        from src.protocols.runtime.audit.auditor import AuditorAccessLayer, AuditorQueryFilter
        from src.protocols.runtime.audit.access_log import AccessLog
        from src.protocols.runtime.decision_artifact.store import InMemoryDecisionArtifactStore
        from src.protocols.runtime.snapshot.snapshot_store import InMemorySnapshotStore
        from src.protocols.runtime.governance_change import InMemoryChangeStore
        from src.protocols.runtime.evidence.store import NormalizedEventStore
    except (ImportError, ModuleNotFoundError) as exc:
        pytest.skip(f"auditor stack not importable in this env: {exc}")

    artifact_store = InMemoryDecisionArtifactStore()
    access_log = AccessLog(log_path=tmp_path / "access_log.jsonl")
    snapshot_store = InMemorySnapshotStore()
    change_store = InMemoryChangeStore()
    evidence_store = NormalizedEventStore(storage_path=str(tmp_path / "events.json"))

    layer = AuditorAccessLayer(
        artifact_store=artifact_store,
        access_log=access_log,
        snapshot_store=snapshot_store,
        change_store=change_store,
        evidence_store=evidence_store,
    )
    query = AuditorQueryFilter(org_id="test-org")
    return {"access_layer": layer, "query": query}


def _make_signer(tmp_path: Path) -> Path:
    """Generate an Ed25519 PEM key file and return its path."""
    pytest.importorskip("cryptography")
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import (
        Encoding,
        NoEncryption,
        PrivateFormat,
    )

    priv = Ed25519PrivateKey.generate()
    pem = priv.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    key_path = tmp_path / "submission_key.pem"
    key_path.write_bytes(pem)
    return key_path


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_empty_export_has_well_defined_aggregate_hash(tmp_path):
    pkg = export_certification_package(output_path=tmp_path)
    assert pkg.sections == ()
    assert pkg.aggregate_hash  # non-empty digest
    assert pkg.signature is None

    result = verify_certification_package(tmp_path / pkg.bundle_id)
    assert result.valid is True
    assert result.aggregate_hash_ok is True
    assert result.signature_ok is None
    assert result.section_results == ()


def test_full_round_trip_unsigned(tmp_path):
    sources = {
        "rule_versions": _make_rule_version_store(tmp_path / "src_rules"),
        "report_registry": _make_report_registry(tmp_path / "src_reports"),
    }
    pkg = export_certification_package(output_path=tmp_path / "out", sources=sources)

    names = sorted(s.name for s in pkg.sections)
    assert "rule_versions" in names
    assert "report_registry_index" in names

    result = verify_certification_package(tmp_path / "out" / pkg.bundle_id)
    assert result.valid is True
    assert result.aggregate_hash_ok is True
    assert result.signature_ok is None
    for sv in result.section_results:
        assert sv.content_hash_ok is True


def test_tamper_detection_in_section(tmp_path):
    sources = {
        "rule_versions": _make_rule_version_store(tmp_path / "src_rules"),
        "report_registry": _make_report_registry(tmp_path / "src_reports"),
    }
    pkg = export_certification_package(output_path=tmp_path / "out", sources=sources)
    bundle_dir = tmp_path / "out" / pkg.bundle_id

    # Mutate one file inside the rule_versions section.
    section_dir = bundle_dir / "rule_versions"
    target = next(p for p in section_dir.rglob("*") if p.is_file())
    original = target.read_bytes()
    target.write_bytes(original + b"\n#tampered")

    result = verify_certification_package(bundle_dir)
    assert result.valid is False
    section = next(
        s for s in result.section_results if s.name == "rule_versions"
    )
    assert section.content_hash_ok is False
    rel = target.relative_to(section_dir).as_posix()
    assert rel in section.tampered_paths


def test_signed_export_and_verify(tmp_path):
    pytest.importorskip("cryptography")
    key_path = _make_signer(tmp_path)
    sources = {"rule_versions": _make_rule_version_store(tmp_path / "src_rules")}

    pkg = export_certification_package(
        output_path=tmp_path / "out",
        sources=sources,
        sign=True,
        signer=key_path,
    )
    assert pkg.signature is not None

    result = verify_certification_package(tmp_path / "out" / pkg.bundle_id)
    assert result.signature_ok is True
    assert result.valid is True


def test_unsigned_export_verifies(tmp_path):
    sources = {"rule_versions": _make_rule_version_store(tmp_path / "src_rules")}
    pkg = export_certification_package(output_path=tmp_path / "out", sources=sources)
    assert pkg.signature is None

    result = verify_certification_package(tmp_path / "out" / pkg.bundle_id)
    assert result.valid is True
    assert result.signature_ok is None


def test_manifest_filesystem_parity(tmp_path):
    sources = {
        "rule_versions": _make_rule_version_store(tmp_path / "src_rules"),
        "report_registry": _make_report_registry(tmp_path / "src_reports"),
    }
    pkg = export_certification_package(output_path=tmp_path / "out", sources=sources)
    bundle_dir = tmp_path / "out" / pkg.bundle_id

    # Every section path exists on disk.
    for sec in pkg.sections:
        sec_dir = bundle_dir / sec.path_in_archive
        assert sec_dir.exists() and sec_dir.is_dir()
        actual_count = sum(1 for p in sec_dir.rglob("*") if p.is_file())
        assert sec.artifact_count == actual_count

    # Every top-level dir matches exactly one SectionRecord.
    section_paths = {sec.path_in_archive for sec in pkg.sections}
    top_level_dirs = {
        p.name for p in bundle_dir.iterdir() if p.is_dir()
    }
    assert top_level_dirs == section_paths

    # Manifest sits next to the section dirs.
    assert (bundle_dir / "manifest.json").is_file()


def test_schema_version_guard(tmp_path):
    pkg = export_certification_package(output_path=tmp_path / "out")
    bundle_dir = tmp_path / "out" / pkg.bundle_id
    manifest_path = bundle_dir / "manifest.json"

    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    data["schema_version"] = "0.9"
    manifest_path.write_text(
        json.dumps(data, indent=2, sort_keys=True), encoding="utf-8"
    )

    result = verify_certification_package(bundle_dir)
    assert result.valid is False
    assert any("schema_version" in err for err in result.errors)
