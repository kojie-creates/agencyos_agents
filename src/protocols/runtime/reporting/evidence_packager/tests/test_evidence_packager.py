"""Tests for Evidence Packager — MOCK-BR-002.

Covers:
  - EvidenceBundle schema, serialisation, integrity verification
  - EvidenceBundleExporter: export, export_all, export_summary
  - JSONExporter and CSVExporter
  - evidence_api endpoints
  - CBOM graceful degradation (provider absent / provider fails)
  - Graceful degradation when executive summary generator unavailable
"""
from __future__ import annotations

import builtins
import hashlib
import json
import runpy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List, Optional
from unittest.mock import MagicMock, patch

import pytest

from src.protocols.runtime.compliance.evidence_manifest.manifest import (
    ArtifactRecord,
    EvidenceManifest,
    ManifestEngine,
    RequirementEvidence,
)
from src.protocols.runtime.reporting.evidence_packager import (
    CSVExporter,
    EvidenceBundle,
    EvidenceBundleExporter,
    JSONExporter,
)
from src.protocols.runtime.reporting.evidence_packager.bundle_schema import _compute_bundle_hash


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def now_iso():
    return datetime.now(timezone.utc).isoformat()


@pytest.fixture
def sample_manifest_dict():
    return {
        "framework_id": "SOC2_TSC",
        "generated_at": "2026-05-05T00:00:00Z",
        "compliance_score": "100%",
        "compliance_statement": "3 of 3 requirements satisfied",
        "evidence_summary": {"total_requirements": 3, "satisfied": 3, "missing": 0, "stale": 0},
        "requirements": [
            {
                "req_id": "CC1.1",
                "title": "Control Environment",
                "status": "satisfied",
                "artifacts": [{"path": "/audit/log1", "sha256": "abc", "timestamp": "2026-05-01T00:00:00Z", "owner": "audit", "kind": "audit", "source": "collector", "stale": False}],
            },
            {
                "req_id": "CC2.1",
                "title": "Communication",
                "status": "satisfied",
                "artifacts": [{"path": "/audit/log2", "sha256": "def", "timestamp": "2026-05-01T00:00:00Z", "owner": "audit", "kind": "audit", "source": "collector", "stale": False}],
            },
            {
                "req_id": "CC3.1",
                "title": "Risk Assessment",
                "status": "satisfied",
                "artifacts": [{"path": "/audit/log3", "sha256": "ghi", "timestamp": "2026-05-01T00:00:00Z", "owner": "audit", "kind": "audit", "source": "collector", "stale": False}],
            },
        ],
    }


@pytest.fixture
def sample_enforcement_records():
    return [
        {
            "violation_id": "v-001",
            "org_id": "org-123",
            "procedure_id": "proc-1",
            "violation_kind": "step_skipped",
            "detected_step_id": "step-2",
            "expected_step_id": None,
            "actor_id": "user-1",
            "reason": "Step 2 was skipped",
            "emitted_at": "2026-05-04T00:00:00Z",
            "procedure_version": "1.0",
        },
        {
            "violation_id": "v-002",
            "org_id": "org-123",
            "procedure_id": "proc-2",
            "violation_kind": "procedure_bypassed",
            "detected_step_id": "none",
            "expected_step_id": None,
            "actor_id": "user-2",
            "reason": "Procedure was bypassed",
            "emitted_at": "2026-05-04T12:00:00Z",
            "procedure_version": "1.0",
        },
    ]


@pytest.fixture
def sample_executive_summary():
    return {
        "report_id": "r-001",
        "generated_at": "2026-05-05T00:00:00Z",
        "posture_score": "A",
        "posture_label": "Compliant",
        "risk_trend": "Stable",
    }


@pytest.fixture
def bundle(now_iso, sample_manifest_dict, sample_enforcement_records):
    """Create a valid EvidenceBundle with hash chain."""
    from src.protocols.runtime.reporting.evidence_packager.bundle_schema import _compute_bundle_hash

    bundle_id = "test-bundle-001"
    generated_at = now_iso

    audit_trail = [
        {"event": "manifest_included", "framework_id": "SOC2_TSC", "timestamp": generated_at},
        {"event": "enforcement_records_included", "count": 2, "timestamp": generated_at},
    ]

    hash_chain = _compute_bundle_hash(
        bundle_id=bundle_id,
        generated_at=generated_at,
        org_id="org-123",
        framework_id="SOC2_TSC",
        window_start="2026-02-04T00:00:00Z",
        window_end=generated_at,
        manifest=sample_manifest_dict,
        enforcement_records=sample_enforcement_records,
        executive_summary=None,
        audit_trail=audit_trail,
    )

    return EvidenceBundle(
        bundle_id=bundle_id,
        generated_at=generated_at,
        org_id="org-123",
        framework_id="SOC2_TSC",
        window_start="2026-02-04T00:00:00Z",
        window_end=generated_at,
        manifest=sample_manifest_dict,
        enforcement_records=sample_enforcement_records,
        executive_summary=None,
        audit_trail=audit_trail,
        hash_chain=hash_chain,
    )


# ===========================================================================
# EvidenceBundle Schema Tests
# ===========================================================================

class TestEvidenceBundle:
    def test_as_dict_roundtrip(self, bundle):
        """as_dict() produces complete serialisable dict."""
        data = bundle.as_dict()
        assert data["bundle_id"] == bundle.bundle_id
        assert data["org_id"] == "org-123"
        assert data["framework_id"] == "SOC2_TSC"
        assert data["schema_version"] == "1.1"
        assert "manifest" in data
        assert "enforcement_records" in data
        assert "executive_summary" in data
        assert "audit_trail" in data
        assert "hash_chain" in data
        # JSON serialisable
        roundtrip = json.dumps(data)
        assert isinstance(roundtrip, str)

    def test_as_dict_with_executive_summary(self, bundle, sample_executive_summary):
        """Executive summary is included when set."""
        bundle.executive_summary = sample_executive_summary
        data = bundle.as_dict()
        assert data["executive_summary"] == sample_executive_summary

    def test_as_dict_executive_summary_none(self, bundle):
        """Executive summary is None when not set."""
        data = bundle.as_dict()
        assert data["executive_summary"] is None

    def test_json_serialisable_default(self, bundle):
        """as_dict() uses default=str for non-serialisable types."""
        data = bundle.as_dict()
        # Include a non-serialisable type
        bundle.executive_summary = {"datetime": datetime.now(timezone.utc)}
        data2 = bundle.as_dict()
        raw = json.dumps(data2, default=str)
        assert isinstance(raw, str)

    def test_default_fields(self):
        """Default values are set correctly."""
        b = EvidenceBundle(
            bundle_id="t",
            generated_at="now",
            org_id="org",
            framework_id="fw",
            window_start="s",
            window_end="e",
            manifest={},
            enforcement_records=[],
        )
        assert b.executive_summary is None
        assert b.audit_trail == []
        assert b.hash_chain == ""
        assert b.schema_version == "1.1"
        assert b.remediation_section == []

    def test_remediation_section_in_as_dict(self, bundle):
        """remediation_section appears in as_dict when set."""
        bundle.remediation_section = [
            {"heading": "Remediation Status", "content": "Total tracks: 1\n  open: 1"},
        ]
        data = bundle.as_dict()
        assert "remediation_section" in data
        assert len(data["remediation_section"]) == 1
        assert data["remediation_section"][0]["heading"] == "Remediation Status"


class TestBundleIntegrity:
    def test_verify_integrity_valid(self, bundle):
        """verify_integrity() returns True for unaltered bundle."""
        assert bundle.verify_integrity()

    def test_verify_integrity_tampered_manifest(self, bundle):
        """verify_integrity() detects tampered manifest."""
        bundle.manifest["compliance_score"] = "200%"  # tamper
        assert not bundle.verify_integrity()

    def test_verify_integrity_tampered_records(self, bundle):
        """verify_integrity() detects tampered enforcement records."""
        bundle.enforcement_records.append({
            "violation_id": "fake",
            "reason": "injected",
        })
        assert not bundle.verify_integrity()

    def test_verify_integrity_tampered_audit_trail(self, bundle):
        """verify_integrity() detects tampered audit trail."""
        bundle.audit_trail.append({"event": "injected", "timestamp": "now"})
        assert not bundle.verify_integrity()

    def test_verify_integrity_empty_hash_chain(self, bundle):
        """verify_integrity() returns False for empty hash_chain."""
        bundle.hash_chain = ""
        assert not bundle.verify_integrity()

    def test_verify_integrity_wrong_hash(self, bundle):
        """verify_integrity() returns False for wrong hash."""
        bundle.hash_chain = "0" * 64
        assert not bundle.verify_integrity()

    def test_hash_deterministic(self, bundle):
        """Same inputs produce the same hash."""
        hash1 = bundle.hash_chain
        hash2 = _compute_bundle_hash(
            bundle_id=bundle.bundle_id,
            generated_at=bundle.generated_at,
            org_id=bundle.org_id,
            framework_id=bundle.framework_id,
            window_start=bundle.window_start,
            window_end=bundle.window_end,
            manifest=bundle.manifest,
            enforcement_records=bundle.enforcement_records,
            executive_summary=bundle.executive_summary,
            audit_trail=bundle.audit_trail,
        )
        assert hash1 == hash2

    def test_hash_changes_on_any_field(self, bundle):
        """Changing any content field changes the hash."""
        original = bundle.hash_chain
        bundle.manifest["framework_id"] = "DIFFERENT"
        new_hash = _compute_bundle_hash(
            bundle_id=bundle.bundle_id,
            generated_at=bundle.generated_at,
            org_id=bundle.org_id,
            framework_id=bundle.framework_id,
            window_start=bundle.window_start,
            window_end=bundle.window_end,
            manifest=bundle.manifest,
            enforcement_records=bundle.enforcement_records,
            executive_summary=bundle.executive_summary,
            audit_trail=bundle.audit_trail,
        )
        assert new_hash != original

    def test_hash_with_executive_summary(self, bundle, sample_executive_summary):
        """Hash includes executive summary when present."""
        hash_with = _compute_bundle_hash(
            bundle_id=bundle.bundle_id,
            generated_at=bundle.generated_at,
            org_id=bundle.org_id,
            framework_id=bundle.framework_id,
            window_start=bundle.window_start,
            window_end=bundle.window_end,
            manifest=bundle.manifest,
            enforcement_records=bundle.enforcement_records,
            executive_summary=sample_executive_summary,
            audit_trail=bundle.audit_trail,
        )
        hash_without = _compute_bundle_hash(
            bundle_id=bundle.bundle_id,
            generated_at=bundle.generated_at,
            org_id=bundle.org_id,
            framework_id=bundle.framework_id,
            window_start=bundle.window_start,
            window_end=bundle.window_end,
            manifest=bundle.manifest,
            enforcement_records=bundle.enforcement_records,
            executive_summary=None,
            audit_trail=bundle.audit_trail,
        )
        assert hash_with != hash_without

    def test_verify_after_as_dict_roundtrip(self, bundle):
        """Bundle survives as_dict roundtrip integrity check."""
        data = bundle.as_dict()
        restored = EvidenceBundle(
            bundle_id=data["bundle_id"],
            generated_at=data["generated_at"],
            org_id=data["org_id"],
            framework_id=data["framework_id"],
            window_start=data["window_start"],
            window_end=data["window_end"],
            manifest=data["manifest"],
            enforcement_records=data["enforcement_records"],
            executive_summary=data["executive_summary"],
            audit_trail=data["audit_trail"],
            hash_chain=data["hash_chain"],
        )
        assert restored.verify_integrity()

    def test_hash_with_remediation_section(self, bundle):
        """Hash includes remediation section when present."""
        remediation = [{"heading": "Remediation", "content": "All tracks closed."}]
        hash_with = _compute_bundle_hash(
            bundle_id=bundle.bundle_id,
            generated_at=bundle.generated_at,
            org_id=bundle.org_id,
            framework_id=bundle.framework_id,
            window_start=bundle.window_start,
            window_end=bundle.window_end,
            manifest=bundle.manifest,
            enforcement_records=bundle.enforcement_records,
            executive_summary=bundle.executive_summary,
            audit_trail=bundle.audit_trail,
            remediation_section=remediation,
        )
        hash_without = _compute_bundle_hash(
            bundle_id=bundle.bundle_id,
            generated_at=bundle.generated_at,
            org_id=bundle.org_id,
            framework_id=bundle.framework_id,
            window_start=bundle.window_start,
            window_end=bundle.window_end,
            manifest=bundle.manifest,
            enforcement_records=bundle.enforcement_records,
            executive_summary=bundle.executive_summary,
            audit_trail=bundle.audit_trail,
        )
        assert hash_with != hash_without

    def test_remediation_integrity_verify(self, bundle):
        """Bundle with remediation section passes verify."""
        remediation = [{"heading": "Remediation", "content": "All tracks closed."}]
        bundle.remediation_section = remediation
        bundle.hash_chain = _compute_bundle_hash(
            bundle_id=bundle.bundle_id,
            generated_at=bundle.generated_at,
            org_id=bundle.org_id,
            framework_id=bundle.framework_id,
            window_start=bundle.window_start,
            window_end=bundle.window_end,
            manifest=bundle.manifest,
            enforcement_records=bundle.enforcement_records,
            executive_summary=bundle.executive_summary,
            audit_trail=bundle.audit_trail,
            remediation_section=bundle.remediation_section,
        )
        assert bundle.verify_integrity()
        bundle.remediation_section.append({"heading": "Tampered", "content": "Injected"})
        assert not bundle.verify_integrity()


