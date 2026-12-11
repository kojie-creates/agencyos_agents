"""
GDPR Art 25 Privacy by Design Tests — WQ-UNI-368.

TDD tests for GDPR Article 25 data protection by design and by default enforcement.

Design-time gate: architecture review (Cp1), feature development (Cp2), pre-deployment (Cp3).
DPIA (Art 35) is hard precondition for Cp2 and Cp3.
Art 5 principles define substantive requirements to be integrated.
"""

import pytest
import json
import os
import tempfile
import uuid
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass

# =============================================================================
# SCHEMA TESTS — runtime/compliance/gdpr/art25/schema.py
# =============================================================================

from src.protocols.runtime.compliance.gdpr.art25.schema import (
    CheckpointResult,
    CheckpointOutcome,
    Art25CheckpointAttestation,
    Art25DesignAttestation,
    PrivacyByDesignSchema,
    CheckpointSubmission,
    CheckpointRequirements,
    DefaultSettingsGuarantee,
    TechnicalMeasure,
    OrganisationalMeasure,
    TOMVerificationResult,
)


class TestCheckpointResult:
    """CheckpointResult enum and result factory."""

    def test_passed_outcome(self):
        result = CheckpointResult.passed("act_001", "Cp1", "all requirements met")
        assert result.outcome == CheckpointOutcome.PASSED
        assert result.checkpoint == "Cp1"
        assert result.conditions_or_remediations is None

    def test_failed_outcome(self):
        result = CheckpointResult.failed("act_001", "Cp1", "missing data flow diagram")
        assert result.outcome == CheckpointOutcome.FAILED
        assert result.checkpoint == "Cp1"
        assert result.conditions_or_remediations is None

    def test_conditional_outcome(self):
        rem = ("remediation: data flow diagram must be completed within 30 days",)
        result = CheckpointResult.conditional("act_001", "Cp2", rem)
        assert result.outcome == CheckpointOutcome.CONDITIONAL
        assert result.conditions_or_remediations == rem

    def test_to_dict(self):
        result = CheckpointResult.passed("act_001", "Cp1", "all requirements met")
        d = result.to_dict()
        assert d["outcome"] == "passed"
        assert d["checkpoint"] == "Cp1"
        assert d["processing_activity_id"] == "act_001"


class TestArt25CheckpointAttestation:
    """Art25CheckpointAttestation dataclass."""

    def test_basic_attestation(self):
        now = datetime.now(timezone.utc).isoformat()
        window_end = (datetime.now(timezone.utc) + timedelta(days=365)).isoformat()
        att = Art25CheckpointAttestation(
            attestation_id="att_cp1_001",
            processing_activity_id="act_001",
            checkpoint="Cp1",
            outcome=CheckpointOutcome.PASSED,
            art5_principles_integrated={
                "lawfulness": True,
                "purpose_limitation": True,
                "data_minimisation": True,
            },
            art35_dpia_precondition_met=False,  # Cp1 does not require DPIA
            default_settings_verified=False,
            default_settings_schedule_ref=None,
            technical_measures_verified=False,
            organisational_measures_verified=False,
            conditions_or_remediations=None,
            assessed_at=now,
            window_end=window_end,
        )
        assert att.attestation_id == "att_cp1_001"
        assert att.checkpoint == "Cp1"
        assert att.outcome == CheckpointOutcome.PASSED
        assert att.art35_dpia_precondition_met is False  # Cp1: DPIA not required

    def test_attestation_to_dict(self):
        now = datetime.now(timezone.utc).isoformat()
        window_end = (datetime.now(timezone.utc) + timedelta(days=365)).isoformat()
        att = Art25CheckpointAttestation(
            attestation_id="att_cp2_001",
            processing_activity_id="act_002",
            checkpoint="Cp2",
            outcome=CheckpointOutcome.PASSED,
            art5_principles_integrated={
                "lawfulness": True,
                "purpose_limitation": True,
                "data_minimisation": True,
                "storage_limitation": True,
            },
            art35_dpia_precondition_met=True,  # Cp2: DPIA required
            default_settings_verified=True,
            default_settings_schedule_ref="PbD-Schedule-v1",
            technical_measures_verified=True,
            organisational_measures_verified=True,
            conditions_or_remediations=None,
            assessed_at=now,
            window_end=window_end,
        )
        d = att.to_dict()
        assert d["attestation_id"] == "att_cp2_001"
        assert d["checkpoint"] == "Cp2"
        assert d["outcome"] == "passed"
        assert d["art35_dpia_precondition_met"] is True
        assert d["default_settings_verified"] is True


