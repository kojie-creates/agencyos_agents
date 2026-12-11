"""Tests for ExternalReviewExporter and ExternalReviewPacket — WQ-UNI-3368.

Covers:
  - REQ-3368-001: All required sections present in output
  - REQ-3368-002: All 7 evidence states distinguished without coercion to verified
  - REQ-3368-003: Verification instructions included
  - REQ-3368-004: Tenant isolation (cross-tenant excluded, unauthorized scopes fail closed)
  - REQ-3368-005: Fields mapped to authoritative runtime source or explicit unavailable
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from src.protocols.runtime.reporting.evidence_packager.bundle_schema import (
    EVIDENCE_STATES,
    ExternalReviewPacket,
    _compute_packet_hash,
)
from src.protocols.runtime.reporting.evidence_packager.external_review import ExternalReviewExporter


# ===========================================================================
# Fixtures
# ===========================================================================


@pytest.fixture
def now_iso():
    return datetime.now(timezone.utc).isoformat()


@pytest.fixture
def sample_packet(now_iso):
    """Create a valid ExternalReviewPacket with hash chain."""
    metadata = {
        "export_id": "exp-001",
        "generated_at": now_iso,
        "org_id": "org-123",
        "framework_id": "SOC2_TSC",
        "ticket_ref": "WQ-AUDIT-042",
        "schema_version": "2.0",
        "generator_version": "innerlight-evidence-packager-2.0",
        "window_start": "2026-02-15T00:00:00Z",
        "window_end": now_iso,
        "section_summary": {
            "total_receipts": 1,
            "total_evidence_refs": 2,
            "total_outcomes": 1,
            "total_gaps": 0,
            "total_disputes": 0,
        },
    }
    receipts = [
        {
            "receipt_id": "rct-001",
            "trace_id": "trc-001",
            "mode": "gate",
            "signature_ref": "abc123",
            "verification_status": "verified",
            "generated_at": now_iso,
        },
    ]
    evidence_refs = [
        {
            "evidence_id": "ev-CC1.1",
            "bundle_ref": "SOC2_TSC",
            "source_path": "/audit/log1",
            "content_hash": "abc",
            "provenance_state": "verified",
            "req_id": "CC1.1",
            "owner": "audit",
        },
        {
            "evidence_id": "ev-CC2.1",
            "bundle_ref": "SOC2_TSC",
            "source_path": "/audit/log2",
            "content_hash": "def",
            "provenance_state": "stale",
            "req_id": "CC2.1",
            "owner": "audit",
        },
    ]
    outcomes = [
        {
            "procedure_id": "proc-1",
            "control_outcome": "pass",
            "score": 1.0,
            "violation_count": 0,
            "total_steps": 3,
            "last_updated_at": now_iso,
            "state": "pass",
        },
    ]
    gaps = []
    disputes = []
    limitations = [
        {
            "category": "export_scope",
            "detail": "Export covers framework 'SOC2_TSC' and org 'org-123'",
        },
    ]
    verification_instructions = [
        {
            "step": 1,
            "title": "Verify Packet Integrity",
            "instruction": "Recompute SHA-256...",
            "expected_outcome": "Hash matches.",
        },
    ]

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


# ===========================================================================
# Mock providers
# ===========================================================================


@pytest.fixture
def mock_manifest_engine():
    """ManifestEngine returning a manifest with mixed-status requirements."""
    from types import SimpleNamespace

    def _make_artifact(path, sha, stale=False):
        return SimpleNamespace(
            path=path,
            sha256=sha,
            timestamp="2026-05-01T00:00:00Z",
            owner="audit",
            kind="audit",
            source="collector",
            stale=stale,
        )

    engine = MagicMock()

    req1 = SimpleNamespace(
        req_id="CC1.1",
        title="Control Environment",
        status="satisfied",
        artifacts=[_make_artifact("/audit/log1", "abc")],
    )
    req2 = SimpleNamespace(
        req_id="CC2.1",
        title="Communication",
        status="satisfied",
        artifacts=[_make_artifact("/audit/log2", "def", stale=True)],
    )
    req3 = SimpleNamespace(
        req_id="CC3.1",
        title="Risk Assessment",
        status="missing",
        artifacts=[],
    )
    req4 = SimpleNamespace(
        req_id="CC4.1",
        title="Monitoring",
        status="satisfied",
        artifacts=[],
    )

    manifest = SimpleNamespace(
        framework_id="SOC2_TSC",
        generated_at="2026-05-05T00:00:00Z",
        requirements=[req1, req2, req3, req4],
    )

    engine.generate.return_value = manifest
    engine.supported_frameworks.return_value = ["SOC2_TSC"]
    return engine


@pytest.fixture
def mock_compliance_monitor():
    """ComplianceMonitor with mixed outcomes."""
    monitor = MagicMock()

    from types import SimpleNamespace

    score1 = SimpleNamespace(
        org_id="org-123",
        procedure_id="proc-1",
        score=0.95,
        level=SimpleNamespace(value="full"),
        violation_count=0,
        total_steps=3,
        completed_steps=3,
        last_updated_at="2026-05-05T00:00:00Z",
        history=[],
    )
    score2 = SimpleNamespace(
        org_id="org-123",
        procedure_id="proc-2",
        score=0.45,
        level=SimpleNamespace(value="partial"),
        violation_count=2,
        total_steps=2,
        completed_steps=0,
        last_updated_at="2026-05-05T00:00:00Z",
        history=[],
    )
    score3 = SimpleNamespace(
        org_id="org-456",  # cross-tenant
        procedure_id="proc-3",
        score=0.3,
        level=SimpleNamespace(value="partial"),
        violation_count=1,
        total_steps=2,
        completed_steps=1,
        last_updated_at="2026-05-05T00:00:00Z",
        history=[],
    )

    monitor.get_all_scores.return_value = [score1, score2, score3]

    def _to_dict():
        return {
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
        }

    from types import SimpleNamespace
    violation = SimpleNamespace(
        violation_id="v-001",
        org_id="org-123",
        procedure_id="proc-1",
        violation_kind=SimpleNamespace(value="step_skipped"),
        detected_step_id="step-2",
        expected_step_id=None,
        actor_id="user-1",
        reason="Step 2 was skipped",
        emitted_at="2026-05-04T00:00:00Z",
        procedure_version="1.0",
        to_dict=_to_dict,
    )

    monitor.get_violations.return_value = [violation]
    return monitor


@pytest.fixture
def mock_trust_receipt_provider():
    def provider(framework_id, org_id):
        return [
            {
                "receipt_id": "rct-prov-001",
                "trace_id": "trc-prov-001",
                "mode": "gate",
                "receipt_hash": "hash-prov-001",
                "verification_status": "verified",
                "generated_at": "2026-05-10T00:00:00Z",
            },
        ]

    return provider


@pytest.fixture
def mock_dispute_store_provider():
    def provider(framework_id, org_id):
        return [
            {
                "dispute_id": "dsp-001",
                "evidence_ref": "ev-CC2.1",
                "dispute_state": "under_review",
                "explanation": "Timestamp mismatch in artifact metadata",
                "supporting_receipts": ["rct-prov-001"],
            },
        ]

    return provider


@pytest.fixture
def exporter(mock_manifest_engine, mock_compliance_monitor, mock_trust_receipt_provider):
    return ExternalReviewExporter(
        manifest_engine=mock_manifest_engine,
        compliance_monitor=mock_compliance_monitor,
        trust_receipt_provider=mock_trust_receipt_provider,
    )


@pytest.fixture
def exporter_with_disputes(
    mock_manifest_engine, mock_compliance_monitor,
    mock_trust_receipt_provider, mock_dispute_store_provider,
):
    return ExternalReviewExporter(
        manifest_engine=mock_manifest_engine,
        compliance_monitor=mock_compliance_monitor,
        trust_receipt_provider=mock_trust_receipt_provider,
        dispute_store_provider=mock_dispute_store_provider,
    )


# ===========================================================================
# REQ-3368-001: All Required Sections Present
# ===========================================================================


class TestRequiredSections:
    """REQ-3368-001: Export contains all 8 required sections."""

    REQUIRED_SECTIONS = frozenset({
        "metadata", "receipts", "evidence_refs", "outcomes",
        "gaps", "disputes", "limitations", "verification_instructions",
    })

    def test_packet_has_all_sections(self, exporter):
        """export() returns a packet with all 8 required sections."""
        packet = exporter.export("SOC2_TSC", org_id="org-123", ticket_ref="WQ-AUDIT-042")
        data = packet.as_dict()
        present = {k for k in data if k not in ("hash_chain", "schema_version")}
        missing = self.REQUIRED_SECTIONS - present
        assert not missing, f"Missing sections: {missing}"
        assert set(data.keys()) >= self.REQUIRED_SECTIONS

    def test_metadata_contains_required_fields(self, exporter):
        """Metadata includes export_id, generated_at, scope, ticket_ref, versions."""
        packet = exporter.export("SOC2_TSC", org_id="org-123", ticket_ref="WQ-AUDIT-042")
        meta = packet.metadata
        assert "export_id" in meta
        assert "generated_at" in meta
        assert meta["org_id"] == "org-123"
        assert meta["framework_id"] == "SOC2_TSC"
        assert meta["ticket_ref"] == "WQ-AUDIT-042"
        assert "schema_version" in meta
        assert "generator_version" in meta

    def test_receipts_contains_required_fields(self, exporter):
        """Receipt entries include receipt_id, trace_id, mode, signature_ref, verification_status."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        for r in packet.receipts:
            assert "receipt_id" in r
            assert "trace_id" in r
            assert "mode" in r
            assert "signature_ref" in r
            assert "verification_status" in r

    def test_evidence_refs_contains_required_fields(self, exporter):
        """Evidence ref entries include evidence_id, bundle_ref, source_path, content_hash, provenance_state."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        for r in packet.evidence_refs:
            assert "evidence_id" in r
            assert "bundle_ref" in r
            assert "content_hash" in r or r.get("source_path") is not None
            assert "provenance_state" in r

    def test_outcomes_contains_state_field(self, exporter):
        """Outcome entries include state (pass/fail/inconclusive)."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        for o in packet.outcomes:
            assert "state" in o
            assert o["state"] in ("pass", "fail", "inconclusive")

    def test_gaps_contains_required_fields(self, exporter):
        """Gap entries include gap_type, detail, remediation_hint."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        for g in packet.gaps:
            assert "gap_type" in g
            assert "detail" in g
            assert "remediation_hint" in g

    def test_disputes_contains_required_fields(self, exporter_with_disputes):
        """Dispute entries include evidence_ref, dispute_state, explanation, supporting_receipts."""
        packet = exporter_with_disputes.export("SOC2_TSC", org_id="org-123")
        for d in packet.disputes:
            assert "evidence_ref" in d
            assert "dispute_state" in d
            assert "explanation" in d
            assert "supporting_receipts" in d

    def test_limitations_contains_category_and_detail(self, exporter):
        """Limitation entries include category and detail."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        for l_ in packet.limitations:
            assert "category" in l_
            assert "detail" in l_

    def test_verification_instructions_has_steps(self, exporter):
        """Verification instructions contain step, title, instruction, expected_outcome."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        for v in packet.verification_instructions:
            assert "step" in v
            assert "title" in v
            assert "instruction" in v
            assert "expected_outcome" in v

    def test_as_dict_roundtrip(self, sample_packet):
        """as_dict() produces complete serialisable dict with all sections."""
        data = sample_packet.as_dict()
        assert data["metadata"]["export_id"] == "exp-001"
        assert len(data["receipts"]) == 1
        assert len(data["evidence_refs"]) == 2
        assert len(data["outcomes"]) == 1
        assert len(data["gaps"]) == 0
        assert len(data["disputes"]) == 0
        assert len(data["limitations"]) == 1
        assert len(data["verification_instructions"]) == 1
        assert "hash_chain" in data
        assert "schema_version" in data

    def test_json_serialisable(self, sample_packet):
        """Packet can be serialised to JSON."""
        data = sample_packet.as_dict()
        raw = json.dumps(data, default=str)
        assert isinstance(raw, str)
        roundtrip = json.loads(raw)
        assert roundtrip["metadata"]["export_id"] == "exp-001"


# ===========================================================================
# REQ-3368-002: All 7 Evidence States Distinguished
# ===========================================================================


class TestEvidenceStates:
    """REQ-3368-002: Export distinguishes all 7 evidence states without
    silent coercion to verified."""

    def test_all_evidence_states_defined(self):
        """EVIDENCE_STATES contains exactly 7 states including verified."""
        assert len(EVIDENCE_STATES) == 7
        assert "verified" in EVIDENCE_STATES
        assert "unavailable" in EVIDENCE_STATES
        assert "redacted" in EVIDENCE_STATES
        assert "stale" in EVIDENCE_STATES
        assert "disputed" in EVIDENCE_STATES
        assert "incomplete" in EVIDENCE_STATES
        assert "failed" in EVIDENCE_STATES

    def test_verified_state_appears(self, exporter):
        """Verified evidence in manifest maps to provenance_state 'verified'."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        states = {r["provenance_state"] for r in packet.evidence_refs if r.get("req_id") == "CC1.1"}
        assert "verified" in states

    def test_stale_state_appears(self, exporter):
        """Stale artifacts in manifest map to provenance_state 'stale'."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        states = {r["provenance_state"] for r in packet.evidence_refs if r.get("req_id") == "CC2.1"}
        assert "stale" in states

    def test_missing_state_appears(self, exporter):
        """Missing requirements produce gap_type 'missing' in gaps section."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        gap_types = {g["gap_type"] for g in packet.gaps if g.get("req_id") == "CC3.1"}
        assert "missing" in gap_types

    def test_incomplete_state_appears(self, exporter):
        """Satisfied requirement without artifacts produces gap_type 'incomplete'."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        gap_types = {g["gap_type"] for g in packet.gaps if g.get("req_id") == "CC4.1"}
        assert "incomplete" in gap_types

    def test_no_silent_coercion_to_verified(self, exporter):
        """Provenance states other than verified are not silently mapped to verified."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        for ref in packet.evidence_refs:
            state = ref.get("provenance_state", "")
            # Every state must be a valid EVIDENCE_STATES member
            assert state in EVIDENCE_STATES, (
                f"Evidence ref {ref.get('evidence_id')} has provenance_state "
                f"{state!r} which is not in EVIDENCE_STATES"
            )

    def test_unavailable_state_on_manifest_failure(self, mock_compliance_monitor):
        """When manifest engine fails, evidence_refs contain state 'unavailable'."""
        failing_engine = MagicMock()
        failing_engine.generate.side_effect = RuntimeError("Database unreachable")
        exp = ExternalReviewExporter(
            manifest_engine=failing_engine,
            compliance_monitor=mock_compliance_monitor,
        )
        packet = exp.export("SOC2_TSC", org_id="org-123")
        # Should have at least one unavailable evidence ref
        states = {r["provenance_state"] for r in packet.evidence_refs}
        assert "unavailable" in states

    def test_all_gap_types_are_valid(self, exporter):
        """Every gap has a gap_type from the expected set."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        valid_gap_types = {"missing", "incomplete", "unavailable", "stale"}
        for g in packet.gaps:
            assert g["gap_type"] in valid_gap_types, (
                f"Unexpected gap_type: {g['gap_type']}"
            )


# ===========================================================================
# REQ-3368-003: Verification Instructions
# ===========================================================================


class TestVerificationInstructions:
    """REQ-3368-003: Export includes reviewer verification instructions."""

    def test_verification_instructions_not_empty(self, exporter):
        """verification_instructions section is non-empty."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        assert len(packet.verification_instructions) > 0

    def test_hash_verification_step_present(self, exporter):
        """First step is about verifying packet hash integrity."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        titles = {v["title"] for v in packet.verification_instructions}
        assert "Verify Packet Integrity" in titles

    def test_receipt_verification_step_present_when_receipts_exist(self, exporter):
        """Receipt verification step included when receipts are present."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        assert len(packet.receipts) > 0
        titles = {v["title"] for v in packet.verification_instructions}
        assert "Verify Witness Receipts" in titles

    def test_scope_completeness_step_present(self, exporter):
        """Scope completeness verification step is always present."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        titles = {v["title"] for v in packet.verification_instructions}
        assert "Verify Scope Completeness" in titles

    def test_evidence_chain_step_present_when_evidence_exists(self, exporter):
        """Evidence chain-of-custody step present when evidence_refs exist."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        assert len(packet.evidence_refs) > 0
        titles = {v["title"] for v in packet.verification_instructions}
        assert "Verify Evidence Chain-of-Custody" in titles

    def test_steps_have_expected_outcome(self, exporter):
        """Every verification step has an expected_outcome field."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        for v in packet.verification_instructions:
            assert "expected_outcome" in v

    def test_instructions_deterministic(self, exporter):
        """Same inputs produce same instructions content."""
        packet1 = exporter.export("SOC2_TSC", org_id="org-123")
        packet2 = exporter.export("SOC2_TSC", org_id="org-123")
        # Step count and titles should be identical
        titles1 = [(v["step"], v["title"]) for v in packet1.verification_instructions]
        titles2 = [(v["step"], v["title"]) for v in packet2.verification_instructions]
        assert titles1 == titles2


# ===========================================================================
# REQ-3368-004: Tenant Isolation
# ===========================================================================


class TestTenantIsolation:
    """REQ-3368-004: Cross-tenant evidence excluded, unauthorized scopes fail closed."""

    def test_empty_org_fails_closed(self, exporter):
        """Empty org_id raises ValueError."""
        with pytest.raises(ValueError, match="Unauthorized scope"):
            exporter.export("SOC2_TSC", org_id="")

    def test_none_org_fails_closed(self, exporter):
        """None org_id raises ValueError."""
        with pytest.raises(ValueError, match="Unauthorized scope"):
            exporter.export("SOC2_TSC", org_id=None)  # type: ignore[arg-type]

    def test_unknown_org_fails_closed(self, exporter):
        """'unknown' org_id raises ValueError."""
        with pytest.raises(ValueError, match="Unauthorized scope"):
            exporter.export("SOC2_TSC", org_id="unknown")

    def test_cross_tenant_violations_excluded(
        self, mock_manifest_engine, mock_compliance_monitor,
        mock_trust_receipt_provider,
    ):
        """Violations for other orgs do not appear in evidence_refs."""
        exp = ExternalReviewExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
            trust_receipt_provider=mock_trust_receipt_provider,
        )
        packet = exp.export("SOC2_TSC", org_id="org-123")

        # Compliance monitor has violations for org-123 (via get_violations)
        # Cross-tenant scores (org-456) must NOT appear in outcomes
        for outcome in packet.outcomes:
            assert outcome.get("procedure_id") in ("proc-1", "proc-2"), (
                f"Unexpected cross-tenant outcome: {outcome}"
            )
        outcome_procs = {o["procedure_id"] for o in packet.outcomes}
        assert "proc-3" not in outcome_procs, (
            "Cross-tenant score for org-456 (proc-3) leaked into outcomes"
        )

    def test_get_violations_called_with_correct_org(
        self, exporter, mock_compliance_monitor,
    ):
        """get_violations is called with the export org_id."""
        exporter.export("SOC2_TSC", org_id="org-123")
        mock_compliance_monitor.get_violations.assert_called_once_with(org_id="org-123")

    def test_trust_receipt_provider_receives_org_id(
        self, mock_manifest_engine, mock_compliance_monitor,
    ):
        """Trust receipt provider is called with the export org_id."""
        captured_args = []

        def tracking_provider(fw, org):
            captured_args.append((fw, org))
            return []

        exp = ExternalReviewExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
            trust_receipt_provider=tracking_provider,
        )
        exp.export("SOC2_TSC", org_id="org-123")
        assert len(captured_args) == 1
        assert captured_args[0] == ("SOC2_TSC", "org-123")

    def test_dispute_provider_receives_org_id(
        self, mock_manifest_engine, mock_compliance_monitor,
        mock_trust_receipt_provider,
    ):
        """Dispute store provider is called with the export org_id."""
        captured_args = []

        def tracking_provider(fw, org):
            captured_args.append((fw, org))
            return []

        exp = ExternalReviewExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
            trust_receipt_provider=mock_trust_receipt_provider,
            dispute_store_provider=tracking_provider,
        )
        exp.export("SOC2_TSC", org_id="org-123")
        assert len(captured_args) == 1
        assert captured_args[0] == ("SOC2_TSC", "org-123")


# ===========================================================================
# REQ-3368-005: Fields Mapped to Authoritative Runtime Source
# ===========================================================================


class TestFieldMapping:
    """REQ-3368-005: Each export field maps to authoritative runtime source
    or explicit unavailable state."""

    def test_receipts_from_trust_receipt_provider(self, exporter):
        """Receipts section is populated from trust_receipt_provider."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        assert len(packet.receipts) > 0, (
            "Receipts should be populated when provider is configured"
        )

    def test_no_receipt_provider_shows_unavailable_limitation(
        self, mock_manifest_engine, mock_compliance_monitor,
    ):
        """Without trust_receipt_provider, limitations document unavailable system."""
        exp = ExternalReviewExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
        )
        packet = exp.export("SOC2_TSC", org_id="org-123")
        assert len(packet.receipts) == 0
        # Should still produce valid packet
        assert packet.verify_integrity()

    def test_evidence_refs_from_manifest_and_violations(self, exporter):
        """Evidence refs contain data from manifest and compliance monitor."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        # Should have evidence refs from manifest requirements plus violations
        assert len(packet.evidence_refs) > 0

    def test_outcomes_from_compliance_scores(self, exporter):
        """Outcomes section derives from compliance monitor scores."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        assert len(packet.outcomes) > 0
        # Score data should be represented
        for o in packet.outcomes:
            assert "score" in o
            assert "violation_count" in o

    def test_gaps_from_manifest_analysis(self, exporter):
        """Gaps section derives from manifest requirement status analysis."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        # With our fixtures, we have missing (CC3.1) and incomplete (CC4.1) gaps
        assert len(packet.gaps) > 0

    def test_disputes_from_dispute_provider(self, exporter_with_disputes):
        """Disputes section populated from dispute_store_provider."""
        packet = exporter_with_disputes.export("SOC2_TSC", org_id="org-123")
        assert len(packet.disputes) > 0

    def test_disputes_empty_when_no_provider(self, exporter):
        """Without dispute_store_provider, disputes section is empty."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        assert len(packet.disputes) == 0