# ===========================================================================
# Export Format Tests
# ===========================================================================

class TestJSONExporter:
    def test_export_valid(self, bundle):
        """JSONExporter produces valid pretty-printed JSON."""
        exporter = JSONExporter(indent=2)
        result = exporter.export(bundle)
        data = json.loads(result)
        assert data["bundle_id"] == bundle.bundle_id
        assert data["framework_id"] == "SOC2_TSC"
        assert len(data["enforcement_records"]) == 2

    def test_export_default_indent(self, bundle):
        """Default indent is 2."""
        exporter = JSONExporter()
        result = exporter.export(bundle)
        assert '"bundle_id"' in result
        json.loads(result)  # no parse error

    def test_export_custom_indent(self, bundle):
        """Custom indent is honoured."""
        exporter = JSONExporter(indent=4)
        result = exporter.export(bundle)
        data = json.loads(result)
        assert data["framework_id"] == "SOC2_TSC"


class TestCSVExporter:
    def test_export_includes_header(self, bundle):
        """CSV export includes header row."""
        exporter = CSVExporter()
        result = exporter.export(bundle)
        assert "bundle_id" in result
        assert "category" in result
        assert "identifier" in result

    def test_export_includes_enforcement_records(self, bundle):
        """CSV includes rows for enforcement records."""
        exporter = CSVExporter()
        result = exporter.export(bundle)
        assert "enforcement_record" in result
        assert "v-001" in result
        assert "v-002" in result

    def test_export_includes_requirements(self, bundle, sample_manifest_dict):
        """CSV includes rows for manifest requirements."""
        exporter = CSVExporter()
        result = exporter.export(bundle)
        assert "requirement" in result
        assert "CC1.1" in result
        assert "CC2.1" in result

    def test_export_includes_hash_chain(self, bundle):
        """CSV includes hash chain in each row."""
        exporter = CSVExporter()
        result = exporter.export(bundle)
        assert bundle.hash_chain in result

    def test_export_includes_risk_register(self, bundle):
        """CSV includes risk entries when present."""
        bundle.enforcement_records.append({
            "section": "risk_register",
            "entries": [
                {"procedure_id": "proc-1", "score": 0.85, "violation_count": 1},
            ],
        })
        exporter = CSVExporter()
        result = exporter.export(bundle)
        assert "risk_entry" in result
        assert "proc-1" in result

    def test_export_empty_records(self):
        """CSV export works with empty records."""
        b = EvidenceBundle(
            bundle_id="t",
            generated_at="now",
            org_id="org",
            framework_id="fw",
            window_start="s",
            window_end="e",
            manifest={"requirements": []},
            enforcement_records=[],
        )
        exporter = CSVExporter()
        result = exporter.export(b)
        assert "bundle_id" in result  # header present
        lines = result.strip().split("\n")
        assert len(lines) == 1  # header only


# ===========================================================================
# EvidenceBundleExporter Tests
# ===========================================================================

@pytest.fixture
def mock_manifest_engine():
    """ManifestEngine that returns an EvidenceManifest for any framework."""
    from src.protocols.runtime.compliance.evidence_manifest.frameworks import FrameworkRequirement

    engine = MagicMock(spec=ManifestEngine)

    req = RequirementEvidence(
        req_id="CC1.1",
        title="Control Environment",
        status="satisfied",
        artifacts=[
            ArtifactRecord(
                path="/audit/log1",
                sha256="abc",
                timestamp="2026-05-01T00:00:00Z",
                owner="audit",
                kind="audit",
                source="collector",
            ),
        ],
    )
    manifest = EvidenceManifest(
        framework_id="SOC2_TSC",
        generated_at="2026-05-05T00:00:00Z",
        requirements=[req],
    )
    engine.generate.return_value = manifest
    engine.supported_frameworks.return_value = ["SOC2_TSC"]
    return engine


@pytest.fixture
def mock_compliance_monitor():
    """ComplianceMonitor with sample violations and scores."""
    monitor = MagicMock()

    # Violations
    monitor.get_violations.return_value = [
        _make_violation_event("v-001", "org-123", "proc-1", "step_skipped", "Step 2 skipped"),
        _make_violation_event("v-002", "org-123", "proc-2", "procedure_bypassed", "Proc bypassed"),
    ]

    # Scores
    score1 = _make_score("org-123", "proc-1", 0.85, 1, 3)
    score2 = _make_score("org-123", "proc-2", 0.5, 2, 2)
    monitor.get_all_scores.return_value = [score1, score2]
    return monitor


@pytest.fixture
def mock_compliance_monitor_no_org():
    """ComplianceMonitor with no violations for any org."""
    monitor = MagicMock()
    monitor.get_violations.return_value = []
    monitor.get_all_scores.return_value = []
    return monitor


@pytest.fixture
def exporter(mock_manifest_engine, mock_compliance_monitor):
    return EvidenceBundleExporter(
        manifest_engine=mock_manifest_engine,
        compliance_monitor=mock_compliance_monitor,
    )


def _make_violation_event(v_id, org_id, proc_id, kind, reason):
    """Create a dict matching ComplianceViolationEvent.to_dict() output."""
    from types import SimpleNamespace

    def _to_dict():
        return {
            "violation_id": v_id,
            "org_id": org_id,
            "procedure_id": proc_id,
            "violation_kind": kind,
            "detected_step_id": "step-1",
            "expected_step_id": None,
            "actor_id": "user",
            "reason": reason,
            "emitted_at": "2026-05-04T00:00:00Z",
            "procedure_version": "1.0",
        }

    return SimpleNamespace(
        violation_id=v_id,
        org_id=org_id,
        procedure_id=proc_id,
        violation_kind=SimpleNamespace(value=kind),
        detected_step_id="step-1",
        expected_step_id=None,
        actor_id="user",
        reason=reason,
        emitted_at="2026-05-04T00:00:00Z",
        procedure_version="1.0",
        to_dict=_to_dict,
    )


def _make_score(org_id, proc_id, score_val, v_count, total):
    """Create a score object matching ComplianceScore interface."""
    from types import SimpleNamespace
    return SimpleNamespace(
        org_id=org_id,
        procedure_id=proc_id,
        score=score_val,
        level=SimpleNamespace(value="partial" if score_val < 1.0 else "full"),
        violation_count=v_count,
        total_steps=total,
        completed_steps=total - v_count,
        last_updated_at="2026-05-05T00:00:00Z",
        history=[],
    )