class TestArt25DesignAttestation:
    """Art25DesignAttestation — full three-checkpoint design attestation."""

    def test_full_design_attestation(self):
        now = datetime.now(timezone.utc).isoformat()
        window_end = (datetime.now(timezone.utc) + timedelta(days=365)).isoformat()
        cp1 = Art25CheckpointAttestation(
            attestation_id="att_cp1_001",
            processing_activity_id="act_001",
            checkpoint="Cp1",
            outcome=CheckpointOutcome.PASSED,
            art5_principles_integrated={"lawfulness": True, "purpose_limitation": True},
            art35_dpia_precondition_met=False,
            default_settings_verified=False,
            default_settings_schedule_ref=None,
            technical_measures_verified=False,
            organisational_measures_verified=False,
            conditions_or_remediations=None,
            assessed_at=now,
            window_end=window_end,
        )
        cp2 = Art25CheckpointAttestation(
            attestation_id="att_cp2_001",
            processing_activity_id="act_001",
            checkpoint="Cp2",
            outcome=CheckpointOutcome.PASSED,
            art5_principles_integrated={"lawfulness": True, "purpose_limitation": True},
            art35_dpia_precondition_met=True,
            default_settings_verified=True,
            default_settings_schedule_ref="PbD-Schedule-v1",
            technical_measures_verified=True,
            organisational_measures_verified=True,
            conditions_or_remediations=None,
            assessed_at=now,
            window_end=window_end,
        )
        cp3 = Art25CheckpointAttestation(
            attestation_id="att_cp3_001",
            processing_activity_id="act_001",
            checkpoint="Cp3",
            outcome=CheckpointOutcome.PASSED,
            art5_principles_integrated={"lawfulness": True, "purpose_limitation": True},
            art35_dpia_precondition_met=True,
            default_settings_verified=True,
            default_settings_schedule_ref="PbD-Schedule-v1",
            technical_measures_verified=True,
            organisational_measures_verified=True,
            conditions_or_remediations=None,
            assessed_at=now,
            window_end=window_end,
        )
        design = Art25DesignAttestation(
            attestation_id="att_design_001",
            processing_activity_id="act_001",
            checkpoint_attestations=[cp1, cp2, cp3],
            all_checkpoints_passed=True,
            art35_dpia_precondition_met=True,
            art5_principles_schema_verified=True,
            assessed_at=now,
            window_end=window_end,
        )
        assert design.all_checkpoints_passed is True
        assert len(design.checkpoint_attestations) == 3
        assert design.instrument_id == "gdpr-art25-v1"
        assert design.control_id == "art25_design_gate"
        assert design.system_id == "act_001"

    def test_partial_checkpoint_failure(self):
        now = datetime.now(timezone.utc).isoformat()
        window_end = (datetime.now(timezone.utc) + timedelta(days=365)).isoformat()
        cp1 = Art25CheckpointAttestation(
            attestation_id="att_cp1_001",
            processing_activity_id="act_001",
            checkpoint="Cp1",
            outcome=CheckpointOutcome.PASSED,
            art5_principles_integrated={"lawfulness": True},
            art35_dpia_precondition_met=False,
            default_settings_verified=False,
            default_settings_schedule_ref=None,
            technical_measures_verified=False,
            organisational_measures_verified=False,
            conditions_or_remediations=None,
            assessed_at=now,
            window_end=window_end,
        )
        cp2 = Art25CheckpointAttestation(
            attestation_id="att_cp2_001",
            processing_activity_id="act_001",
            checkpoint="Cp2",
            outcome=CheckpointOutcome.FAILED,
            art5_principles_integrated={"lawfulness": True},
            art35_dpia_precondition_met=True,
            default_settings_verified=False,
            default_settings_schedule_ref=None,
            technical_measures_verified=False,
            organisational_measures_verified=False,
            conditions_or_remediations=["missing: default settings verification"],
            assessed_at=now,
            window_end=window_end,
        )
        design = Art25DesignAttestation(
            attestation_id="att_design_002",
            processing_activity_id="act_001",
            checkpoint_attestations=[cp1, cp2],
            all_checkpoints_passed=False,
            art35_dpia_precondition_met=True,
            art5_principles_schema_verified=True,
            assessed_at=now,
            window_end=window_end,
        )
        assert design.all_checkpoints_passed is False

    def test_design_attestation_to_dict_evf_v2(self):
        now = datetime.now(timezone.utc).isoformat()
        window_end = (datetime.now(timezone.utc) + timedelta(days=365)).isoformat()
        cp1 = Art25CheckpointAttestation(
            attestation_id="att_cp1_001",
            processing_activity_id="act_003",
            checkpoint="Cp1",
            outcome=CheckpointOutcome.PASSED,
            art5_principles_integrated={"lawfulness": True, "purpose_limitation": True},
            art35_dpia_precondition_met=False,
            default_settings_verified=False,
            default_settings_schedule_ref=None,
            technical_measures_verified=False,
            organisational_measures_verified=False,
            conditions_or_remediations=None,
            assessed_at=now,
            window_end=window_end,
        )
        design = Art25DesignAttestation(
            attestation_id="att_design_003",
            processing_activity_id="act_003",
            checkpoint_attestations=[cp1],
            all_checkpoints_passed=False,
            art35_dpia_precondition_met=False,
            art5_principles_schema_verified=True,
            assessed_at=now,
            window_end=window_end,
        )
        d = design.to_dict()
        assert d["instrument_id"] == "gdpr-art25-v1"
        assert d["instrument_version"] == "1.0"
        assert d["control_id"] == "art25_design_gate"
        assert d["system_id"] == "act_003"
        assert d["all_checkpoints_passed"] is False