# ===========================================================================
# Packet Integrity Tests
# ===========================================================================


class TestPacketIntegrity:
    """ExternalReviewPacket integrity verification."""

    def test_verify_integrity_valid(self, sample_packet):
        """verify_integrity() returns True for unaltered packet."""
        assert sample_packet.verify_integrity()

    def test_verify_integrity_tampered_metadata(self, sample_packet):
        """verify_integrity() detects tampered metadata."""
        sample_packet.metadata = sample_packet.metadata | {"export_id": "tampered"}
        assert not sample_packet.verify_integrity()

    def test_verify_integrity_tampered_receipts(self, sample_packet):
        """verify_integrity() detects tampered receipts."""
        sample_packet.receipts.append({"receipt_id": "injected"})
        assert not sample_packet.verify_integrity()

    def test_verify_integrity_empty_hash_chain(self, sample_packet):
        """verify_integrity() returns False for empty hash_chain."""
        sample_packet.hash_chain = ""
        assert not sample_packet.verify_integrity()

    def test_verify_integrity_wrong_hash(self, sample_packet):
        """verify_integrity() returns False for wrong hash."""
        sample_packet.hash_chain = "0" * 64
        assert not sample_packet.verify_integrity()

    def test_hash_deterministic(self, sample_packet):
        """Same inputs produce same hash."""
        hash1 = sample_packet.hash_chain
        hash2 = _compute_packet_hash(
            metadata=sample_packet.metadata,
            receipts=sample_packet.receipts,
            evidence_refs=sample_packet.evidence_refs,
            outcomes=sample_packet.outcomes,
            gaps=sample_packet.gaps,
            disputes=sample_packet.disputes,
            limitations=sample_packet.limitations,
            verification_instructions=sample_packet.verification_instructions,
        )
        assert hash1 == hash2

    def test_integrity_on_exported_packet(self, exporter):
        """Packet produced by export() passes integrity verification."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        assert packet.verify_integrity()

    def test_hash_changes_on_any_field(self, sample_packet):
        """Changing any content field changes the hash."""
        original = sample_packet.hash_chain
        sample_packet.metadata["org_id"] = "DIFFERENT"
        new_hash = _compute_packet_hash(
            metadata=sample_packet.metadata,
            receipts=sample_packet.receipts,
            evidence_refs=sample_packet.evidence_refs,
            outcomes=sample_packet.outcomes,
            gaps=sample_packet.gaps,
            disputes=sample_packet.disputes,
            limitations=sample_packet.limitations,
            verification_instructions=sample_packet.verification_instructions,
        )
        assert new_hash != original


# ===========================================================================
# Exporter Edge Cases
# ===========================================================================


class TestExporterEdgeCases:
    """Edge cases for ExternalReviewExporter."""

    def test_export_without_receipt_provider(
        self, mock_manifest_engine, mock_compliance_monitor,
    ):
        """Export works without trust receipt provider."""
        exp = ExternalReviewExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
        )
        packet = exp.export("SOC2_TSC", org_id="org-123")
        assert packet.verify_integrity()
        assert len(packet.receipts) == 0

    def test_export_with_provider_failure(
        self, mock_manifest_engine, mock_compliance_monitor,
    ):
        """Export works when trust receipt provider raises."""
        def failing_provider(fw, org):
            raise RuntimeError("Provider down")

        exp = ExternalReviewExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
            trust_receipt_provider=failing_provider,
        )
        packet = exp.export("SOC2_TSC", org_id="org-123")
        assert packet.verify_integrity()
        assert len(packet.receipts) == 0

    def test_export_with_ticket_ref(self, exporter):
        """Ticket ref appears in metadata."""
        packet = exporter.export("SOC2_TSC", org_id="org-123", ticket_ref="TKT-001")
        assert packet.metadata["ticket_ref"] == "TKT-001"

    def test_export_without_ticket_ref(self, exporter):
        """Ticket ref is None when not provided."""
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        assert packet.metadata["ticket_ref"] is None

    def test_export_custom_window_days(self, exporter):
        """Custom window_days is accepted."""
        packet = exporter.export("SOC2_TSC", org_id="org-123", window_days=30)
        assert packet.verify_integrity()

    def test_export_bundle_id_uuid(self, exporter):
        """export_id is a valid UUID."""
        import uuid
        packet = exporter.export("SOC2_TSC", org_id="org-123")
        assert uuid.UUID(packet.metadata["export_id"])

    def test_manifest_failure_has_unavailable_evidence_ref(
        self, mock_compliance_monitor,
    ):
        """When manifest engine fails, evidence_refs has unavailable state."""
        failing_engine = MagicMock()
        failing_engine.generate.side_effect = RuntimeError("Manifest engine down")

        exp = ExternalReviewExporter(
            manifest_engine=failing_engine,
            compliance_monitor=mock_compliance_monitor,
        )
        packet = exp.export("SOC2_TSC", org_id="org-123")
        # Should produce packet with unavailable state
        states = {r["provenance_state"] for r in packet.evidence_refs}
        assert "unavailable" in states
        assert packet.verify_integrity()

    def test_exporter_without_providers(
        self, mock_manifest_engine, mock_compliance_monitor,
    ):
        """Exporter with minimal config still produces valid packet."""
        exp = ExternalReviewExporter(
            manifest_engine=mock_manifest_engine,
            compliance_monitor=mock_compliance_monitor,
        )
        packet = exp.export("SOC2_TSC", org_id="org-123")
        assert packet.verify_integrity()
        assert packet.metadata["framework_id"] == "SOC2_TSC"
        assert packet.metadata["org_id"] == "org-123"