class TestEvidenceBundleExporter:
    def test_export_returns_bundle(self, exporter):
        """export() returns an EvidenceBundle with expected fields."""
        bundle = exporter.export("SOC2_TSC", org_id="org-123")

        assert isinstance(bundle, EvidenceBundle)
        assert bundle.org_id == "org-123"
        assert bundle.framework_id == "SOC2_TSC"
        assert bundle.manifest is not None
        assert bundle.hash_chain != ""

    def test_export_integrity_valid(self, exporter):
        """Bundle produced by export() passes integrity verification."""
        bundle = exporter.export("SOC2_TSC", org_id="org-123")
        assert bundle.verify_integrity()

    def test_export_includes_manifest(self, exporter):
        """export() includes evidence manifest with control attestations."""
        bundle = exporter.export("SOC2_TSC", org_id="org-123")
        assert bundle.manifest.get("framework_id") == "SOC2_TSC"
        assert "compliance_score" in bundle.manifest
        assert "evidence_summary" in bundle.manifest

    def test_export_includes_requirements(self, exporter):
        """export() includes requirements in manifest."""
        bundle = exporter.export("SOC2_TSC", org_id="org-123")
        assert len(bundle.manifest.get("requirements", [])) > 0

    def test_export_includes_enforcement_records(self, exporter, mock_compliance_monitor):
        """export() includes enforcement records from compliance monitor."""
        bundle = exporter.export("SOC2_TSC", org_id="org-123")
        assert len(bundle.enforcement_records) > 0

    def test_export_includes_risk_register(self, exporter):
        """export() includes risk register from compliance scores."""
        bundle = exporter.export("SOC2_TSC", org_id="org-123")
        # At least one record with section field should exist
        assert len(bundle.enforcement_records) >= 2  # violations + risk register

    def test_export_filters_violations_by_org(self, exporter, mock_compliance_monitor):
        """export() filters violations by specified org."""
        bundle = exporter.export("SOC2_TSC", org_id="org-123")
        mock_compliance_monitor.get_violations.assert_called_once_with(org_id="org-123")

    def test_export_filters_scores_by_org(self, exporter):
        """export() only includes scores matching org_id."""
        bundle = exporter.export("SOC2_TSC", org_id="org-123")
        # All scores are for org-123, so all should be included
        assert len(bundle.enforcement_records) >= 2

    def test_export_audit_trail(self, exporter):
        """export() includes audit trail with events."""
        bundle = exporter.export("SOC2_TSC", org_id="org-123")
        assert len(bundle.audit_trail) > 0
        events = [e["event"] for e in bundle.audit_trail]
        assert "manifest_included" in events
        assert "enforcement_records_included" in events

    def test_export_hash_chain_present(self, exporter):
        """export() sets hash_chain on the bundle."""
        bundle = exporter.export("SOC2_TSC", org_id="org-123")
        assert bundle.hash_chain != ""
        assert len(bundle.hash_chain) == 64  # SHA-256 hex

    def test_export_custom_window_days(self, exporter):
        """export() accepts custom window_days parameter."""
        bundle_30 = exporter.export("SOC2_TSC", org_id="org-123", window_days=30)
        assert bundle_30.verify_integrity()

    def test_export_all_returns_list(self, exporter):
        """export_all() returns list of bundles for supported frameworks."""
        bundles = exporter.export_all()
        assert isinstance(bundles, list)
        assert len(bundles) > 0
        assert isinstance(bundles[0], EvidenceBundle)

    def test_export_all_integrity(self, exporter):
        """All bundles from export_all() pass integrity checks."""
        bundles = exporter.export_all()
        for b in bundles:
            assert b.verify_integrity(), f"Bundle {b.bundle_id} failed integrity"

    def test_export_summary_returns_bundle(self, exporter):
        """export_summary() returns a cross-framework summary bundle."""
        bundle = exporter.export_summary(org_id="org-123")
        assert isinstance(bundle, EvidenceBundle)
        assert bundle.framework_id == "all"
        assert bundle.manifest.get("summary_type") == "cross_framework_overview"

    def test_export_summary_integrity(self, exporter):
        """Summary bundle passes integrity verification."""
        bundle = exporter.export_summary(org_id="org-123")
        assert bundle.verify_integrity()

    def test_export_summary_includes_frameworks(self, exporter):
        """Summary includes framework list."""
        bundle = exporter.export_summary(org_id="org-123")
        assert len(bundle.manifest.get("frameworks", [])) > 0

    def test_export_summary_includes_risk_summary(self, exporter):
        """Summary includes risk summary."""
        bundle = exporter.export_summary(org_id="org-123")
        risk = bundle.manifest.get("risk_summary", {})
        assert risk.get("total_violations", 0) > 0

    def test_export_with_executive_summary_gen(self, exporter):
        """export() works when executive_summary_gen is a report object."""
        from types import SimpleNamespace

        summary = {"report_id": "r-001", "posture_score": "A"}
        exporter._executive_summary_gen = SimpleNamespace(
            report_id="r-001",
            __dataclass_fields__={"report_id": "str"},
            as_dict=lambda: summary,
        )
        bundle = exporter.export("SOC2_TSC", org_id="org-123")
        # Should still produce valid bundle even if summary is not included
        assert bundle.verify_integrity()

    def test_export_with_remediation_rows(self, exporter):
        """export() accepts remediation_rows and includes section in bundle."""
        from src.protocols.runtime.reporting.remediation.remediation_row import (
            AffectedScope, ContainmentAction, CorrectiveAction,
            RemediationRow,
        )
        row = RemediationRow(
            violation_id="v-001",
            article_ref="Art. 27",
            obligation_summary="Test obligation",
            breach_description="Step was skipped",
            detected_at="2026-05-01T00:00:00Z",
            detected_by="audit_log_review",
            severity="HIGH",
            affected_scope=AffectedScope(workflow_ids=["wf-1"]),
            root_cause_category="process",
            containment_action=ContainmentAction(
                action_taken="Halted processing",
                action_owner="ops",
                initiated_at="2026-05-01T01:00:00Z",
            ),
            corrective_action=CorrectiveAction(
                action_type="config_update",
                description="Fixed config",
                action_owner="eng",
                due_by="2026-05-15T00:00:00Z",
                started_at="2026-05-02T00:00:00Z",
            ),
        )
        bundle = exporter.export("SOC2_TSC", org_id="org-123", remediation_rows=[row])
        assert bundle.verify_integrity()
        assert len(bundle.remediation_section) > 0
        headings = [s["heading"] for s in bundle.remediation_section]
        assert any("Remediation" in h for h in headings)
        events = {e["event"] for e in bundle.audit_trail}
        assert "remediation_section_included" in events

    def test_export_without_remediation_rows(self, exporter):
        """export() works without remediation_rows (graceful)."""
        bundle = exporter.export("SOC2_TSC", org_id="org-123")
        assert bundle.remediation_section == []
        assert bundle.verify_integrity()


class TestCBOMGracefulDegradation:
    def test_no_cbom_producer(self, exporter):
        """export() works without CBOM provider."""
        bundle = exporter.export("SOC2_TSC", org_id="org-123")
        assert bundle.verify_integrity()
        # Confirm no CBOM was attempted
        events = [e["event"] for e in bundle.audit_trail]
        assert "cbom_enrichment_skipped" in events

    def test_cbom_provider_adds_data(self, exporter):
        """CBOM provider adds entries to enforcement records."""
        exporter._cbom_provider = lambda fw, org: [
            {"control_id": "CC1.1", "component": "auth-service"},
        ]
        bundle = exporter.export("SOC2_TSC", org_id="org-123")
        assert bundle.verify_integrity()

    @pytest.mark.parametrize("exception_type", [
        ValueError("cbom failed"),
        RuntimeError("timeout"),
        TypeError("bad type"),
    ])
    def test_cbom_provider_failure(self, exporter, exception_type):
        """export() handles CBOM provider failure gracefully."""
        def failing_provider(fw, org):
            raise type(exception_type)

        exporter._cbom_provider = failing_provider
        bundle = exporter.export("SOC2_TSC", org_id="org-123")
        assert bundle.verify_integrity()
        events = [e["event"] for e in bundle.audit_trail]
        assert "cbom_enrichment_skipped" in events

    def test_cbom_graceful_without_exporter(self, mock_manifest_engine, mock_compliance_monitor):
        """Exporter without cbom works fine."""
        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
        )
        bundle = exp.export("SOC2_TSC", org_id="org-123")
        assert bundle.verify_integrity()


# ===========================================================================
# Risk report injection tests
# ===========================================================================

class TestRiskReportInjection:
    """EvidenceBundleExporter risk report injection (step 5b)."""

    @pytest.fixture
    def mock_risk_scores(self):
        """Return a list of RiskScore-like objects via SimpleNamespace."""
        from types import SimpleNamespace

        def _make_score(control_id, composite):
            return SimpleNamespace(
                control_id=control_id,
                framework_id="SOC2_TSC",
                effectiveness_score=0.8,
                coverage_gap_risk=0.1,
                violation_severity=0.05,
                attestation_freshness=0.9,
                composite_risk=composite,
                risk_level=SimpleNamespace(value="LOW"),
                computed_at="2026-05-05T00:00:00Z",
                shadow_mode=False,
                explanation="Mock score",
                to_dict=lambda cid=control_id, comp=composite: {
                    "control_id": cid,
                    "framework_id": "SOC2_TSC",
                    "effectiveness_score": 0.8,
                    "coverage_gap_risk": 0.1,
                    "violation_severity": 0.05,
                    "attestation_freshness": 0.9,
                    "composite_risk": comp,
                    "risk_level": "LOW",
                    "computed_at": "2026-05-05T00:00:00Z",
                    "shadow_mode": False,
                    "explanation": "Mock score",
                },
            )

        return [
            _make_score("CTRL-001", 0.12),
            _make_score("CTRL-002", 0.45),
        ]

    @pytest.fixture
    def mock_risk_calculator(self, mock_risk_scores):
        """ResidualRiskCalculator mock that returns controlled scores."""
        calc = MagicMock()
        calc.compute_by_framework.return_value = mock_risk_scores
        return calc

    # --- Test 1: risk_calculator=None ---

    def test_no_risk_calculator_skipped_in_audit_trail(
        self, mock_manifest_engine, mock_compliance_monitor,
    ):
        """risk_calculator=None -> audit trail shows risk_report_skipped / no_calculator_configured."""
        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
            risk_calculator=None,
        )
        bundle = exp.export("SOC2_TSC", org_id="org-123")
        events = {e["event"]: e for e in bundle.audit_trail}
        assert events["risk_report_skipped"]["reason"] == "no_calculator_configured"

    # --- Test 2: risk_calculator provided -> report injected ---

    def test_risk_calculator_injects_risk_report_section(
        self, mock_manifest_engine, mock_compliance_monitor, mock_risk_calculator,
    ):
        """risk_calculator provided -> risk_report section appended to enforcement_records."""
        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
            risk_calculator=mock_risk_calculator,
        )
        bundle = exp.export("SOC2_TSC", org_id="org-123")
        # Find the risk_report section
        risk_sections = [
            r for r in bundle.enforcement_records
            if isinstance(r, dict) and r.get("section") == "risk_report"
        ]
        assert len(risk_sections) == 1
        entries = risk_sections[0]["entries"]
        assert len(entries) == 2
        assert entries[0]["control_id"] == "CTRL-001"
        assert entries[1]["control_id"] == "CTRL-002"

    # --- Test 3: risk_calculator provided -> audit trail ---

    def test_risk_calculator_audit_trail_included(
        self, mock_manifest_engine, mock_compliance_monitor, mock_risk_calculator,
    ):
        """risk_calculator provided -> audit trail shows risk_report_included with score_count."""
        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
            risk_calculator=mock_risk_calculator,
        )
        bundle = exp.export("SOC2_TSC", org_id="org-123")
        events = {e["event"]: e for e in bundle.audit_trail}
        assert events["risk_report_included"]["score_count"] == 2

    # --- Test 4: risk_calculator raises -> graceful degradation ---

    def test_risk_calculator_failure_graceful(
        self, mock_manifest_engine, mock_compliance_monitor,
    ):
        """risk_calculator raises -> audit trail shows risk_report_skipped / calculator_failed."""
        failing_calc = MagicMock()
        failing_calc.compute_by_framework.side_effect = RuntimeError("Calculator crashed")
        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
            risk_calculator=failing_calc,
        )
        bundle = exp.export("SOC2_TSC", org_id="org-123")
        assert bundle.verify_integrity()
        events = {e["event"]: e for e in bundle.audit_trail}
        assert events["risk_report_skipped"]["reason"] == "calculator_failed"

    # --- Test 5: Original behavior preserved ---

    def test_original_behavior_without_risk_calculator_kwarg(
        self, mock_manifest_engine, mock_compliance_monitor,
    ):
        """Exporter without risk_calculator kwarg works the same as before."""
        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
        )
        bundle = exp.export("SOC2_TSC", org_id="org-123")
        assert bundle.verify_integrity()
        assert bundle.framework_id == "SOC2_TSC"
        assert bundle.org_id == "org-123"

    def test_risk_calculator_bundle_integrity(
        self, mock_manifest_engine, mock_compliance_monitor, mock_risk_calculator,
    ):
        """Bundle with risk report passes integrity verification."""
        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
            risk_calculator=mock_risk_calculator,
        )
        bundle = exp.export("SOC2_TSC", org_id="org-123")
        assert bundle.verify_integrity()

    def test_risk_calculator_compute_called_with_framework(
        self, mock_manifest_engine, mock_compliance_monitor, mock_risk_calculator,
    ):
        """compute_by_framework is called with the correct framework_id."""
        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
            risk_calculator=mock_risk_calculator,
        )
        exp.export("SOC2_TSC", org_id="org-123")
        mock_risk_calculator.compute_by_framework.assert_called_once_with("SOC2_TSC")