class TestPrivacyByDesignSchema:
    """PrivacyByDesignSchema — EVF v2 10-domain mapping."""

    def test_evf_domains(self):
        domains = PrivacyByDesignSchema.get_evf_domains()
        assert len(domains) == 10
        # Art 25 maps all 10 EVF domains
        assert "legal_and_liability_exposure" in domains
        assert "execution_boundary_ownership" in domains
        assert "system_complexity" in domains
        assert "drift_and_continuous_validity" in domains
        assert "evidence_quality" in domains
        assert "adversarial_robustness" in domains
        assert "gate_integrity_under_pressure" in domains

    def test_principle_to_evf_mapping(self):
        mapping = PrivacyByDesignSchema.PRINCIPLE_EVF_DOMAIN_MAP
        assert mapping["lawfulness"] == "legal_and_liability_exposure"
        assert mapping["purpose_limitation"] == "execution_boundary_ownership"
        assert mapping["data_minimisation"] == "system_complexity"
        assert mapping["storage_limitation"] == "drift_and_continuous_validity"


class TestCheckpointSubmission:
    """CheckpointSubmission dataclass for Cp1/Cp2/Cp3 submission."""

    def test_cp1_submission(self):
        now = datetime.now(timezone.utc).isoformat()
        submission = CheckpointSubmission(
            processing_activity_id="act_001",
            checkpoint="Cp1",
            data_flow_diagram_ref="https://docs.example.com/data-flow.pdf",
            initial_purpose="credit_scoring",
            data_categories=["financial_data", "identification_data"],
            retention_period="5_years",
            privacy_risk_pre_assessment={"risk_001": "identified"},
            art5_legitimacy_basis_verified=True,
            art5_attestation_ref="attestation_art5_legitimacy_basis_act_001.json",
            submitted_at=now,
        )
        assert submission.checkpoint == "Cp1"
        assert submission.processing_activity_id == "act_001"
        assert "financial_data" in submission.data_categories

    def test_cp2_submission(self):
        now = datetime.now(timezone.utc).isoformat()
        submission = CheckpointSubmission(
            processing_activity_id="act_001",
            checkpoint="Cp2",
            technical_measures=[
                TechnicalMeasure(
                    measure_id="tm_001",
                    risk_ids=["risk_001"],
                    description="AES-256 encryption at rest",
                    owner="security_team",
                    evidence_ref="https://docs.example.com/encryption.pdf",
                    verification_method="document_review",
                )
            ],
            organisational_measures=[
                OrganisationalMeasure(
                    measure_id="om_001",
                    description="Privacy training for data team",
                    owner="dpo",
                    evidence_ref="https://docs.example.com/training.pdf",
                    verification_method="attendance_record",
                )
            ],
            default_settings_guarantees=[
                DefaultSettingsGuarantee(
                    setting_name="data_retention_period",
                    contractual_value="90_days",
                    implemented_value="90_days",
                    verified=True,
                )
            ],
            art35_dpia_attestation_ref="attestation_art35_dpia_complete_act_001.json",
            art5_legitimacy_basis_verified=True,
            art5_attestation_ref="attestation_art5_legitimacy_basis_act_001.json",
            submitted_at=now,
        )
        assert submission.checkpoint == "Cp2"
        assert len(submission.technical_measures) == 1

    def test_cp3_submission_requires_cp2(self):
        """Cp3 submission should include references to Cp2 attestation."""
        now = datetime.now(timezone.utc).isoformat()
        submission = CheckpointSubmission(
            processing_activity_id="act_001",
            checkpoint="Cp3",
            cp2_attestation_ref="attestation_art25_act_001_Cp2.json",
            deployment_environment="production",
            final_verification={"default_settings": "verified", "tom_verification": "verified"},
            submitted_at=now,
        )
        assert submission.checkpoint == "Cp3"
        assert submission.cp2_attestation_ref is not None


# =============================================================================
# CONDITIONS TESTS — runtime/compliance/gdpr/art25/conditions.py
# =============================================================================

from src.protocols.runtime.compliance.gdpr.art25.conditions import (
    Art25Cp2UnblockedCondition,
    Art25Cp3UnblockedCondition,
    art25_cp2_unblocked,
    art25_cp3_unblocked,
    get_art25_checkpoint_attestation,
    AttestationNotFoundError,
    MalformedAttestationError,
)


class TestArt25Cp2UnblockedCondition:
    """art25_cp2_unblocked — DPIA + Art 5 preconditions for Cp2."""

    def test_build_condition(self):
        cond = Art25Cp2UnblockedCondition.build(system_id="act_001")
        assert cond.condition_type.value == "attestation_exists"
        assert cond.parameters["control_id"] == "art25_cp2_unblocked"
        assert cond.parameters["system_id"] == "act_001"

    def test_description(self):
        cond = Art25Cp2UnblockedCondition.build(system_id="act_001")
        assert "act_001" in cond.description
        assert "Cp2" in cond.description

    def test_condition_id(self):
        cond = Art25Cp2UnblockedCondition.build(system_id="act_001")
        assert cond.condition_id.startswith("art25-cp2-unblocked-")


class TestArt25Cp3UnblockedCondition:
    """art25_cp3_unblocked — DPIA + Art 5 preconditions for Cp3."""

    def test_build_condition(self):
        cond = Art25Cp3UnblockedCondition.build(system_id="act_001")
        assert cond.condition_type.value == "attestation_exists"
        assert cond.parameters["control_id"] == "art25_cp3_unblocked"
        assert cond.parameters["system_id"] == "act_001"

    def test_condition_id(self):
        cond = Art25Cp3UnblockedCondition.build(system_id="act_001")
        assert cond.condition_id.startswith("art25-cp3-unblocked-")


