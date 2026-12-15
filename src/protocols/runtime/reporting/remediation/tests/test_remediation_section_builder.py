"""Tests for the RemediationSectionBuilder (WQ-VIO-101 Phase 2)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from src.protocols.runtime.reporting.remediation.remediation_row import (
    AffectedScope,
    ClosureSignoff,
    ContainmentAction,
    CorrectiveAction,
    RecurrencePrevention,
    RegulatorDisclosure,
    RemediationRow,
    Verification,
)
from src.protocols.runtime.reporting.remediation.remediation_section_builder import (
    build_remediation_sections,
    map_remediation_status_to_escalation,
    validate_sod,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def minimal_row() -> RemediationRow:
    return RemediationRow(
        violation_id="vio_test_001",
        article_ref="EU AI Act Art. 14",
        obligation_summary="Ensure effective human oversight measures.",
        breach_description="No human oversight configured for high-risk system.",
        detected_at="2026-05-14T08:00:00Z",
        detected_by="drift_detection",
        severity="HIGH",
        affected_scope=AffectedScope(
            workflow_ids=["wf_001"],
            user_count=42,
            data_subjects=0,
        ),
        root_cause_category="config",
    )


@pytest.fixture
def full_row(minimal_row: RemediationRow) -> RemediationRow:
    """Row with all sub-objects populated for closed status."""
    return replace(
        minimal_row,
        containment_action=ContainmentAction(
            action_taken="Isolated affected systems",
            action_owner="soc_lead",
            initiated_at="2026-05-14T08:30:00Z",
            completed_at="2026-05-14T09:00:00Z",
            blast_radius_halted=True,
        ),
        corrective_action=CorrectiveAction(
            action_type="config_update",
            description="Enabled human oversight flag",
            action_owner="eng_lead",
            due_by="2026-06-13T00:00:00Z",
            started_at="2026-05-14T10:00:00Z",
            completed_at="2026-05-14T14:00:00Z",
        ),
        verification=Verification(
            method="test_run",
            performed_by="qa_auditor",
            performed_at="2026-05-14T15:00:00Z",
            result="pass",
        ),
        closure_signoff=ClosureSignoff(
            signed_by="ciso",
            signed_at="2026-05-14T16:00:00Z",
            signature_ref="sig_ed25519_a1b2c3d4",
        ),
    )


# ---------------------------------------------------------------------------
# build_remediation_sections
# ---------------------------------------------------------------------------


class TestBuildSections:
    def test_empty_list_returns_single_section(self) -> None:
        sections = build_remediation_sections([])
        assert len(sections) == 1
        assert sections[0].heading == "Remediation"
        assert "No remediation records" in sections[0].content

    def test_single_open_row(self, minimal_row: RemediationRow) -> None:
        sections = build_remediation_sections([minimal_row])
        # Summary + 1 per-row
        assert len(sections) == 2
        assert sections[0].heading == "Remediation Status"
        assert "open" in sections[0].content
        assert sections[1].heading == "Remediation: vio_test_001 (open)"
        assert "vio_test_001" in sections[1].content

    def test_multiple_rows(self, minimal_row: RemediationRow) -> None:
        rows = [minimal_row, replace(minimal_row, violation_id="vio_test_002")]
        sections = build_remediation_sections(rows)
        assert len(sections) == 3  # summary + 2 per-row
        assert "2" in sections[0].content  # total count

    def test_closed_row_status_in_heading(self, full_row: RemediationRow) -> None:
        sections = build_remediation_sections([full_row])
        assert "closed" in sections[1].heading
        assert "Closure signoff" in sections[1].content
        assert "sig_ed25519_a1b2c3d4" in sections[1].content

    def test_evidence_bundle_ref_appears(self, minimal_row: RemediationRow) -> None:
        row = replace(minimal_row, evidence_bundle_ref="bundle_abc123")
        sections = build_remediation_sections([row])
        assert "bundle_abc123" in sections[1].content
        assert "Evidence bundle" in sections[1].content

    def test_recurrence_prevention_renders(self, minimal_row: RemediationRow) -> None:
        row = replace(
            minimal_row,
            recurrence_prevention=RecurrencePrevention(
                preventive_actions=["Updated monitoring policy", "Added alert threshold"],
                owner="compliance_lead",
                monitoring_plan="Quarterly review",
            ),
        )
        sections = build_remediation_sections([row])
        assert "Recurrence prevention" in sections[1].content
        assert "compliance_lead" in sections[1].content

    def test_regulator_disclosure_renders(self, minimal_row: RemediationRow) -> None:
        row = replace(
            minimal_row,
            regulator_disclosure=RegulatorDisclosure(
                regulator_body="ICO",
                jurisdiction="UK",
                required_by="2026-06-01T00:00:00Z",
                status="required",
            ),
        )
        sections = build_remediation_sections([row])
        assert "Regulator disclosure" in sections[1].content
        assert "ICO" in sections[1].content
        assert "UK" in sections[1].content


# ---------------------------------------------------------------------------
# SoD enforcement
# ---------------------------------------------------------------------------


class TestValidateSoD:
    def test_passes_when_owners_differ(self, minimal_row: RemediationRow) -> None:
        row = replace(
            minimal_row,
            corrective_action=CorrectiveAction(
                action_type="config_update",
                description="fix",
                action_owner="eng_lead",
                due_by="2026-06-13T00:00:00Z",
                started_at="2026-05-14T10:00:00Z",
                completed_at="2026-05-14T14:00:00Z",
            ),
            verification=Verification(
                method="test_run",
                performed_by="qa_auditor",
                performed_at="2026-05-14T15:00:00Z",
                result="pass",
            ),
        )
        # Should not raise
        validate_sod(row)

    def test_raises_when_owners_same(self, minimal_row: RemediationRow) -> None:
        row = replace(
            minimal_row,
            corrective_action=CorrectiveAction(
                action_type="config_update",
                description="fix",
                action_owner="eng_lead",
                due_by="2026-06-13T00:00:00Z",
                started_at="2026-05-14T10:00:00Z",
                completed_at="2026-05-14T14:00:00Z",
            ),
            verification=Verification(
                method="test_run",
                performed_by="eng_lead",  # Same as corrective action_owner
                performed_at="2026-05-14T15:00:00Z",
                result="pass",
            ),
        )
        with pytest.raises(ValueError, match="SoD violation"):
            validate_sod(row)

    def test_raises_via_build_sections(self, minimal_row: RemediationRow) -> None:
        row = replace(
            minimal_row,
            corrective_action=CorrectiveAction(
                action_type="config_update",
                description="fix",
                action_owner="eng_lead",
                due_by="2026-06-13T00:00:00Z",
                started_at="2026-05-14T10:00:00Z",
                completed_at="2026-05-14T14:00:00Z",
            ),
            verification=Verification(
                method="test_run",
                performed_by="eng_lead",
                performed_at="2026-05-14T15:00:00Z",
                result="pass",
            ),
        )
        with pytest.raises(ValueError, match="SoD violation"):
            build_remediation_sections([row])

    def test_no_verification_skips_check(self, minimal_row: RemediationRow) -> None:
        row = replace(
            minimal_row,
            corrective_action=CorrectiveAction(
                action_type="config_update",
                description="fix",
                action_owner="eng_lead",
                due_by="2026-06-13T00:00:00Z",
                started_at="2026-05-14T10:00:00Z",
                completed_at="2026-05-14T14:00:00Z",
            ),
            verification=None,
        )
        # No verification means no SoD cross-check needed
        validate_sod(row)

    def test_no_corrective_action_skips_check(self, minimal_row: RemediationRow) -> None:
        row = replace(
            minimal_row,
            corrective_action=None,
            verification=Verification(
                method="test_run",
                performed_by="eng_lead",
                performed_at="2026-05-14T15:00:00Z",
                result="pass",
            ),
        )
        # No corrective_action means no SoD cross-check needed
        validate_sod(row)


# ---------------------------------------------------------------------------
# map_remediation_status_to_escalation
# ---------------------------------------------------------------------------


class TestMapStatus:
    def test_open_to_elevated(self) -> None:
        assert map_remediation_status_to_escalation("open") == "ELEVATED"

    def test_contained_to_elevated(self) -> None:
        assert map_remediation_status_to_escalation("contained") == "ELEVATED"

    def test_corrected_to_nominal(self) -> None:
        assert map_remediation_status_to_escalation("corrected") == "NOMINAL"

    def test_verified_to_nominal(self) -> None:
        assert map_remediation_status_to_escalation("verified") == "NOMINAL"

    def test_closed_to_closed(self) -> None:
        assert map_remediation_status_to_escalation("closed") == "CLOSED"

    def test_unknown_defaults_elevated(self) -> None:
        assert map_remediation_status_to_escalation("unknown") == "ELEVATED"