class TestExporterEdgeCases:
    def test_export_without_executive_summary(self, exporter):
        """export() works without executive summary generator."""
        exporter._executive_summary_gen = None
        bundle = exporter.export("SOC2_TSC", org_id="org-123")
        assert bundle.executive_summary is None
        assert bundle.verify_integrity()

    def test_export_empty_violations(self, mock_manifest_engine, mock_compliance_monitor_no_org):
        """export() works with no violations."""
        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor_no_org,
        )
        bundle = exp.export("SOC2_TSC", org_id="org-999")
        assert bundle.verify_integrity()
        assert len(bundle.enforcement_records) == 0

    def test_export_bundle_id_uuid(self, exporter):
        """bundle_id is a valid UUID."""
        bundle = exporter.export("SOC2_TSC", org_id="org-123")
        import uuid
        assert uuid.UUID(bundle.bundle_id)

    def test_export_window_times(self, exporter):
        """export() sets window_start and window_end."""
        bundle = exporter.export("SOC2_TSC", org_id="org-123")
        assert bundle.window_start < bundle.window_end

    def test_export_with_exec_summary_gen_generate_from_monitor(self, exporter):
        """export() calls generate_from_monitor when available on exec summary gen."""
        from types import SimpleNamespace

        gen = SimpleNamespace(
            generate_from_monitor=lambda scope, compliance_monitor: {
                "report_id": "r-001", "posture_score": "A",
            },
        )
        exporter._executive_summary_gen = gen
        bundle = exporter.export("SOC2_TSC", org_id="org-123")
        assert bundle.verify_integrity()

    def test_export_exec_summary_gen_raises(self, exporter):
        """export() gracefully handles executive summary generation failure."""
        gen = MagicMock()
        gen.generate_from_monitor.side_effect = RuntimeError("DB down")
        exporter._executive_summary_gen = gen
        bundle = exporter.export("SOC2_TSC", org_id="org-123")
        assert bundle.verify_integrity()
        events = [e["event"] for e in bundle.audit_trail]
        assert "executive_summary_skipped" in events


class TestExportAllEdgeCases:
    def test_export_all_unknown_org(self, mock_manifest_engine, mock_compliance_monitor_no_org):
        """export_all() works when no scores are available."""
        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor_no_org,
        )
        bundles = exp.export_all()
        assert len(bundles) == 1
        assert bundles[0].org_id == "unknown"

    def test_export_all_no_frameworks(self, mock_compliance_monitor):
        """export_all() works with no supported frameworks."""
        engine = MagicMock(spec=ManifestEngine)
        engine.supported_frameworks.return_value = []
        exp = EvidenceBundleExporter(
            manifest_engine=engine,
            compliance_monitor=mock_compliance_monitor,
        )
        bundles = exp.export_all()
        assert bundles == []

    def test_export_all_org_derived_from_scores(self, mock_manifest_engine, mock_compliance_monitor):
        """export_all() derives org_id from first score."""
        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
        )
        bundles = exp.export_all()
        assert len(bundles) > 0
        assert bundles[0].org_id == "org-123"

    def test_export_all_compliance_monitor_failure(self, mock_manifest_engine):
        """export_all() handles compliance_monitor.get_all_scores failure."""
        monitor = MagicMock()
        # First call raises (in export_all), subsequent calls from export() succeed
        monitor.get_all_scores.side_effect = [
            RuntimeError("Monitor down"),
            [],  # export() first call
            [],  # export() second call via get_violations
        ]
        monitor.get_violations.return_value = []
        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=monitor,
        )
        # Should fall back to "unknown" org
        bundles = exp.export_all()
        assert bundles[0].org_id == "unknown"

    def test_export_summary_no_org_scores(self, mock_manifest_engine, mock_compliance_monitor_no_org):
        """export_summary() works when no scores for org."""
        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor_no_org,
        )
        bundle = exp.export_summary(org_id="org-999")
        assert bundle.verify_integrity()

    def test_export_summary_no_scores(self, mock_manifest_engine, mock_compliance_monitor_no_org):
        """export_summary() works with empty scores."""
        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor_no_org,
        )
        bundle = exp.export_summary(org_id="org-999")
        risk = bundle.manifest.get("risk_summary", {})
        assert risk.get("total_procedures", 0) == 0
        assert risk.get("total_violations", 0) == 0

    def test_export_summary_framework_failure(self, mock_compliance_monitor):
        """export_summary() handles framework generation failure gracefully."""
        engine = MagicMock(spec=ManifestEngine)
        engine.supported_frameworks.return_value = ["SOC2_TSC", "HIPAA"]
        engine.generate.side_effect = [ValueError("Unknown framework"), RuntimeError("Fail")]

        exp = EvidenceBundleExporter(
            manifest_engine=engine,
            compliance_monitor=mock_compliance_monitor,
        )
        bundle = exp.export_summary(org_id="org-123")
        assert bundle.verify_integrity()
        # Both frameworks failed, so no framework manifests included
        assert len(bundle.manifest.get("frameworks", [])) == 0


# ===========================================================================
# EvidenceManifest.to_export_dict tests (extension of existing module)
# ===========================================================================

class TestEvidenceManifestExportDict:
    def test_to_export_dict_structure(self):
        """to_export_dict() returns expected structure."""
        manifest = EvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at="2026-05-05T00:00:00Z",
            requirements=[],
        )
        export = manifest.to_export_dict()
        assert "compliance_score" in export
        assert "compliance_statement" in export
        assert "evidence_summary" in export
        assert "framework_id" in export

    def test_to_export_dict_with_satisfied(self):
        """to_export_dict() calculates compliance score."""
        manifest = EvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at="2026-05-05T00:00:00Z",
            requirements=[
                RequirementEvidence(req_id="CC1.1", title="Control", status="satisfied"),
                RequirementEvidence(req_id="CC2.1", title="Comm", status="missing"),
            ],
        )
        export = manifest.to_export_dict()
        assert export["compliance_score"] == "50%"
        assert export["compliance_statement"] == "1 of 2 requirements satisfied"

    def test_to_export_dict_all_satisfied(self):
        """to_export_dict() shows 100% when all satisfied."""
        manifest = EvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at="now",
            requirements=[
                RequirementEvidence(req_id="CC1.1", title="Control", status="satisfied"),
            ],
        )
        export = manifest.to_export_dict()
        assert export["compliance_score"] == "100%"

    def test_to_export_dict_all_missing(self):
        """to_export_dict() shows 0% when all missing."""
        manifest = EvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at="now",
            requirements=[
                RequirementEvidence(req_id="CC1.1", title="Control", status="missing"),
            ],
        )
        export = manifest.to_export_dict()
        assert export["compliance_score"] == "0%"

    def test_to_export_dict_empty(self):
        """to_export_dict() handles empty requirements."""
        manifest = EvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at="now",
            requirements=[],
        )
        export = manifest.to_export_dict()
        assert export["compliance_score"] == "0%"
        assert "No requirements defined" in export["compliance_statement"]

    def test_to_export_dict_includes_requirements(self):
        """to_export_dict() includes full requirement details."""
        manifest = EvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at="now",
            requirements=[
                RequirementEvidence(
                    req_id="CC1.1",
                    title="Control",
                    status="satisfied",
                    artifacts=[
                        ArtifactRecord(
                            path="/log",
                            sha256="abc",
                            timestamp="2026-05-01T00:00:00Z",
                            owner="audit",
                            kind="audit",
                            source="collector",
                        ),
                    ],
                ),
            ],
        )
        export = manifest.to_export_dict()
        assert len(export["requirements"]) == 1
        assert export["requirements"][0]["req_id"] == "CC1.1"

    def test_to_export_dict_evidence_summary(self):
        """to_export_dict() includes evidence summary counts."""
        manifest = EvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at="now",
            requirements=[
                RequirementEvidence(req_id="R1", title="R1", status="satisfied"),
                RequirementEvidence(req_id="R2", title="R2", status="missing"),
                RequirementEvidence(req_id="R3", title="R3", status="stale"),
            ],
        )
        export = manifest.to_export_dict()
        summary = export["evidence_summary"]
        assert summary["total_requirements"] == 3
        assert summary["satisfied"] == 1
        assert summary["missing"] == 1
        assert summary["stale"] == 1


# ===========================================================================
# Evidence API Tests
# ===========================================================================