class TestConditionFactoryFunctions:
    """Module-level factory functions."""

    def test_art25_cp2_unblocked_factory(self):
        cond = art25_cp2_unblocked("act_001")
        assert cond.condition_type.value == "attestation_exists"
        assert cond.parameters["control_id"] == "art25_cp2_unblocked"

    def test_art25_cp3_unblocked_factory(self):
        cond = art25_cp3_unblocked("act_001")
        assert cond.condition_type.value == "attestation_exists"
        assert cond.parameters["control_id"] == "art25_cp3_unblocked"


class TestGetArt25CheckpointAttestation:
    """get_art25_checkpoint_attestation() retrieval from store."""

    def test_returns_none_when_store_empty(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            result = get_art25_checkpoint_attestation(
                processing_activity_id="act_001",
                checkpoint="Cp1",
                attestation_store_path=tmpdir,
            )
            assert result is None

    def test_returns_none_for_missing_checkpoint_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            # Write a Cp2 file but query Cp1
            cp2_data = {
                "attestation_id": "att_cp2",
                "processing_activity_id": "act_001",
                "checkpoint": "Cp2",
                "outcome": "passed",
                "control_id": "art25_cp2_unblocked",
                "system_id": "act_001",
                "art5_principles_integrated": {},
                "art35_dpia_precondition_met": True,
                "default_settings_verified": True,
                "default_settings_schedule_ref": "PbD-v1",
                "technical_measures_verified": True,
                "organisational_measures_verified": True,
                "conditions_or_remediations": None,
                "assessed_at": datetime.now(timezone.utc).isoformat(),
                "window_end": (datetime.now(timezone.utc) + timedelta(days=365)).isoformat(),
                "instrument_id": "gdpr-art25-v1",
                "instrument_version": "1.0",
            }
            fpath = os.path.join(tmpdir, "attestation_art25_cp2_unblocked_act_001.json")
            with open(fpath, "w", encoding="utf-8") as f:
                json.dump(cp2_data, f)

            result = get_art25_checkpoint_attestation(
                processing_activity_id="act_001",
                checkpoint="Cp1",
                attestation_store_path=tmpdir,
            )
            assert result is None

    def test_returns_attestation_for_matching_cp(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            now = datetime.now(timezone.utc).isoformat()
            window_end = (datetime.now(timezone.utc) + timedelta(days=365)).isoformat()
            # Write an attestation file that is valid for Cp2
            cp2_data = {
                "attestation_id": "att_cp2",
                "processing_activity_id": "act_001",
                "checkpoint": "Cp2",
                "outcome": "passed",
                "control_id": "art25_cp2_unblocked",
                "system_id": "act_001",
                "art5_principles_integrated": {"lawfulness": True},
                "art35_dpia_precondition_met": True,
                "default_settings_verified": True,
                "default_settings_schedule_ref": "PbD-v1",
                "technical_measures_verified": True,
                "organisational_measures_verified": True,
                "conditions_or_remediations": None,
                "assessed_at": now,
                "window_end": window_end,
                "instrument_id": "gdpr-art25-v1",
                "instrument_version": "1.0",
            }
            fpath = os.path.join(tmpdir, "attestation_art25_cp2_unblocked_act_001.json")
            with open(fpath, "w", encoding="utf-8") as f:
                json.dump(cp2_data, f)

            # Query for Cp2 attestation
            result = get_art25_checkpoint_attestation(
                processing_activity_id="act_001",
                checkpoint="Cp2",
                attestation_store_path=tmpdir,
            )
            assert result is not None
            assert result["checkpoint"] == "Cp2"
            assert result["attestation_id"] == "att_cp2"


# =============================================================================
# CHECKPOINT TESTS — runtime/compliance/gdpr/art25/checkpoints.py
# =============================================================================

from src.protocols.runtime.compliance.gdpr.art25.checkpoints import (
    Cp1Validator,
    Cp2Validator,
    Cp3Validator,
    CheckpointValidator,
    CheckpointValidationResult,
    Cp1Input,
    Cp2Input,
    Cp3Input,
)


class TestCp1Validator:
    """Cp1: Architecture Review checkpoint validation."""

    def test_cp1_requires_art5_legitimacy_basis(self):
        """Cp1 requires Art 5 legitimacy_basis attestation."""
        now = datetime.now(timezone.utc).isoformat()
        submission = Cp1Input(
            processing_activity_id="act_001",
            data_flow_diagram_ref="https://docs.example.com/data-flow.pdf",
            initial_purpose="credit_scoring",
            data_categories=("financial_data",),
            retention_period="5_years",
            privacy_risk_pre_assessment={},
            art5_legitimacy_basis_verified=False,  # missing
            art5_attestation_ref=None,
            submitted_at=now,
        )
        validator = Cp1Validator()
        result = validator.validate(submission)
        assert result.outcome == CheckpointOutcome.FAILED
        assert "Art 5" in result.reason or "legitimacy" in result.reason

    def test_cp1_pass_when_all_requirements_met(self):
        """Cp1 passes when all required evidence is present."""
        now = datetime.now(timezone.utc).isoformat()
        submission = Cp1Input(
            processing_activity_id="act_001",
            data_flow_diagram_ref="https://docs.example.com/data-flow.pdf",
            initial_purpose="credit_scoring",
            data_categories=("financial_data",),
            retention_period="5_years",
            privacy_risk_pre_assessment={"risk_001": "low"},
            art5_legitimacy_basis_verified=True,
            art5_attestation_ref="attestation_art5_legitimacy_basis_act_001.json",
            submitted_at=now,
        )
        validator = Cp1Validator()
        result = validator.validate(submission)
        assert result.outcome == CheckpointOutcome.PASSED

    def test_cp1_requires_data_flow_diagram(self):
        """Cp1 fails when data flow diagram is missing."""
        now = datetime.now(timezone.utc).isoformat()
        submission = Cp1Input(
            processing_activity_id="act_001",
            data_flow_diagram_ref=None,  # missing
            initial_purpose="credit_scoring",
            data_categories=("financial_data",),
            retention_period="5_years",
            privacy_risk_pre_assessment={},
            art5_legitimacy_basis_verified=True,
            art5_attestation_ref="attestation_art5_legitimacy_basis_act_001.json",
            submitted_at=now,
        )
        validator = Cp1Validator()
        result = validator.validate(submission)
        assert result.outcome == CheckpointOutcome.FAILED

    def test_cp1_requires_data_categories(self):
        """Cp1 fails when data categories are empty."""
        now = datetime.now(timezone.utc).isoformat()
        submission = Cp1Input(
            processing_activity_id="act_001",
            data_flow_diagram_ref="https://docs.example.com/data-flow.pdf",
            initial_purpose="credit_scoring",
            data_categories=(),  # empty
            retention_period="5_years",
            privacy_risk_pre_assessment={},
            art5_legitimacy_basis_verified=True,
            art5_attestation_ref="attestation_art5_legitimacy_basis_act_001.json",
            submitted_at=now,
        )
        validator = Cp1Validator()
        result = validator.validate(submission)
        assert result.outcome == CheckpointOutcome.FAILED


class TestCp2Validator:
    """Cp2: Feature Development checkpoint validation."""

    def test_cp2_requires_dpia_attestation(self):
        """Cp2 requires DPIA (Art 35) attestation."""
        now = datetime.now(timezone.utc).isoformat()
        submission = Cp2Input(
            processing_activity_id="act_001",
            technical_measures=[],
            organisational_measures=[],
            default_settings_guarantees=[],
            art35_dpia_attestation_ref=None,  # missing — DPIA required for Cp2
            art5_legitimacy_basis_verified=True,
            art5_attestation_ref="attestation_art5_legitimacy_basis_act_001.json",
            submitted_at=now,
        )
        validator = Cp2Validator()
        result = validator.validate(submission)
        assert result.outcome == CheckpointOutcome.FAILED
        assert "DPIA" in result.reason or "art35" in result.reason.lower()

    def test_cp2_requires_art5_legitimacy_basis(self):
        """Cp2 also requires Art 5 legitimacy basis."""
        now = datetime.now(timezone.utc).isoformat()
        submission = Cp2Input(
            processing_activity_id="act_001",
            technical_measures=[],
            organisational_measures=[],
            default_settings_guarantees=[],
            art35_dpia_attestation_ref="attestation_art35_dpia_complete_act_001.json",
            art5_legitimacy_basis_verified=False,  # missing
            art5_attestation_ref=None,
            submitted_at=now,
        )
        validator = Cp2Validator()
        result = validator.validate(submission)
        assert result.outcome == CheckpointOutcome.FAILED

    def test_cp2_pass_when_all_requirements_met(self):
        """Cp2 passes when DPIA + Art 5 + TOMs + default settings all verified."""
        now = datetime.now(timezone.utc).isoformat()
        submission = Cp2Input(
            processing_activity_id="act_001",
            technical_measures=[
                TechnicalMeasure(
                    measure_id="tm_001",
                    risk_ids=["risk_001"],
                    description="AES-256 encryption",
                    owner="security_team",
                    evidence_ref="https://docs.example.com/enc.pdf",
                    verification_method="document_review",
                )
            ],
            organisational_measures=[
                OrganisationalMeasure(
                    measure_id="om_001",
                    description="Privacy training",
                    owner="dpo",
                    evidence_ref="https://docs.example.com/training.pdf",
                    verification_method="attendance_record",
                )
            ],
            default_settings_guarantees=[
                DefaultSettingsGuarantee(
                    setting_name="data_retention_period",
                    contractual_value="90_days",
                    implemented_value="90_days",
                    verified=True,
                )
            ],
            art35_dpia_attestation_ref="attestation_art35_dpia_complete_act_001.json",
            art5_legitimacy_basis_verified=True,
            art5_attestation_ref="attestation_art5_legitimacy_basis_act_001.json",
            submitted_at=now,
        )
        validator = Cp2Validator()
        result = validator.validate(submission)
        assert result.outcome == CheckpointOutcome.PASSED
        assert result.technical_measures_verified is True
        assert result.organisational_measures_verified is True
        assert result.default_settings_verified is True

    def test_cp2_requires_default_settings_guarantees(self):
        """Cp2 fails when no default settings guarantees are provided."""
        now = datetime.now(timezone.utc).isoformat()
        submission = Cp2Input(
            processing_activity_id="act_001",
            technical_measures=[
                TechnicalMeasure(
                    measure_id="tm_001",
                    risk_ids=["risk_001"],
                    description="AES-256 encryption",
                    owner="security_team",
                    evidence_ref="https://docs.example.com/enc.pdf",
                    verification_method="document_review",
                )
            ],
            organisational_measures=[
                OrganisationalMeasure(
                    measure_id="om_001",
                    description="Privacy training",
                    owner="dpo",
                    evidence_ref="https://docs.example.com/training.pdf",
                    verification_method="attendance_record",
                )
            ],
            default_settings_guarantees=[],  # missing
            art35_dpia_attestation_ref="attestation_art35_dpia_complete_act_001.json",
            art5_legitimacy_basis_verified=True,
            art5_attestation_ref="attestation_art5_legitimacy_basis_act_001.json",
            submitted_at=now,
        )
        validator = Cp2Validator()
        result = validator.validate(submission)
        assert result.outcome == CheckpointOutcome.FAILED


class TestCp3Validator:
    """Cp3: Pre-Deployment Release checkpoint validation."""

    def test_cp3_requires_cp2_attestation(self):
        """Cp3 requires Cp2 checkpoint attestation."""
        now = datetime.now(timezone.utc).isoformat()
        submission = Cp3Input(
            processing_activity_id="act_001",
            cp2_attestation_ref=None,  # missing
            deployment_environment="production",
            final_verification={},
            submitted_at=now,
        )
        validator = Cp3Validator()
        result = validator.validate(submission)
        assert result.outcome == CheckpointOutcome.FAILED
        assert "Cp2" in result.reason

    def test_cp3_requires_production_environment(self):
        """Cp3 must be for production deployment."""
        now = datetime.now(timezone.utc).isoformat()
        submission = Cp3Input(
            processing_activity_id="act_001",
            cp2_attestation_ref="attestation_art25_cp2_unblocked_act_001.json",
            deployment_environment="development",  # not production
            final_verification={},
            submitted_at=now,
        )
        validator = Cp3Validator()
        result = validator.validate(submission)
        assert result.outcome == CheckpointOutcome.FAILED

    def test_cp3_pass_when_cp2_complete_and_production(self):
        """Cp3 passes when Cp2 is complete and deployment is to production."""
        now = datetime.now(timezone.utc).isoformat()
        submission = Cp3Input(
            processing_activity_id="act_001",
            cp2_attestation_ref="attestation_art25_cp2_unblocked_act_001.json",
            deployment_environment="production",
            final_verification={
                "default_settings": "verified",
                "tom_verification": "verified",
            },
            submitted_at=now,
        )
        validator = Cp3Validator()
        result = validator.validate(submission)
        assert result.outcome == CheckpointOutcome.PASSED


class TestCheckpointValidationResult:
    """CheckpointValidationResult dataclass."""

    def test_result_to_dict(self):
        now = datetime.now(timezone.utc).isoformat()
        result = CheckpointValidationResult(
            processing_activity_id="act_001",
            checkpoint="Cp1",
            outcome=CheckpointOutcome.PASSED,
            reason="All requirements met",
            art5_principles_integrated={"lawfulness": True},
            art35_dpia_precondition_met=False,
            technical_measures_verified=False,
            organisational_measures_verified=False,
            default_settings_verified=False,
            conditions_or_remediations=None,
            assessed_at=now,
        )
        d = result.to_dict()
        assert d["outcome"] == "passed"
        assert d["checkpoint"] == "Cp1"


# =============================================================================
# DEFAULT SETTINGS VERIFIER — runtime/compliance/gdpr/art25/default_settings.py
# =============================================================================

from src.protocols.runtime.compliance.gdpr.art25.default_settings import (
    DefaultSettingsVerifier,
    PrivacyByDesignSchedule,
    DefaultSettingsComparison,
    DefaultSettingsMismatch,
)


class TestDefaultSettingsVerifier:
    """DefaultSettingsVerifier — compares config against Privacy-by-Design Schedule."""

    def test_verifier_identifies_matching_settings(self):
        schedule = PrivacyByDesignSchedule(
            processing_activity_id="act_001",
            version="v1",
            guarantees=[
                DefaultSettingsGuarantee(
                    setting_name="data_retention_period",
                    contractual_value="90_days",
                    implemented_value="90_days",
                    verified=True,
                ),
                DefaultSettingsGuarantee(
                    setting_name="encryption_at_rest",
                    contractual_value="AES-256",
                    implemented_value="AES-256",
                    verified=True,
                ),
            ],
        )
        verifier = DefaultSettingsVerifier()
        comparison = verifier.verify(schedule)
        assert comparison.all_matched is True
        assert len(comparison.mismatches) == 0

    def test_verifier_identifies_mismatched_settings(self):
        schedule = PrivacyByDesignSchedule(
            processing_activity_id="act_001",
            version="v1",
            guarantees=[
                DefaultSettingsGuarantee(
                    setting_name="data_retention_period",
                    contractual_value="90_days",
                    implemented_value="180_days",  # mismatch
                    verified=False,
                ),
            ],
        )
        verifier = DefaultSettingsVerifier()
        comparison = verifier.verify(schedule)
        assert comparison.all_matched is False
        assert len(comparison.mismatches) == 1
        assert comparison.mismatches[0].setting_name == "data_retention_period"
        assert comparison.mismatches[0].contractual_value == "90_days"
        assert comparison.mismatches[0].implemented_value == "180_days"


# =============================================================================
# MEASURES / TOMS — runtime/compliance/gdpr/art25/measures.py
# =============================================================================

from src.protocols.runtime.compliance.gdpr.art25.measures import (
    TOMVerifier,
    TOMVerificationResult,
    TechnicalMeasureValidator,
    OrganisationalMeasureValidator,
)


class TestTOMVerifier:
    """TOMVerifier — evaluates TOMs against DPIA risk assessments."""

    def test_technical_measure_addresses_risk(self):
        """A technical measure that addresses a DPIA risk passes verification."""
        from src.protocols.runtime.compliance.gdpr.art35.schema import RiskAssessment, Likelihood, Severity, RiskLevel

        risk = RiskAssessment(
            risk_id="risk_001",
            description="Data breach risk",
            affected_data_subjects=("customers",),
            likelihood=Likelihood.POSSIBLE,
            severity=Severity.CONSIDERABLE,
            initial_risk_level=RiskLevel.MEDIUM,
        )

        measure = TechnicalMeasure(
            measure_id="tm_001",
            risk_ids=("risk_001",),
            description="AES-256 encryption at rest",
            owner="security_team",
            evidence_ref="https://docs.example.com/enc.pdf",
            verification_method="document_review",
        )

        verifier = TechnicalMeasureValidator()
        result = verifier.validate(measure, [risk])
        assert result.passed is True
        assert result.measure_id == "tm_001"
        assert result.addressed_risk_ids == ("risk_001",)

    def test_technical_measure_without_risk_id_fails(self):
        """A technical measure without a DPIA risk reference fails verification."""
        measure = TechnicalMeasure(
            measure_id="tm_orphan",
            risk_ids=(),  # no risk reference
            description="Some unrelated measure",
            owner="team",
            evidence_ref="https://docs.example.com/doc.pdf",
            verification_method="document_review",
        )

        verifier = TechnicalMeasureValidator()
        result = verifier.validate(measure, [])
        assert result.passed is False
        assert "no DPIA risk" in result.reason or "not in the DPIA" in result.reason


# =============================================================================
# ENGINE TESTS — runtime/compliance/gdpr/art25/engine.py
# =============================================================================

from src.protocols.runtime.compliance.gdpr.art25.engine import (
    Art25DesignEngine,
    Art25AssessmentResult,
    PrivacyByDesignCheckpoints,
)


class TestArt25DesignEngine:
    """Art25DesignEngine — orchestrates all three checkpoints."""

    def test_run_cp1_architecture_review(self):
        """Run Cp1 and produce Art25CheckpointAttestation."""
        with tempfile.TemporaryDirectory() as tmpdir:
            engine = Art25DesignEngine(attestation_store_path=tmpdir)
            now = datetime.now(timezone.utc).isoformat()

            submission = CheckpointSubmission(
                processing_activity_id="act_001",
                checkpoint="Cp1",
                data_flow_diagram_ref="https://docs.example.com/dfd.pdf",
                initial_purpose="credit_scoring",
                data_categories=("financial_data",),
                retention_period="5_years",
                privacy_risk_pre_assessment={},
                art5_legitimacy_basis_verified=True,
                art5_attestation_ref="attestation_art5_legitimacy_basis_act_001.json",
                submitted_at=now,
            )

            result = engine.run_checkpoint("act_001", submission)
            assert isinstance(result, Art25AssessmentResult)
            att = result.attestation
            assert att.checkpoint == "Cp1"
            assert att.instrument_id == "gdpr-art25-v1"

    def test_engine_requires_dpia_for_cp2(self):
        """Cp2 without DPIA attestation fails."""
        with tempfile.TemporaryDirectory() as tmpdir:
            engine = Art25DesignEngine(attestation_store_path=tmpdir)
            now = datetime.now(timezone.utc).isoformat()

            submission = CheckpointSubmission(
                processing_activity_id="act_001",
                checkpoint="Cp2",
                technical_measures=[
                    TechnicalMeasure(
                        measure_id="tm_001",
                        risk_ids=["risk_001"],
                        description="Encryption",
                        owner="security",
                        evidence_ref="doc.pdf",
                        verification_method="review",
                    )
                ],
                organisational_measures=[],
                default_settings_guarantees=[
                    DefaultSettingsGuarantee(
                        setting_name="retention",
                        contractual_value="90_days",
                        implemented_value="90_days",
                        verified=True,
                    )
                ],
                art35_dpia_attestation_ref=None,  # missing
                art5_legitimacy_basis_verified=True,
                art5_attestation_ref="attestation_art5_legitimacy_basis_act_001.json",
                submitted_at=now,
            )

            result = engine.run_checkpoint("act_001", submission)
            att = result.attestation
            assert att.outcome == CheckpointOutcome.FAILED
            assert "DPIA" in result.validation_details.get("reason", "")

    def test_engine_requires_cp2_for_cp3(self):
        """Cp3 without Cp2 attestation fails."""
        with tempfile.TemporaryDirectory() as tmpdir:
            engine = Art25DesignEngine(attestation_store_path=tmpdir)
            now = datetime.now(timezone.utc).isoformat()

            submission = CheckpointSubmission(
                processing_activity_id="act_001",
                checkpoint="Cp3",
                cp2_attestation_ref=None,  # missing Cp2
                deployment_environment="production",
                final_verification={},
                submitted_at=now,
            )

            result = engine.run_checkpoint("act_001", submission)
            att = result.attestation
            assert att.outcome == CheckpointOutcome.FAILED

    def test_full_three_checkpoint_flow(self):
        """Full flow: Cp1 -> Cp2 -> Cp3 with all preconditions met."""
        with tempfile.TemporaryDirectory() as tmpdir:
            engine = Art25DesignEngine(attestation_store_path=tmpdir)
            now = datetime.now(timezone.utc).isoformat()

            # Cp1
            cp1_submission = CheckpointSubmission(
                processing_activity_id="act_001",
                checkpoint="Cp1",
                data_flow_diagram_ref="https://docs.example.com/dfd.pdf",
                initial_purpose="credit_scoring",
                data_categories=("financial_data",),
                retention_period="5_years",
                privacy_risk_pre_assessment={},
                art5_legitimacy_basis_verified=True,
                art5_attestation_ref="attestation_art5_legitimacy_basis_act_001.json",
                submitted_at=now,
            )
            cp1_result = engine.run_checkpoint("act_001", cp1_submission)
            assert cp1_result.attestation.outcome == CheckpointOutcome.PASSED

            # Cp2 — needs DPIA
            cp2_submission = CheckpointSubmission(
                processing_activity_id="act_001",
                checkpoint="Cp2",
                technical_measures=[
                    TechnicalMeasure(
                        measure_id="tm_001",
                        risk_ids=["risk_001"],
                        description="Encryption",
                        owner="security",
                        evidence_ref="doc.pdf",
                        verification_method="review",
                    )
                ],
                organisational_measures=[
                    OrganisationalMeasure(
                        measure_id="om_001",
                        description="Training",
                        owner="dpo",
                        evidence_ref="training.pdf",
                        verification_method="attendance",
                    )
                ],
                default_settings_guarantees=[
                    DefaultSettingsGuarantee(
                        setting_name="retention",
                        contractual_value="90_days",
                        implemented_value="90_days",
                        verified=True,
                    )
                ],
                art35_dpia_attestation_ref="attestation_art35_dpia_complete_act_001.json",
                art5_legitimacy_basis_verified=True,
                art5_attestation_ref="attestation_art5_legitimacy_basis_act_001.json",
                submitted_at=now,
            )
            cp2_result = engine.run_checkpoint("act_001", cp2_submission)
            assert cp2_result.attestation.outcome == CheckpointOutcome.PASSED

            # Cp3
            cp3_submission = CheckpointSubmission(
                processing_activity_id="act_001",
                checkpoint="Cp3",
                cp2_attestation_ref="attestation_art25_cp2_unblocked_act_001.json",
                deployment_environment="production",
                final_verification={
                    "default_settings": "verified",
                    "tom_verification": "verified",
                },
                submitted_at=now,
            )
            cp3_result = engine.run_checkpoint("act_001", cp3_submission)
            assert cp3_result.attestation.outcome == CheckpointOutcome.PASSED

            # All three checkpoints passed — design attestation should be available
            design_att = engine.get_design_attestation("act_001")
            assert design_att is not None
            assert design_att.all_checkpoints_passed is True
            assert len(design_att.checkpoint_attestations) == 3

    def test_get_design_attestation_after_partial_flow(self):
        """Design attestation not available until all checkpoints complete."""
        with tempfile.TemporaryDirectory() as tmpdir:
            engine = Art25DesignEngine(attestation_store_path=tmpdir)
            now = datetime.now(timezone.utc).isoformat()

            # Only Cp1 complete
            cp1_submission = CheckpointSubmission(
                processing_activity_id="act_001",
                checkpoint="Cp1",
                data_flow_diagram_ref="https://docs.example.com/dfd.pdf",
                initial_purpose="credit_scoring",
                data_categories=("financial_data",),
                retention_period="5_years",
                privacy_risk_pre_assessment={},
                art5_legitimacy_basis_verified=True,
                art5_attestation_ref="attestation_art5_legitimacy_basis_act_001.json",
                submitted_at=now,
            )
            engine.run_checkpoint("act_001", cp1_submission)

            design_att = engine.get_design_attestation("act_001")
            assert design_att is None  # Not all checkpoints passed


class TestPrivacyByDesignCheckpoints:
    """PrivacyByDesignCheckpoints enum."""

    def test_checkpoint_order(self):
        checkpoints = list(PrivacyByDesignCheckpoints)
        assert checkpoints[0] == PrivacyByDesignCheckpoints.CP1
        assert checkpoints[1] == PrivacyByDesignCheckpoints.CP2
        assert checkpoints[2] == PrivacyByDesignCheckpoints.CP3
        assert len(checkpoints) == 3
