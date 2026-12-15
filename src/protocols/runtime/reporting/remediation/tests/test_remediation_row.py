"""Tests for the RemediationRow data model (WQ-VIO-101)."""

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


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def minimal_row() -> RemediationRow:
    """A RemediationRow with only required fields populated."""
    return RemediationRow(
        violation_id="vio_a1b2c3d4",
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


# ---------------------------------------------------------------------------
# Defaults
# ---------------------------------------------------------------------------


class TestDefaults:
    """RemediationRow defaults (schema §1.1)."""

    def test_default_status_is_open(self, minimal_row: RemediationRow) -> None:
        assert minimal_row.status == "open"

    def test_default_schema_version(self, minimal_row: RemediationRow) -> None:
        assert minimal_row.schema_version == "1.0"

    def test_default_evidence_bundle_ref_is_empty(self, minimal_row: RemediationRow) -> None:
        assert minimal_row.evidence_bundle_ref == ""

    def test_optional_fields_default_to_none(self, minimal_row: RemediationRow) -> None:
        assert minimal_row.containment_action is None
        assert minimal_row.corrective_action is None
        assert minimal_row.verification is None
        assert minimal_row.recurrence_prevention is None
        assert minimal_row.closure_signoff is None
        assert minimal_row.regulator_disclosure is None


# ---------------------------------------------------------------------------
# Compute status lifecycle (schema §2)
# ---------------------------------------------------------------------------


class TestComputeStatus:
    """Status lifecycle transitions via compute_status()."""

    def test_open_when_no_sub_objects(self, minimal_row: RemediationRow) -> None:
        assert minimal_row.compute_status() == "open"

    def test_contained_when_containment_complete(self, minimal_row: RemediationRow) -> None:
        row = replace(
            minimal_row,
            containment_action=ContainmentAction(
                action_taken="Isolated affected systems",
                action_owner="soc_lead",
                initiated_at="2026-05-14T08:30:00Z",
                completed_at="2026-05-14T09:00:00Z",
                blast_radius_halted=True,
            ),
        )
        assert row.compute_status() == "contained"

    def test_contained_requires_blast_radius_halted(self, minimal_row: RemediationRow) -> None:
        row = replace(
            minimal_row,
            containment_action=ContainmentAction(
                action_taken="Started isolation",
                action_owner="soc_lead",
                initiated_at="2026-05-14T08:30:00Z",
                completed_at="2026-05-14T09:00:00Z",
                blast_radius_halted=False,
            ),
        )
        # blast_radius_halted=False means still open
        assert row.compute_status() == "open"

    def test_contained_requires_completed_at(self, minimal_row: RemediationRow) -> None:
        row = replace(
            minimal_row,
            containment_action=ContainmentAction(
                action_taken="Isolating...",
                action_owner="soc_lead",
                initiated_at="2026-05-14T08:30:00Z",
                completed_at=None,
                blast_radius_halted=True,
            ),
        )
        assert row.compute_status() == "open"

    def test_corrected_when_corrective_complete(self, minimal_row: RemediationRow) -> None:
        row = replace(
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
        )
        assert row.compute_status() == "corrected"

    def test_verified_when_verification_passes(self, minimal_row: RemediationRow) -> None:
        row = replace(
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
        )
        assert row.compute_status() == "verified"

    def test_verified_requires_pass_result(self, minimal_row: RemediationRow) -> None:
        row = replace(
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
                result="fail",
            ),
        )
        # fail result does not advance to verified; stays at corrected
        assert row.compute_status() == "corrected"

    def test_closed_when_signoff_present(self, minimal_row: RemediationRow) -> None:
        row = replace(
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
        assert row.compute_status() == "closed"


# ---------------------------------------------------------------------------
# Required fields presence
# ---------------------------------------------------------------------------


class TestRequiredFields:
    """All required fields must be supplied at construction."""

    def test_requires_violation_id(self) -> None:
        with pytest.raises(TypeError):
            RemediationRow(
                article_ref="test",
                obligation_summary="test",
                breach_description="test",
                detected_at="2026-01-01T00:00:00Z",
                detected_by="audit_log_review",
                severity="HIGH",
                affected_scope=AffectedScope(),
                root_cause_category="unknown",
            )

    def test_requires_article_ref(self) -> None:
        with pytest.raises(TypeError):
            RemediationRow(
                violation_id="vio_001",
                obligation_summary="test",
                breach_description="test",
                detected_at="2026-01-01T00:00:00Z",
                detected_by="audit_log_review",
                severity="HIGH",
                affected_scope=AffectedScope(),
                root_cause_category="unknown",
            )

    def test_requires_obligation_summary(self) -> None:
        with pytest.raises(TypeError):
            RemediationRow(
                violation_id="vio_001",
                article_ref="test",
                breach_description="test",
                detected_at="2026-01-01T00:00:00Z",
                detected_by="audit_log_review",
                severity="HIGH",
                affected_scope=AffectedScope(),
                root_cause_category="unknown",
            )

    def test_requires_breach_description(self) -> None:
        with pytest.raises(TypeError):
            RemediationRow(
                violation_id="vio_001",
                article_ref="test",
                obligation_summary="test",
                detected_at="2026-01-01T00:00:00Z",
                detected_by="audit_log_review",
                severity="HIGH",
                affected_scope=AffectedScope(),
                root_cause_category="unknown",
            )

    def test_requires_detected_at(self) -> None:
        with pytest.raises(TypeError):
            RemediationRow(
                violation_id="vio_001",
                article_ref="test",
                obligation_summary="test",
                breach_description="test",
                detected_by="audit_log_review",
                severity="HIGH",
                affected_scope=AffectedScope(),
                root_cause_category="unknown",
            )

    def test_requires_detected_by(self) -> None:
        with pytest.raises(TypeError):
            RemediationRow(
                violation_id="vio_001",
                article_ref="test",
                obligation_summary="test",
                breach_description="test",
                detected_at="2026-01-01T00:00:00Z",
                severity="HIGH",
                affected_scope=AffectedScope(),
                root_cause_category="unknown",
            )

    def test_requires_severity(self) -> None:
        with pytest.raises(TypeError):
            RemediationRow(
                violation_id="vio_001",
                article_ref="test",
                obligation_summary="test",
                breach_description="test",
                detected_at="2026-01-01T00:00:00Z",
                detected_by="audit_log_review",
                affected_scope=AffectedScope(),
                root_cause_category="unknown",
            )

    def test_requires_affected_scope(self) -> None:
        with pytest.raises(TypeError):
            RemediationRow(
                violation_id="vio_001",
                article_ref="test",
                obligation_summary="test",
                breach_description="test",
                detected_at="2026-01-01T00:00:00Z",
                detected_by="audit_log_review",
                severity="HIGH",
                root_cause_category="unknown",
            )

    def test_requires_root_cause_category(self) -> None:
        with pytest.raises(TypeError):
            RemediationRow(
                violation_id="vio_001",
                article_ref="test",
                obligation_summary="test",
                breach_description="test",
                detected_at="2026-01-01T00:00:00Z",
                detected_by="audit_log_review",
                severity="HIGH",
                affected_scope=AffectedScope(),
            )


# ---------------------------------------------------------------------------
# AffectedScope defaults
# ---------------------------------------------------------------------------


class TestAffectedScopeDefaults:
    """AffectedScope should default to sensible zero-values."""

    def test_default_user_count_zero(self) -> None:
        scope = AffectedScope()
        assert scope.user_count == 0

    def test_default_data_subjects_zero(self) -> None:
        scope = AffectedScope()
        assert scope.data_subjects == 0

    def test_default_workflow_ids_empty(self) -> None:
        scope = AffectedScope()
        assert scope.workflow_ids == []

    def test_default_system_ids_none(self) -> None:
        scope = AffectedScope()
        assert scope.system_ids is None

    def test_default_jurisdiction_codes_none(self) -> None:
        scope = AffectedScope()
        assert scope.jurisdiction_codes is None

    def test_default_time_window_none(self) -> None:
        scope = AffectedScope()
        assert scope.time_window is None


# ---------------------------------------------------------------------------
# ClosureSignoff requires signature_ref
# ---------------------------------------------------------------------------


class TestClosureSignoff:
    """ClosureSignoff must carry a cryptographic witness reference."""

    def test_signature_ref_required(self) -> None:
        signoff = ClosureSignoff(
            signed_by="ciso",
            signed_at="2026-05-14T16:00:00Z",
            signature_ref="sig_ed25519_a1b2c3d4",
        )
        assert signoff.signature_ref == "sig_ed25519_a1b2c3d4"

    def test_signature_ref_is_mandatory_field(self) -> None:
        with pytest.raises(TypeError):
            ClosureSignoff(
                signed_by="ciso",
                signed_at="2026-05-14T16:00:00Z",
            )


# ---------------------------------------------------------------------------
# RegulatorDisclosure defaults
# ---------------------------------------------------------------------------


class TestRegulatorDisclosureDefaults:
    """RegulatorDisclosure defaults to 'required' status."""

    def test_default_status(self) -> None:
        disclosure = RegulatorDisclosure(
            regulator_body="ICO",
            jurisdiction="UK",
            required_by="2026-06-01T00:00:00Z",
        )
        assert disclosure.status == "required"

    def test_disclosed_at_none_by_default(self) -> None:
        disclosure = RegulatorDisclosure(
            regulator_body="ICO",
            jurisdiction="UK",
            required_by="2026-06-01T00:00:00Z",
        )
        assert disclosure.disclosed_at is None

    def test_disclosure_ref_none_by_default(self) -> None:
        disclosure = RegulatorDisclosure(
            regulator_body="ICO",
            jurisdiction="UK",
            required_by="2026-06-01T00:00:00Z",
        )
        assert disclosure.disclosure_ref is None


# ---------------------------------------------------------------------------
# SoD cross-check marker (schema §6 question 2)
# ---------------------------------------------------------------------------


class TestVerificationSoD:
    """Verification has a __post_init__ cross-check marker for SoD."""

    def test_verification_post_init_exists(self) -> None:
        """Post_init runs without error for valid verification."""
        v = Verification(
            method="test_run",
            performed_by="qa_auditor",
            performed_at="2026-05-14T15:00:00Z",
            result="pass",
        )
        assert v.result == "pass"

    def test_verification_notes_default_none(self) -> None:
        """Notes is optional and defaults to None."""
        v = Verification(
            method="test_run",
            performed_by="qa_auditor",
            performed_at="2026-05-14T15:00:00Z",
            result="pass",
        )
        assert v.notes is None


# ---------------------------------------------------------------------------
# Forbidden fields (schema §1.2)
# ---------------------------------------------------------------------------


class TestForbiddenFields:
    """RemediationRow MUST NOT contain note/comment/description free-text fields."""

    def test_no_note_field(self) -> None:
        assert not hasattr(RemediationRow, "note")

    def test_no_comment_field(self) -> None:
        assert not hasattr(RemediationRow, "comment")

    def test_no_description_free_text_on_row(self) -> None:
        # breach_description is the structured field; there should be no
        # plain "description" field on the row itself.
        assert not hasattr(RemediationRow, "description")

    def test_no_note_on_containment_action(self) -> None:
        assert not hasattr(ContainmentAction, "note")

    def test_no_comment_on_corrective_action(self) -> None:
        assert not hasattr(CorrectiveAction, "comment")

    def test_no_note_on_recurrence_prevention(self) -> None:
        assert not hasattr(RecurrencePrevention, "note")