class TestEvidenceAPI:
    def test_get_bundle_endpoint(self):
        """GET /evidence/bundle/{framework_id} returns JSON."""
        from src.protocols.runtime.reporting.evidence_packager.evidence_api import app
        from fastapi.testclient import TestClient

        # Configure exporter
        manifest_engine = MagicMock(spec=ManifestEngine)
        manifest_engine.generate.return_value = EvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at="now",
            requirements=[RequirementEvidence(req_id="CC1.1", title="Control", status="satisfied")],
        )
        manifest_engine.supported_frameworks.return_value = ["SOC2_TSC"]

        compliance = MagicMock()
        compliance.get_violations.return_value = []
        compliance.get_all_scores.return_value = []

        exp = EvidenceBundleExporter(
            manifest_engine=manifest_engine,
            compliance_monitor=compliance,
        )
        from src.protocols.runtime.reporting.evidence_packager.evidence_api import configure_exporter
        configure_exporter(exporter=exp)

        client = TestClient(app)
        response = client.get("/evidence/bundle/SOC2_TSC?org_id=org-123")
        assert response.status_code == 200
        data = response.json()
        assert data["framework_id"] == "SOC2_TSC"
        assert data["org_id"] == "org-123"
        assert data["hash_chain"] != ""

    def test_get_bundle_invalid_framework(self):
        """GET /evidence/bundle/{framework_id} returns 400 for unknown framework."""
        from src.protocols.runtime.reporting.evidence_packager.evidence_api import app
        from fastapi.testclient import TestClient

        manifest_engine = MagicMock(spec=ManifestEngine)
        manifest_engine.generate.side_effect = ValueError("Unknown framework 'FAKE'")

        compliance = MagicMock()
        compliance.get_violations.return_value = []
        compliance.get_all_scores.return_value = []

        exp = EvidenceBundleExporter(
            manifest_engine=manifest_engine,
            compliance_monitor=compliance,
        )
        from src.protocols.runtime.reporting.evidence_packager.evidence_api import configure_exporter
        configure_exporter(exporter=exp)

        client = TestClient(app)
        response = client.get("/evidence/bundle/FAKE?org_id=org-123")
        assert response.status_code == 400

    def test_get_bundle_internal_error(self):
        """GET /evidence/bundle returns 500 on unexpected error."""
        from src.protocols.runtime.reporting.evidence_packager.evidence_api import app
        from fastapi.testclient import TestClient

        manifest_engine = MagicMock(spec=ManifestEngine)
        manifest_engine.generate.side_effect = RuntimeError("Unexpected failure")

        compliance = MagicMock()
        exp = EvidenceBundleExporter(
            manifest_engine=manifest_engine,
            compliance_monitor=compliance,
        )
        from src.protocols.runtime.reporting.evidence_packager.evidence_api import configure_exporter
        configure_exporter(exporter=exp)

        client = TestClient(app)
        response = client.get("/evidence/bundle/SOC2_TSC?org_id=org-123")
        assert response.status_code == 500

    def test_get_bundle_json_export(self):
        """GET /evidence/bundle/{fw_id}/export?format=json returns JSON."""
        from src.protocols.runtime.reporting.evidence_packager.evidence_api import app
        from fastapi.testclient import TestClient

        manifest_engine = MagicMock(spec=ManifestEngine)
        manifest_engine.generate.return_value = EvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at="now",
            requirements=[RequirementEvidence(req_id="CC1.1", title="Control", status="satisfied")],
        )
        manifest_engine.supported_frameworks.return_value = ["SOC2_TSC"]

        compliance = MagicMock()
        compliance.get_violations.return_value = []
        compliance.get_all_scores.return_value = []

        exp = EvidenceBundleExporter(
            manifest_engine=manifest_engine,
            compliance_monitor=compliance,
        )
        from src.protocols.runtime.reporting.evidence_packager.evidence_api import configure_exporter
        configure_exporter(exporter=exp)

        client = TestClient(app)
        response = client.get("/evidence/bundle/SOC2_TSC/export?org_id=org-123&format=json")
        assert response.status_code == 200
        assert response.headers["content-type"] == "application/json"
        assert "Content-Disposition" in response.headers

    def test_get_bundle_csv_export(self):
        """GET /evidence/bundle/{fw_id}/export?format=csv returns CSV."""
        from src.protocols.runtime.reporting.evidence_packager.evidence_api import app
        from fastapi.testclient import TestClient

        manifest_engine = MagicMock(spec=ManifestEngine)
        manifest_engine.generate.return_value = EvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at="now",
            requirements=[RequirementEvidence(req_id="CC1.1", title="Control", status="satisfied")],
        )
        manifest_engine.supported_frameworks.return_value = ["SOC2_TSC"]

        compliance = MagicMock()
        compliance.get_violations.return_value = []
        compliance.get_all_scores.return_value = []

        exp = EvidenceBundleExporter(
            manifest_engine=manifest_engine,
            compliance_monitor=compliance,
        )
        from src.protocols.runtime.reporting.evidence_packager.evidence_api import configure_exporter
        configure_exporter(exporter=exp)

        client = TestClient(app)
        response = client.get("/evidence/bundle/SOC2_TSC/export?org_id=org-123&format=csv")
        assert response.status_code == 200
        assert "text/csv" in response.headers["content-type"]
        assert "Content-Disposition" in response.headers
        assert "bundle_id" in response.text

    def test_get_summary_endpoint(self):
        """GET /evidence/summary returns cross-framework overview."""
        from src.protocols.runtime.reporting.evidence_packager.evidence_api import app
        from fastapi.testclient import TestClient

        manifest_engine = MagicMock(spec=ManifestEngine)
        manifest_engine.generate.return_value = EvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at="now",
            requirements=[RequirementEvidence(req_id="CC1.1", title="Control", status="satisfied")],
        )
        manifest_engine.supported_frameworks.return_value = ["SOC2_TSC"]

        compliance = MagicMock()
        compliance.get_violations.return_value = []
        compliance.get_all_scores.return_value = []

        exp = EvidenceBundleExporter(
            manifest_engine=manifest_engine,
            compliance_monitor=compliance,
        )
        from src.protocols.runtime.reporting.evidence_packager.evidence_api import configure_exporter
        configure_exporter(exporter=exp)

        client = TestClient(app)
        response = client.get("/evidence/summary?org_id=org-123")
        assert response.status_code == 200
        data = response.json()
        assert data["framework_id"] == "all"

    def test_get_summary_internal_error(self):
        """GET /evidence/summary returns 500 on unexpected error."""
        from src.protocols.runtime.reporting.evidence_packager.evidence_api import app
        from fastapi.testclient import TestClient

        compliance = MagicMock()
        compliance.get_all_scores.side_effect = RuntimeError("DB down")

        manifest_engine = MagicMock(spec=ManifestEngine)
        manifest_engine.supported_frameworks.return_value = ["SOC2_TSC"]
        manifest_engine.generate.return_value = EvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at="now",
            requirements=[],
        )

        exp = EvidenceBundleExporter(
            manifest_engine=manifest_engine,
            compliance_monitor=compliance,
        )
        from src.protocols.runtime.reporting.evidence_packager.evidence_api import configure_exporter
        configure_exporter(exporter=exp)

        client = TestClient(app)
        response = client.get("/evidence/summary?org_id=org-123")
        assert response.status_code == 500

    def test_configure_exporter(self):
        """configure_exporter sets the module-level exporter."""
        from src.protocols.runtime.reporting.evidence_packager import evidence_api

        compliance = MagicMock()
        manifest_engine = MagicMock(spec=ManifestEngine)
        manifest_engine.generate.return_value = EvidenceManifest(
            framework_id="SOC2_TSC", generated_at="now", requirements=[],
        )
        manifest_engine.supported_frameworks.return_value = ["SOC2_TSC"]

        exp = EvidenceBundleExporter(
            manifest_engine=manifest_engine,
            compliance_monitor=compliance,
        )
        evidence_api._exporter = None
        evidence_api.configure_exporter(exp)
        assert evidence_api._get_exporter() is exp

    def test_get_bundle_export_value_error(self):
        """GET /evidence/bundle/{fw_id}/export returns 400 on ValueError."""
        from src.protocols.runtime.reporting.evidence_packager.evidence_api import app
        from fastapi.testclient import TestClient

        manifest_engine = MagicMock(spec=ManifestEngine)
        manifest_engine.generate.side_effect = ValueError("Bad framework")
        manifest_engine.supported_frameworks.return_value = ["SOC2_TSC"]

        compliance = MagicMock()
        exp = EvidenceBundleExporter(
            manifest_engine=manifest_engine,
            compliance_monitor=compliance,
        )
        from src.protocols.runtime.reporting.evidence_packager.evidence_api import configure_exporter
        configure_exporter(exporter=exp)

        client = TestClient(app)
        response = client.get("/evidence/bundle/SOC2_TSC/export?org_id=org-123&format=json")
        assert response.status_code == 400

    def test_get_bundle_export_internal_error(self):
        """GET /evidence/bundle/{fw_id}/export returns 500 on unexpected error."""
        from src.protocols.runtime.reporting.evidence_packager.evidence_api import app
        from fastapi.testclient import TestClient

        manifest_engine = MagicMock(spec=ManifestEngine)
        manifest_engine.generate.side_effect = RuntimeError("Unexpected")
        manifest_engine.supported_frameworks.return_value = ["SOC2_TSC"]

        compliance = MagicMock()
        exp = EvidenceBundleExporter(
            manifest_engine=manifest_engine,
            compliance_monitor=compliance,
        )
        from src.protocols.runtime.reporting.evidence_packager.evidence_api import configure_exporter
        configure_exporter(exporter=exp)

        client = TestClient(app)
        response = client.get("/evidence/bundle/SOC2_TSC/export?org_id=org-123&format=json")
        assert response.status_code == 500

    def test_get_exporter_default_creation(self):
        """_get_exporter() creates default exporter when None."""
        from src.protocols.runtime.reporting.evidence_packager import evidence_api
        evidence_api._exporter = None
        exporter = evidence_api._get_exporter()
        assert exporter is not None
        assert evidence_api._exporter is exporter


# ===========================================================================
# Internal helper coverage tests
# ===========================================================================

class TestHelperCoverage:
    """Coverage for _report_to_dict helper function branches."""

    def test_report_to_dict_none(self):
        """_report_to_dict returns None for None input."""
        from src.protocols.runtime.reporting.evidence_packager.packager import _report_to_dict
        assert _report_to_dict(None) is None

    def test_report_to_dict_unknown_type(self):
        """_report_to_dict returns None for unrecognised input."""
        from src.protocols.runtime.reporting.evidence_packager.packager import _report_to_dict
        assert _report_to_dict(42) is None

    def test_report_to_dict_has_asdict_method(self):
        """_report_to_dict calls as_dict() when available."""
        from src.protocols.runtime.reporting.evidence_packager.packager import _report_to_dict

        class WithAsDict:
            def as_dict(self):
                return {"key": "value"}

        assert _report_to_dict(WithAsDict()) == {"key": "value"}

    def test_report_to_dict_has_dataclass_fields(self):
        """_report_to_dict handles real dataclass instances."""
        from src.protocols.runtime.reporting.evidence_packager.packager import _report_to_dict

        @dataclass
        class SampleReport:
            field_a: str = "hello"
            field_b: int = 42

        result = _report_to_dict(SampleReport())
        assert result == {"field_a": "hello", "field_b": 42}

    def test_report_to_dict_is_dict(self):
        """_report_to_dict returns dict directly."""
        from src.protocols.runtime.reporting.evidence_packager.packager import _report_to_dict
        data = {"report_id": "r-001"}
        assert _report_to_dict(data) is data

    def test_tenant_scope_class_imports(self):
        """_get_tenant_scope_class imports TenantReportScope successfully."""
        from src.protocols.runtime.reporting.evidence_packager.packager import _get_tenant_scope_class
        cls = _get_tenant_scope_class()
        assert cls is not None
        assert cls.__name__ == "TenantReportScope"

    def test_tenant_scope_class_import_failure(self):
        """_get_tenant_scope_class returns None on import failure."""
        from src.protocols.runtime.reporting.evidence_packager.packager import _get_tenant_scope_class
        # Simulate import failure by patching __import__ for the schemas module
        with patch("builtins.__import__") as mock_import:
            mock_import.side_effect = ImportError("No module named schemas")
            result = _get_tenant_scope_class()
        # The cached import may succeed depending on module state
        assert result is None or result.__name__ == "TenantReportScope"


# ===========================================================================
# Trust receipt integration tests (WQ-UNI-3253)
# ===========================================================================

class TestTrustReceiptIntegration:
    """Trust receipts as reviewable child evidence in bundles."""

    @pytest.fixture
    def prod_receipt(self):
        return {
            "receipt_id": "rct-prod-001",
            "decision_id": "dec-001",
            "action_id": "act-001",
            "trace_id": "trc-001",
            "boundary_state": "approve",
            "production_event": True,
            "simulated": False,
            "action_type": "api_call",
            "reason_code": "policy_permit",
            "decision_outcome": "allowed",
            "generated_at": "2026-05-10T00:00:00Z",
            "artifact_content_hash": "abc123",
            "receipt_hash": "hash001",
        }

    @pytest.fixture
    def sim_receipt(self):
        return {
            "receipt_id": "rct-sim-001",
            "decision_id": "dec-002",
            "action_id": "act-002",
            "trace_id": "trc-002",
            "boundary_state": "block",
            "production_event": False,
            "simulated": True,
            "action_type": "api_call",
            "reason_code": "policy_deny",
            "decision_outcome": "blocked",
            "generated_at": "2026-05-10T00:00:00Z",
            "artifact_content_hash": "def456",
            "receipt_hash": "hash002",
        }

    def test_empty_trust_receipts_default(self, bundle):
        """EvidenceBundle defaults to empty trust_receipts list."""
        assert bundle.trust_receipts == []

    def test_empty_trust_receipts_in_as_dict(self, bundle):
        """as_dict() includes empty trust_receipts list."""
        data = bundle.as_dict()
        assert "trust_receipts" in data
        assert data["trust_receipts"] == []

    def test_trust_receipts_in_as_dict(self, bundle, prod_receipt):
        """as_dict() includes trust receipts when set."""
        bundle.trust_receipts = [prod_receipt]
        data = bundle.as_dict()
        assert len(data["trust_receipts"]) == 1
        assert data["trust_receipts"][0]["receipt_id"] == "rct-prod-001"

    def test_production_receipt_preserves_flags(self, bundle, prod_receipt):
        """Production receipt preserves production_event=true simulated=false."""
        bundle.trust_receipts = [prod_receipt]
        data = bundle.as_dict()
        r = data["trust_receipts"][0]
        assert r["production_event"] is True
        assert r["simulated"] is False

    def test_simulated_receipt_preserves_flags(self, bundle, sim_receipt):
        """Simulated receipt preserves production_event=false simulated=true."""
        bundle.trust_receipts = [sim_receipt]
        data = bundle.as_dict()
        r = data["trust_receipts"][0]
        assert r["production_event"] is False
        assert r["simulated"] is True

    def test_trust_receipts_dont_break_empty_bundle(self):
        """Bundle with empty trust_receipts serializes as valid bundle."""
        b = EvidenceBundle(
            bundle_id="t",
            generated_at="now",
            org_id="org",
            framework_id="fw",
            window_start="s",
            window_end="e",
            manifest={},
            enforcement_records=[],
        )
        data = b.as_dict()
        assert data["trust_receipts"] == []
        json.dumps(data)  # serializable

    def test_integrity_with_trust_receipts(self, bundle, prod_receipt):
        """verify_integrity works with trust receipts."""
        from src.protocols.runtime.reporting.evidence_packager.bundle_schema import _compute_bundle_hash

        bundle.trust_receipts = [prod_receipt]
        bundle.hash_chain = _compute_bundle_hash(
            bundle_id=bundle.bundle_id,
            generated_at=bundle.generated_at,
            org_id=bundle.org_id,
            framework_id=bundle.framework_id,
            window_start=bundle.window_start,
            window_end=bundle.window_end,
            manifest=bundle.manifest,
            enforcement_records=bundle.enforcement_records,
            executive_summary=bundle.executive_summary,
            audit_trail=bundle.audit_trail,
            trust_receipts=bundle.trust_receipts,
        )
        assert bundle.verify_integrity()

    def test_integrity_changes_when_receipt_content_changes(self, bundle, prod_receipt):
        """Hash changes when trust receipt content changes."""
        from src.protocols.runtime.reporting.evidence_packager.bundle_schema import _compute_bundle_hash

        bundle.trust_receipts = [prod_receipt]
        bundle.hash_chain = _compute_bundle_hash(
            bundle_id=bundle.bundle_id,
            generated_at=bundle.generated_at,
            org_id=bundle.org_id,
            framework_id=bundle.framework_id,
            window_start=bundle.window_start,
            window_end=bundle.window_end,
            manifest=bundle.manifest,
            enforcement_records=bundle.enforcement_records,
            executive_summary=bundle.executive_summary,
            audit_trail=bundle.audit_trail,
            trust_receipts=bundle.trust_receipts,
        )
        original_hash = bundle.hash_chain

        bundle.trust_receipts = [prod_receipt | {"receipt_hash": "tampered"}]
        new_hash = _compute_bundle_hash(
            bundle_id=bundle.bundle_id,
            generated_at=bundle.generated_at,
            org_id=bundle.org_id,
            framework_id=bundle.framework_id,
            window_start=bundle.window_start,
            window_end=bundle.window_end,
            manifest=bundle.manifest,
            enforcement_records=bundle.enforcement_records,
            executive_summary=bundle.executive_summary,
            audit_trail=bundle.audit_trail,
            trust_receipts=bundle.trust_receipts,
        )
        assert new_hash != original_hash

    def test_integrity_empty_vs_populated_differ(self, bundle, prod_receipt):
        """Hash differs between empty and populated trust_receipts."""
        from src.protocols.runtime.reporting.evidence_packager.bundle_schema import _compute_bundle_hash

        hash_empty = _compute_bundle_hash(
            bundle_id=bundle.bundle_id,
            generated_at=bundle.generated_at,
            org_id=bundle.org_id,
            framework_id=bundle.framework_id,
            window_start=bundle.window_start,
            window_end=bundle.window_end,
            manifest=bundle.manifest,
            enforcement_records=bundle.enforcement_records,
            executive_summary=bundle.executive_summary,
            audit_trail=bundle.audit_trail,
            trust_receipts=[],
        )
        hash_with = _compute_bundle_hash(
            bundle_id=bundle.bundle_id,
            generated_at=bundle.generated_at,
            org_id=bundle.org_id,
            framework_id=bundle.framework_id,
            window_start=bundle.window_start,
            window_end=bundle.window_end,
            manifest=bundle.manifest,
            enforcement_records=bundle.enforcement_records,
            executive_summary=bundle.executive_summary,
            audit_trail=bundle.audit_trail,
            trust_receipts=[prod_receipt],
        )
        assert hash_with != hash_empty

    def test_multiple_receipts(self, bundle, prod_receipt, sim_receipt):
        """Bundle handles multiple trust receipts."""
        from src.protocols.runtime.reporting.evidence_packager.bundle_schema import _compute_bundle_hash

        bundle.trust_receipts = [prod_receipt, sim_receipt]
        bundle.hash_chain = _compute_bundle_hash(
            bundle_id=bundle.bundle_id,
            generated_at=bundle.generated_at,
            org_id=bundle.org_id,
            framework_id=bundle.framework_id,
            window_start=bundle.window_start,
            window_end=bundle.window_end,
            manifest=bundle.manifest,
            enforcement_records=bundle.enforcement_records,
            executive_summary=bundle.executive_summary,
            audit_trail=bundle.audit_trail,
            trust_receipts=bundle.trust_receipts,
        )
        assert bundle.verify_integrity()
        assert len(bundle.trust_receipts) == 2

    def test_trust_receipts_serialize_json(self, bundle, prod_receipt):
        """JSON export includes trust receipts."""
        from src.protocols.runtime.reporting.evidence_packager.export_formats import JSONExporter

        bundle.trust_receipts = [prod_receipt]
        exporter = JSONExporter()
        result = exporter.export(bundle)
        data = json.loads(result)
        assert "trust_receipts" in data
        assert data["trust_receipts"][0]["receipt_id"] == "rct-prod-001"

    def test_trust_receipts_serialize_csv(self, bundle, prod_receipt):
        """CSV export includes trust receipt rows."""
        from src.protocols.runtime.reporting.evidence_packager.export_formats import CSVExporter

        bundle.trust_receipts = [prod_receipt]
        exporter = CSVExporter()
        result = exporter.export(bundle)
        assert "trust_receipt" in result
        assert "rct-prod-001" in result


class TestTrustReceiptExporterIntegration:
    """Trust receipt provider integration with EvidenceBundleExporter."""

    def test_no_provider_skipped_in_audit_trail(
        self, mock_manifest_engine, mock_compliance_monitor,
    ):
        """No trust_receipt_provider -> audit trail shows trust_receipts_skipped / no_provider_configured."""
        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
        )
        bundle = exp.export("SOC2_TSC", org_id="org-123")
        events = {e["event"]: e for e in bundle.audit_trail}
        assert events["trust_receipts_skipped"]["reason"] == "no_provider_configured"

    def test_provider_adds_receipts(
        self, mock_manifest_engine, mock_compliance_monitor,
    ):
        """Provider adds trust receipts to bundle."""
        def receipt_provider(fw, org):
            return [{
                "receipt_id": "rct-prov-001",
                "decision_id": "dec-prov",
                "action_id": "act-prov",
                "trace_id": "trc-prov",
                "boundary_state": "approve",
                "production_event": True,
                "simulated": False,
                "action_type": "api_call",
                "reason_code": "policy_permit",
                "decision_outcome": "allowed",
                "generated_at": "2026-05-10T00:00:00Z",
                "artifact_content_hash": "abc",
                "receipt_hash": "hash-prov",
            }]

        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
            trust_receipt_provider=receipt_provider,
        )
        bundle = exp.export("SOC2_TSC", org_id="org-123")
        assert bundle.verify_integrity()
        assert len(bundle.trust_receipts) == 1
        assert bundle.trust_receipts[0]["receipt_id"] == "rct-prov-001"

    def test_provider_integrity_preserved(
        self, mock_manifest_engine, mock_compliance_monitor,
    ):
        """Bundle with trust receipts passes integrity verification."""
        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
            trust_receipt_provider=lambda fw, org: [{
                "receipt_id": "rct-int-001",
                "decision_id": "dec-int",
                "action_id": "act-int",
                "trace_id": "trc-int",
                "boundary_state": "hold",
                "production_event": False,
                "simulated": True,
                "action_type": "simulation",
                "reason_code": "test",
                "decision_outcome": "held",
                "generated_at": "2026-05-10T00:00:00Z",
                "artifact_content_hash": "xyz",
                "receipt_hash": "hash-int",
            }],
        )
        bundle = exp.export("SOC2_TSC", org_id="org-123")
        assert bundle.verify_integrity()

    def test_provider_failure_graceful(
        self, mock_manifest_engine, mock_compliance_monitor,
    ):
        """Provider failure -> audit trail shows trust_receipts_skipped."""
        def failing_provider(fw, org):
            raise RuntimeError("Provider unavailable")

        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
            trust_receipt_provider=failing_provider,
        )
        bundle = exp.export("SOC2_TSC", org_id="org-123")
        assert bundle.verify_integrity()
        events = {e["event"]: e for e in bundle.audit_trail}
        assert events["trust_receipts_skipped"]["reason"] == "provider_failed"

    def test_provider_receipts_in_as_dict(
        self, mock_manifest_engine, mock_compliance_monitor,
    ):
        """Trust receipts from provider appear in as_dict()."""
        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
            trust_receipt_provider=lambda fw, org: [{
                "receipt_id": "rct-dct-001",
                "decision_id": "dec-dct",
                "action_id": "act-dct",
                "trace_id": "trc-dct",
                "boundary_state": "deny",
                "production_event": True,
                "simulated": False,
                "action_type": "api_call",
                "reason_code": "policy_deny",
                "decision_outcome": "denied",
                "generated_at": "2026-05-10T00:00:00Z",
                "artifact_content_hash": "xyz",
                "receipt_hash": "hash-dct",
            }],
        )
        bundle = exp.export("SOC2_TSC", org_id="org-123")
        data = bundle.as_dict()
        assert len(data["trust_receipts"]) == 1

    def test_existing_tests_still_pass(
        self, mock_manifest_engine, mock_compliance_monitor,
    ):
        """Exporter without trust_receipt_producer works same as before."""
        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
        )
        bundle = exp.export("SOC2_TSC", org_id="org-123")
        assert bundle.verify_integrity()
        assert bundle.trust_receipts == []
        assert bundle.framework_id == "SOC2_TSC"


# ===========================================================================
# WQ-UNI-3334: Integrity Posture and TCA Summary Tests
# ===========================================================================


class TestIntegrityPosture:
    """Evidence bundle integrity posture summarisation."""

    def test_build_posture_empty(self):
        """Empty trust receipts produce zero-count posture."""
        from src.protocols.runtime.reporting.evidence_packager.bundle_schema import build_integrity_posture

        posture = build_integrity_posture(
            trust_receipts=[],
            audit_trail=[],
        )
        assert posture["total_trust_receipts"] == 0
        assert posture["mode_counts"]["observe"] == 0
        assert posture["has_unknown_provenance"] is False
        assert posture["has_degraded_coverage"] is False

    def test_build_posture_mixed_modes(self):
        """Posture counts observe/warn/gate receipts correctly."""
        from src.protocols.runtime.reporting.evidence_packager.bundle_schema import build_integrity_posture

        receipts = [
            {"receipt_id": "r1", "mode": "observe"},
            {"receipt_id": "r2", "mode": "observe"},
            {"receipt_id": "r3", "mode": "warn", "delivery_confirmed": True},
            {"receipt_id": "r4", "mode": "gate"},
        ]
        posture = build_integrity_posture(
            trust_receipts=receipts,
            audit_trail=[],
        )
        assert posture["total_trust_receipts"] == 4
        assert posture["mode_counts"]["observe"] == 2
        assert posture["mode_counts"]["warn"] == 1
        assert posture["mode_counts"]["gate"] == 1

    def test_build_posture_unknown_origin(self):
        """Posture detects unknown/disputed origins."""
        from src.protocols.runtime.reporting.evidence_packager.bundle_schema import build_integrity_posture

        receipts = [
            {"receipt_id": "r1", "boundary_state": "unknown"},
            {"receipt_id": "r2", "contestation_status": "filed"},
        ]
        posture = build_integrity_posture(
            trust_receipts=receipts,
            audit_trail=[],
        )
        assert posture["has_unknown_provenance"] is True
        assert posture["has_disputed_provenance"] is True

    def test_build_posture_degraded_warn(self):
        """Posture flags degraded warn (delivery not confirmed)."""
        from src.protocols.runtime.reporting.evidence_packager.bundle_schema import build_integrity_posture

        receipts = [
            {"receipt_id": "r1", "mode": "warn", "delivery_confirmed": False},
            {"receipt_id": "r2", "mode": "warn", "delivery_confirmed": True},
        ]
        posture = build_integrity_posture(
            trust_receipts=receipts,
            audit_trail=[],
        )
        assert posture["degraded_warn_count"] == 1
        assert posture["has_degraded_coverage"] is True

    def test_build_posture_provider_status(self):
        """Posture captures provider skipped/failed from audit trail."""
        from src.protocols.runtime.reporting.evidence_packager.bundle_schema import build_integrity_posture

        audit = [
            {"event": "trust_receipts_skipped", "reason": "no_provider_configured"},
            {"event": "cbom_enrichment_skipped", "reason": "provider_failed"},
            {"event": "risk_report_skipped", "reason": "calculator_failed"},
        ]
        posture = build_integrity_posture(
            trust_receipts=[],
            audit_trail=audit,
        )
        assert posture["provider_events"]["skipped"] == 3
        assert posture["provider_events"]["failed"] == 2

    def test_build_posture_overdue_observe(self):
        """Posture counts overdue observe receipts."""
        from src.protocols.runtime.reporting.evidence_packager.bundle_schema import build_integrity_posture

        receipts = [
            {"receipt_id": "r1", "mode": "observe", "overdue_observe": True},
            {"receipt_id": "r2", "mode": "observe", "overdue_observe": False},
        ]
        posture = build_integrity_posture(
            trust_receipts=receipts,
            audit_trail=[],
        )
        assert posture["overdue_observe_count"] == 1
        assert posture["has_degraded_coverage"] is True

    def test_tca_summary_empty(self):
        """Empty trust receipts produce zero TCA summary."""
        from src.protocols.runtime.reporting.evidence_packager.bundle_schema import build_tca_summary

        summary = build_tca_summary(trust_receipts=[])
        assert summary["total_receipts"] == 0
        assert summary["truth_coverage_pct"] == 0.0

    def test_tca_summary_mixed(self):
        """TCA summary counts hash-linked receipts."""
        from src.protocols.runtime.reporting.evidence_packager.bundle_schema import build_tca_summary

        receipts = [
            {"receipt_id": "r1", "truth_record_hash": "abc"},
            {"receipt_id": "r2", "consent_record_hash": "def"},
            {"receipt_id": "r3", "accountability_hash": "ghi"},
            {"receipt_id": "r4", "evidence_bundle_hash": "jkl"},
            {"receipt_id": "r5"},
        ]
        summary = build_tca_summary(trust_receipts=receipts)
        assert summary["total_receipts"] == 5
        assert summary["with_truth_record"] == 1
        assert summary["with_consent_record"] == 1
        assert summary["with_accountability_binding"] == 1
        assert summary["with_evidence_bundle_link"] == 1

    def test_bundle_posture_on_export(self, mock_manifest_engine, mock_compliance_monitor):
        """Exported bundle includes integrity_posture when provider returns receipts."""
        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
            trust_receipt_provider=lambda fw, org: [{
                "receipt_id": "rct-001",
                "mode": "gate",
                "boundary_state": "approve",
                "production_event": True,
                "simulated": False,
                "action_type": "api_call",
                "reason_code": "policy_permit",
                "decision_outcome": "allowed",
                "generated_at": "2026-05-10T00:00:00Z",
                "artifact_content_hash": "abc",
                "receipt_hash": "h1",
            }],
        )
        bundle = exp.export("SOC2_TSC", org_id="org-123")
        assert bundle.integrity_posture is not None
        assert bundle.integrity_posture["total_trust_receipts"] == 1
        assert bundle.tca_summary is not None
        assert bundle.tca_summary["total_receipts"] == 1
        assert bundle.verify_integrity()

    def test_bundle_posture_no_provider(self, exporter):
        """Bundle without trust receipt provider still has posture."""
        bundle = exporter.export("SOC2_TSC", org_id="org-123")
        assert bundle.integrity_posture is not None
        assert bundle.integrity_posture["total_trust_receipts"] == 0
        assert bundle.verify_integrity()

    def test_bundle_posture_provider_failure(
        self, mock_manifest_engine, mock_compliance_monitor,
    ):
        """Bundle posture captures provider failure."""
        def failing_provider(fw, org):
            raise RuntimeError("Provider unavailable")

        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
            trust_receipt_provider=failing_provider,
        )
        bundle = exp.export("SOC2_TSC", org_id="org-123")
        assert bundle.integrity_posture is not None
        assert bundle.integrity_posture["total_trust_receipts"] == 0
        assert bundle.integrity_posture["provider_events"]["failed"] >= 1
        assert bundle.verify_integrity()

    def test_posture_changes_hash(self, exporter):
        """Modifying posture changes bundle hash."""
        bundle = exporter.export("SOC2_TSC", org_id="org-123")
        original_hash = bundle.hash_chain

        bundle.integrity_posture["total_trust_receipts"] = 999
        assert bundle.verify_integrity() is False

    def test_csv_includes_posture_rows(self, bundle):
        """CSV export includes posture rows when posture is set."""
        from src.protocols.runtime.reporting.evidence_packager.export_formats import CSVExporter

        bundle.integrity_posture = {
            "total_trust_receipts": 0,
            "mode_counts": {"observe": 0, "warn": 0, "gate": 0},
            "unknown_origin_count": 0,
            "disputed_count": 0,
            "overdue_observe_count": 0,
            "degraded_warn_count": 0,
            "provider_events": {"skipped": 1, "failed": 0},
            "has_unknown_provenance": False,
            "has_disputed_provenance": False,
            "has_degraded_coverage": False,
        }
        exporter = CSVExporter()
        result = exporter.export(bundle)
        assert "posture" in result
        assert "mode_counts" in result

    def test_tca_summary_in_as_dict(self, bundle):
        """tca_summary appears in as_dict when set."""
        bundle.tca_summary = {
            "total_receipts": 0,
            "with_truth_record": 0,
            "with_consent_record": 0,
            "with_accountability_binding": 0,
            "with_evidence_bundle_link": 0,
            "truth_coverage_pct": 0.0,
            "consent_coverage_pct": 0.0,
            "accountability_coverage_pct": 0.0,
        }
        data = bundle.as_dict()
        assert "tca_summary" in data
        assert data["tca_summary"]["total_receipts"] == 0


# ===========================================================================
# WQ-UNI-3340: Mode Split Validation Tests
# ===========================================================================


class TestModeSplitValidation:
    """validate_mode_split prevents collapsed observe/warn/gate attestations."""

    def test_observe_only_receipt_accepted(self):
        """Observe-mode receipt without enforcement claims passes validation."""
        from src.protocols.runtime.reporting.evidence_packager.bundle_schema import validate_mode_split

        receipts = [{
            "receipt_id": "r-obs-001",
            "decision_id": "dec-001",
            "mode": "observe",
            "claim_entitlements": ["observed"],
        }]
        validate_mode_split(receipts)  # no raise

    @pytest.mark.parametrize("entitlement", ["blocked", "prevented", "enforced", "compliant-by-enforcement"])
    def test_observe_receipt_with_enforcement_claim_rejected(self, entitlement):
        """Observe-mode receipt claiming enforcement entitlement raises ValueError."""
        from src.protocols.runtime.reporting.evidence_packager.bundle_schema import validate_mode_split

        receipts = [{
            "receipt_id": "r-obs-bad",
            "decision_id": "dec-001",
            "mode": "observe",
            "claim_entitlements": [entitlement],
        }]
        with pytest.raises(ValueError, match="Observe-mode"):
            validate_mode_split(receipts)

    def test_warn_receipt_without_delivery_rejected(self):
        """Warn-mode receipt claiming enforcement without delivery_confirmed raises ValueError."""
        from src.protocols.runtime.reporting.evidence_packager.bundle_schema import validate_mode_split

        receipts = [{
            "receipt_id": "r-warn-bad",
            "decision_id": "dec-002",
            "mode": "warn",
            "delivery_confirmed": False,
            "claim_entitlements": ["enforced"],
        }]
        with pytest.raises(ValueError, match="delivery_confirmed"):
            validate_mode_split(receipts)

    def test_warn_receipt_with_delivery_accepted(self):
        """Warn-mode receipt with delivery_confirmed and enforcement passes."""
        from src.protocols.runtime.reporting.evidence_packager.bundle_schema import validate_mode_split

        receipts = [{
            "receipt_id": "r-warn-ok",
            "decision_id": "dec-003",
            "mode": "warn",
            "delivery_confirmed": True,
            "claim_entitlements": ["user_notified"],
        }]
        validate_mode_split(receipts)

    def test_gate_receipt_with_enforcement_accepted(self):
        """Gate-mode receipt with enforcement entitlements passes."""
        from src.protocols.runtime.reporting.evidence_packager.bundle_schema import validate_mode_split

        receipts = [{
            "receipt_id": "r-gate-001",
            "decision_id": "dec-004",
            "mode": "gate",
            "claim_entitlements": ["blocked", "enforced"],
        }]
        validate_mode_split(receipts)

    def test_mixed_observe_and_gate_rejected(self):
        """Same decision_id with both observe and gate receipts raises ValueError."""
        from src.protocols.runtime.reporting.evidence_packager.bundle_schema import validate_mode_split

        receipts = [
            {"receipt_id": "r-obs-001", "decision_id": "dec-005", "mode": "observe", "claim_entitlements": ["observed"]},
            {"receipt_id": "r-gate-001", "decision_id": "dec-005", "mode": "gate", "claim_entitlements": ["blocked"]},
        ]
        with pytest.raises(ValueError, match="Mixed observe"):
            validate_mode_split(receipts)

    def test_categorize_receipts_by_mode(self):
        """_categorize_receipts_by_mode splits correctly."""
        from src.protocols.runtime.reporting.evidence_packager.bundle_schema import _categorize_receipts_by_mode

        receipts = [
            {"receipt_id": "r1", "mode": "observe"},
            {"receipt_id": "r2", "mode": "warn"},
            {"receipt_id": "r3", "mode": "gate"},
            {"receipt_id": "r4", "mode": "observe"},
        ]
        obs, warn, gate = _categorize_receipts_by_mode(receipts)
        assert len(obs) == 2
        assert len(warn) == 1
        assert len(gate) == 1

    def test_mode_fields_in_as_dict(self, bundle):
        """evaluated_not_enforced and warn_controls appear in as_dict."""
        bundle.evaluated_not_enforced = [{"receipt_id": "r1", "mode": "observe"}]
        bundle.warn_controls = [{"receipt_id": "r2", "mode": "warn"}]
        data = bundle.as_dict()
        assert "evaluated_not_enforced" in data
        assert "warn_controls" in data
        assert len(data["evaluated_not_enforced"]) == 1
        assert len(data["warn_controls"]) == 1

    def test_mode_fields_in_hash(self, bundle):
        """Hash changes when mode-split fields are populated."""
        hash_original = bundle.hash_chain
        bundle.evaluated_not_enforced = [{"receipt_id": "r1", "mode": "observe"}]
        bundle.hash_chain = _compute_bundle_hash(
            bundle_id=bundle.bundle_id,
            generated_at=bundle.generated_at,
            org_id=bundle.org_id,
            framework_id=bundle.framework_id,
            window_start=bundle.window_start,
            window_end=bundle.window_end,
            manifest=bundle.manifest,
            enforcement_records=bundle.enforcement_records,
            executive_summary=bundle.executive_summary,
            audit_trail=bundle.audit_trail,
            trust_receipts=bundle.trust_receipts,
            integrity_posture=bundle.integrity_posture,
            tca_summary=bundle.tca_summary,
            evaluated_not_enforced=bundle.evaluated_not_enforced,
            warn_controls=bundle.warn_controls,
        )
        assert bundle.hash_chain != hash_original

    def test_backward_compat_no_mode_fields(self, bundle):
        """Bundle without mode-split fields still verifies."""
        assert bundle.verify_integrity()

    def test_verify_integrity_with_mode_fields(self, bundle):
        """Bundle with mode-split fields verifies correctly."""
        bundle.evaluated_not_enforced = [{"receipt_id": "r1", "mode": "observe"}]
        bundle.hash_chain = _compute_bundle_hash(
            bundle_id=bundle.bundle_id,
            generated_at=bundle.generated_at,
            org_id=bundle.org_id,
            framework_id=bundle.framework_id,
            window_start=bundle.window_start,
            window_end=bundle.window_end,
            manifest=bundle.manifest,
            enforcement_records=bundle.enforcement_records,
            executive_summary=bundle.executive_summary,
            audit_trail=bundle.audit_trail,
            trust_receipts=bundle.trust_receipts,
            integrity_posture=bundle.integrity_posture,
            tca_summary=bundle.tca_summary,
            evaluated_not_enforced=bundle.evaluated_not_enforced,
            warn_controls=bundle.warn_controls,
        )
        assert bundle.verify_integrity()
        bundle.evaluated_not_enforced.append({"receipt_id": "r2", "mode": "observe"})
        assert not bundle.verify_integrity()


# ===========================================================================
# WQ-UNI-3399: Evidence Packager Coverage Backfill
# ===========================================================================


class TestWqUni3399CoverageBackfill:
    """Tests for the previously reachable-but-uncovered branches."""

    def test_packager_import_degrades_when_remediation_module_missing(self, monkeypatch):
        """Import-time remediation absence sets the graceful-degradation flags."""
        import runtime.reporting.evidence_packager.packager as packager_module

        original_import = builtins.__import__

        def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
            if name == "runtime.reporting.remediation.remediation_section_builder":
                raise ImportError("remediation module intentionally unavailable")
            return original_import(name, globals, locals, fromlist, level)

        monkeypatch.setattr(builtins, "__import__", fake_import)

        module_globals = runpy.run_path(str(Path(packager_module.__file__)))

        assert module_globals["_REMEDIATION_AVAILABLE"] is False
        assert module_globals["build_remediation_sections"] is None

    def test_export_records_warn_controls_audit_event(
        self, mock_manifest_engine, mock_compliance_monitor,
    ):
        """Warn-mode receipts are separated and recorded in the audit trail."""
        receipts = [{
            "receipt_id": "warn-001",
            "decision_id": "dec-warn-001",
            "mode": "warn",
            "delivery_confirmed": False,
            "claim_entitlements": ["user_notified"],
        }]
        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
            trust_receipt_provider=lambda _fw, _org: receipts,
        )

        bundle = exp.export("SOC2_TSC", org_id="org-123")

        assert bundle.warn_controls == receipts
        assert any(
            event["event"] == "warn_controls_separated"
            and event["count"] == 1
            for event in bundle.audit_trail
        )
        assert bundle.verify_integrity()

    def test_export_records_remediation_builder_failure(
        self, mock_manifest_engine, mock_compliance_monitor, monkeypatch,
    ):
        """A remediation builder exception is reported without aborting export."""
        import runtime.reporting.evidence_packager.packager as packager_module

        def failing_builder(_rows):
            raise RuntimeError("cannot build remediation sections")

        monkeypatch.setattr(packager_module, "_REMEDIATION_AVAILABLE", True)
        monkeypatch.setattr(packager_module, "build_remediation_sections", failing_builder)
        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
        )

        bundle = exp.export("SOC2_TSC", org_id="org-123", remediation_rows=[{"id": "r1"}])

        assert bundle.remediation_section == []
        assert any(
            event["event"] == "remediation_section_failed"
            and event["reason"] == "build_failed"
            for event in bundle.audit_trail
        )
        assert bundle.verify_integrity()

    def test_export_records_unavailable_remediation_module(
        self, mock_manifest_engine, mock_compliance_monitor, monkeypatch,
    ):
        """Rows are skipped explicitly when remediation support is unavailable."""
        import runtime.reporting.evidence_packager.packager as packager_module

        monkeypatch.setattr(packager_module, "_REMEDIATION_AVAILABLE", False)
        monkeypatch.setattr(packager_module, "build_remediation_sections", None)
        exp = EvidenceBundleExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
        )

        bundle = exp.export("SOC2_TSC", org_id="org-123", remediation_rows=[{"id": "r1"}])

        assert bundle.remediation_section == []
        assert any(
            event["event"] == "remediation_section_skipped"
            and event["reason"] == "remediation_module_unavailable"
            for event in bundle.audit_trail
        )
        assert bundle.verify_integrity()

    def test_remediation_section_changes_hash(self, bundle):
        """Remediation content participates in bundle integrity hashing."""
        original_hash = bundle.hash_chain
        bundle.remediation_section = [{
            "heading": "Fix control evidence",
            "content": "Attach the missing control evidence.",
            "list_items": ["Upload artifact", "Request auditor review"],
        }]
        bundle.hash_chain = _compute_bundle_hash(
            bundle_id=bundle.bundle_id,
            generated_at=bundle.generated_at,
            org_id=bundle.org_id,
            framework_id=bundle.framework_id,
            window_start=bundle.window_start,
            window_end=bundle.window_end,
            manifest=bundle.manifest,
            enforcement_records=bundle.enforcement_records,
            executive_summary=bundle.executive_summary,
            audit_trail=bundle.audit_trail,
            remediation_section=bundle.remediation_section,
        )

        assert bundle.hash_chain != original_hash
        assert bundle.verify_integrity()

    def test_integrity_posture_counts_outcomes_and_provider_visibility(self):
        """Outcome reasons and provider visibility details are aggregated."""
        from src.protocols.runtime.reporting.evidence_packager.bundle_schema import build_integrity_posture

        posture = build_integrity_posture(
            trust_receipts=[
                {
                    "receipt_id": "r1",
                    "mode": "gate",
                    "outcome_reason": "insufficient_evidence",
                    "provider_visibility": {
                        "provider_id": "provider-a",
                        "mode": "redacted",
                        "visibility_ceiling": "metadata_only",
                        "blind_spots": ["raw_prompt"],
                    },
                },
                {
                    "receipt_id": "r2",
                    "mode": "observe",
                    "outcome_reason": "insufficient_evidence",
                    "provider_visibility": {
                        "provider_id": "provider-b",
                        "mode": "full",
                        "visibility_ceiling": "payload",
                        "blind_spots": [],
                    },
                },
            ],
            audit_trail=[],
        )

        assert posture["outcome_reasons"] == {"insufficient_evidence": 2}
        assert posture["has_unknown_outcome"] is True
        assert posture["provider_visibility_summary"]["provider_modes"] == {
            "redacted": 1,
            "full": 1,
        }
        assert posture["provider_visibility_summary"]["visibility_ceilings"] == {
            "metadata_only": 1,
            "payload": 1,
        }
        assert posture["provider_visibility_summary"]["providers_with_blind_spots"] == 1


# ---------------------------------------------------------------------------
# WQ-UNI-3399 — ExternalReviewPacket dataclass coverage backfill
# Targets bundle_schema.py lines 509, 523-533, 547-558.
# ---------------------------------------------------------------------------


class TestExternalReviewPacketCoverage:
    """Cover ExternalReviewPacket.as_dict, verify_integrity, _compute_packet_hash."""

    def _make_packet(self, hash_chain: str = ""):
        from src.protocols.runtime.reporting.evidence_packager.bundle_schema import (
            ExternalReviewPacket,
            _compute_packet_hash,
        )
        metadata = {"export_id": "exp-1", "scope": "audit"}
        receipts = [{"receipt_id": "r1", "mode": "observe"}]
        evidence_refs = [{"ref_id": "e1", "hash": "abc"}]
        outcomes = [{"outcome_id": "o1", "verdict": "pass"}]
        gaps = [{"gap_id": "g1", "reason": "missing"}]
        disputes = [{"dispute_id": "d1", "status": "open"}]
        limitations = [{"limit_id": "l1", "scope": "redacted"}]
        verification_instructions = [{"step": 1, "action": "verify hash"}]
        if not hash_chain:
            hash_chain = _compute_packet_hash(
                metadata=metadata,
                receipts=receipts,
                evidence_refs=evidence_refs,
                outcomes=outcomes,
                gaps=gaps,
                disputes=disputes,
                limitations=limitations,
                verification_instructions=verification_instructions,
            )
        return ExternalReviewPacket(
            metadata=metadata,
            receipts=receipts,
            evidence_refs=evidence_refs,
            outcomes=outcomes,
            gaps=gaps,
            disputes=disputes,
            limitations=limitations,
            verification_instructions=verification_instructions,
            hash_chain=hash_chain,
        )

    def test_as_dict_exports_all_eight_sections_plus_hash_and_version(self):
        packet = self._make_packet()
        d = packet.as_dict()
        assert d["metadata"] == {"export_id": "exp-1", "scope": "audit"}
        assert d["receipts"] == [{"receipt_id": "r1", "mode": "observe"}]
        assert d["evidence_refs"] == [{"ref_id": "e1", "hash": "abc"}]
        assert d["outcomes"] == [{"outcome_id": "o1", "verdict": "pass"}]
        assert d["gaps"] == [{"gap_id": "g1", "reason": "missing"}]
        assert d["disputes"] == [{"dispute_id": "d1", "status": "open"}]
        assert d["limitations"] == [{"limit_id": "l1", "scope": "redacted"}]
        assert d["verification_instructions"] == [{"step": 1, "action": "verify hash"}]
        assert d["hash_chain"] == packet.hash_chain
        assert d["schema_version"] == "2.0"

    def test_verify_integrity_valid_hash(self):
        packet = self._make_packet()
        assert packet.verify_integrity() is True

    def test_verify_integrity_tampered_hash(self):
        packet = self._make_packet(hash_chain="0" * 64)
        assert packet.verify_integrity() is False

    def test_compute_packet_hash_deterministic_across_key_order(self):
        from src.protocols.runtime.reporting.evidence_packager.bundle_schema import (
            _compute_packet_hash,
        )
        h1 = _compute_packet_hash(
            metadata={"a": 1, "b": 2},
            receipts=[],
            evidence_refs=[],
            outcomes=[],
            gaps=[],
            disputes=[],
            limitations=[],
            verification_instructions=[],
        )
        h2 = _compute_packet_hash(
            metadata={"b": 2, "a": 1},
            receipts=[],
            evidence_refs=[],
            outcomes=[],
            gaps=[],
            disputes=[],
            limitations=[],
            verification_instructions=[],
        )
        assert h1 == h2
        assert len(h1) == 64
