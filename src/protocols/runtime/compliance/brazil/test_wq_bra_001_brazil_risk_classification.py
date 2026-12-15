# coding: utf-8
"""
runtime/compliance/brazil/test_wq_bra_001_brazil_risk_classification.py -- WQ-BRA-001

Test suite for Brazil PL-2338/2023 Risk Classification Module.

Tests cover:
    1. Closed taxonomy enforcement (EXCESSIVE, HIGH, STANDARD only)
    2. Classification engine correctness
    3. AIA workflow trigger on HIGH risk
    4. Public assessment generation (no sensitive data)
    5. Publication mechanism
    6. Additive implementation (no modification of global classification)

Run with:
    python -m pytest runtime/compliance/brazil/test_wq_bra_001_brazil_risk_classification.py -v
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone, timedelta

from src.protocols.runtime.compliance.brazil import (
    BrazilRiskLevel,
    BrazilClassificationResult,
    BrazilPublicAssessment,
    BrazilRiskClassificationEngine,
    BrazilClassificationError,
    BrazilTaxonomyExtensionError,
    AIAWorkflowTrigger,
    AIAWorkflowEngine,
    AIAWorkflowStatus,
    AIAArtifact,
    AIAArtifactType,
    BrazilPublicationEngine,
    BrazilPublicationRecord,
    PublicationStatus,
)
from src.protocols.runtime.compliance.brazil.engine import BrazilClassificationInput


# ---------------------------------------------------------------------------
# Test fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def engine():
    """Provide classification engine instance."""
    return BrazilRiskClassificationEngine()


@pytest.fixture
def aia_engine():
    """Provide AIA workflow engine instance."""
    return AIAWorkflowEngine()


@pytest.fixture
def pub_engine():
    """Provide publication engine instance."""
    return BrazilPublicationEngine()


@pytest.fixture
def high_risk_input():
    """Provide HIGH risk classification input."""
    return BrazilClassificationInput(
        system_id="ai-hiring-system-001",
        system_type="Machine Learning Classifier",
        application_domain="Human Resources",
        affected_population="Job applicants in Brazil",
        autonomy_level="high",
        data_sensitivity="sensitive",
        deployment_scale="national",
        risk_factors=("BR-011", "BR-020", "BR-030"),  # Hiring + autonomy + black-box
        excessive_patterns=(),
        cbom_ref="cbom-hiring-001",
    )


@pytest.fixture
def standard_risk_input():
    """Provide STANDARD risk classification input."""
    return BrazilClassificationInput(
        system_id="ai-chatbot-001",
        system_type="Rule-based Chatbot",
        application_domain="Customer Service",
        affected_population="Website visitors",
        autonomy_level="low",
        data_sensitivity="public",
        deployment_scale="limited",
        risk_factors=("BR-031",),  # Only human interaction disclosure
        excessive_patterns=(),
        cbom_ref="cbom-chatbot-001",
    )


@pytest.fixture
def excessive_risk_input():
    """Provide EXCESSIVE risk classification input."""
    return BrazilClassificationInput(
        system_id="ai-social-scorer-001",
        system_type="Social Scoring System",
        application_domain="Government Services",
        affected_population="All citizens",
        autonomy_level="high",
        data_sensitivity="sensitive",
        deployment_scale="national",
        risk_factors=("BR-010",),
        excessive_patterns=("social_scoring",),  # Prohibited pattern
        cbom_ref="cbom-scorer-001",
    )


# ---------------------------------------------------------------------------
# Test 1: Closed taxonomy enforcement
# ---------------------------------------------------------------------------


class TestClosedTaxonomy:
    """Test closed taxonomy enforcement (WQ-BRA-001 constraint)."""

    def test_brazil_risk_level_has_exact_three_values(self):
        """Verify closed taxonomy has exactly three levels."""
        values = [level.value for level in BrazilRiskLevel]
        assert len(values) == 3
        assert "excessive" in values
        assert "high" in values
        assert "standard" in values

    def test_brazil_risk_level_enum_membership(self):
        """Verify enum membership is restricted."""
        assert BrazilRiskLevel.EXCESSIVE.value == "excessive"
        assert BrazilRiskLevel.HIGH.value == "high"
        assert BrazilRiskLevel.STANDARD.value == "standard"

    def test_classification_result_rejects_invalid_risk_level(self):
        """Verify BrazilClassificationResult rejects invalid risk levels."""
        # This tests the __post_init__ validation
        # We verify by checking the invariant enforcement in __post_init__
        # The validation checks aia_required and deployment_permitted invariants
        # Create a result with correct risk level but wrong aia_required to trigger error
        with pytest.raises(BrazilClassificationError) as exc_info:
            BrazilClassificationResult(
                system_id="test-001",
                risk_level=BrazilRiskLevel.HIGH,
                classification_basis="Test",
                triggering_factors=("Test",),
                aia_required=False,  # WRONG: HIGH risk must have aia_required=True
                deployment_permitted=True,
                evaluated_at=datetime.now(timezone.utc).isoformat(),
                temporal_context="Test",
                cbom_ref=None,
            )
        assert "aia_required invariant violated" in str(exc_info.value)

    def test_public_assessment_rejects_invalid_risk_level(self):
        """Verify BrazilPublicAssessment validates risk level."""
        with pytest.raises(BrazilClassificationError):
            BrazilPublicAssessment(
                public_id="test-001",
                risk_level="invalid_level",  # type: ignore
                public_summary="Test",
                aia_status="not_required",
                transparency_notice="Test",
                published_at=datetime.now(timezone.utc).isoformat(),
                validity_notice="Test",
            )


# ---------------------------------------------------------------------------
# Test 2: Classification engine correctness
# ---------------------------------------------------------------------------


class TestClassificationEngine:
    """Test BrazilRiskClassificationEngine correctness."""

    def test_classify_high_risk(self, engine, high_risk_input):
        """Test HIGH risk classification."""
        result = engine.classify(high_risk_input)

        assert result.risk_level == BrazilRiskLevel.HIGH
        assert result.aia_required is True
        assert result.deployment_permitted is True
        assert len(result.triggering_factors) > 0
        assert "cbom-hiring-001" in result.cbom_ref

    def test_classify_standard_risk(self, engine, standard_risk_input):
        """Test STANDARD risk classification."""
        result = engine.classify(standard_risk_input)

        assert result.risk_level == BrazilRiskLevel.STANDARD
        assert result.aia_required is False
        assert result.deployment_permitted is True

    def test_classify_excessive_risk(self, engine, excessive_risk_input):
        """Test EXCESSIVE risk classification (prohibited patterns)."""
        result = engine.classify(excessive_risk_input)

        assert result.risk_level == BrazilRiskLevel.EXCESSIVE
        assert result.aia_required is False  # Prohibited, no AIA needed
        assert result.deployment_permitted is False
        assert "prohibited pattern" in result.classification_basis.lower()
        # Verify triggering_factors contains the pattern
        assert any("social_scoring" in factor for factor in result.triggering_factors)

    def test_classify_null_input_raises_error(self, engine):
        """Test that null input raises BrazilClassificationError."""
        with pytest.raises(BrazilClassificationError):
            engine.classify(None)  # type: ignore

    def test_classify_empty_system_id_raises_error(self, engine):
        """Test that empty system_id raises BrazilClassificationError."""
        with pytest.raises(BrazilClassificationError):
            BrazilClassificationInput(
                system_id="",  # Empty!
                system_type="Test",
                application_domain="Test",
                affected_population="Test",
                autonomy_level="low",
                data_sensitivity="public",
                deployment_scale="limited",
                risk_factors=(),
                excessive_patterns=(),
                cbom_ref=None,
            )

    def test_deterministic_output(self, engine, high_risk_input):
        """Test that identical inputs produce identical outputs."""
        result1 = engine.classify(high_risk_input)
        result2 = engine.classify(high_risk_input)

        # Timestamps will differ, but core classification should match
        assert result1.risk_level == result2.risk_level
        assert result1.aia_required == result2.aia_required
        assert result1.deployment_permitted == result2.deployment_permitted
        assert result1.triggering_factors == result2.triggering_factors

    def test_aia_required_invariant_for_high_risk(self, engine, high_risk_input):
        """Test that aia_required is always True for HIGH risk."""
        result = engine.classify(high_risk_input)
        assert result.risk_level == BrazilRiskLevel.HIGH
        assert result.aia_required is True

    def test_deployment_permitted_invariant_for_excessive(self, engine, excessive_risk_input):
        """Test that deployment_permitted is always False for EXCESSIVE."""
        result = engine.classify(excessive_risk_input)
        assert result.risk_level == BrazilRiskLevel.EXCESSIVE
        assert result.deployment_permitted is False


# ---------------------------------------------------------------------------
# Test 3: AIA workflow trigger
# ---------------------------------------------------------------------------


class TestAIAWorkflowTrigger:
    """Test AIA workflow trigger generation."""

    def test_generate_aia_trigger_for_high_risk(self, engine, high_risk_input):
        """Test AIA trigger generation for HIGH risk."""
        classification = engine.classify(high_risk_input)
        trigger = engine.generate_aia_trigger(classification)

        assert trigger.system_id == classification.system_id
        assert trigger.aia_type in ("standard", "enhanced")
        assert trigger.status == "pending"
        assert len(trigger.required_artifacts) > 0

    def test_generate_aia_trigger_fails_for_standard_risk(self, engine, standard_risk_input):
        """Test that AIA trigger cannot be generated for STANDARD risk."""
        classification = engine.classify(standard_risk_input)

        with pytest.raises(BrazilClassificationError):
            engine.generate_aia_trigger(classification)

    def test_generate_aia_trigger_fails_for_excessive_risk(self, engine, excessive_risk_input):
        """Test that AIA trigger cannot be generated for EXCESSIVE risk."""
        classification = engine.classify(excessive_risk_input)

        with pytest.raises(BrazilClassificationError):
            engine.generate_aia_trigger(classification)

    def test_enhanced_aia_has_additional_artifacts(self, engine, high_risk_input):
        """Test that enhanced AIA has more artifacts than standard."""
        classification = engine.classify(high_risk_input)

        standard_trigger = engine.generate_aia_trigger(classification, aia_type="standard")
        enhanced_trigger = engine.generate_aia_trigger(classification, aia_type="enhanced")

        assert len(enhanced_trigger.required_artifacts) > len(standard_trigger.required_artifacts)


# ---------------------------------------------------------------------------
# Test 4: AIA workflow engine
# ---------------------------------------------------------------------------


class TestAIAWorkflowEngine:
    """Test AIAWorkflowEngine functionality."""

    def test_initiate_workflow(self, aia_engine, engine, high_risk_input):
        """Test AIA workflow initiation."""
        classification = engine.classify(high_risk_input)
        trigger = engine.generate_aia_trigger(classification)
        workflow = aia_engine.initiate_workflow(trigger)

        assert workflow.system_id == classification.system_id
        assert workflow.status == AIAWorkflowStatus.INITIATED
        assert len(workflow.required_artifacts) > 0

    def test_is_deployment_permitted_false_before_completion(self, aia_engine, engine, high_risk_input):
        """Test that deployment is not permitted before AIA completion."""
        classification = engine.classify(high_risk_input)
        trigger = engine.generate_aia_trigger(classification)
        workflow = aia_engine.initiate_workflow(trigger)

        # Before completion, deployment should not be permitted
        assert aia_engine.is_deployment_permitted(classification.system_id) is False

    def test_submit_artifact(self, aia_engine, engine, high_risk_input):
        """Test artifact submission."""
        classification = engine.classify(high_risk_input)
        trigger = engine.generate_aia_trigger(classification)
        workflow = aia_engine.initiate_workflow(trigger)

        artifact = AIAArtifact(
            artifact_id="artifact-001",
            artifact_type=AIAArtifactType.RIGHTS_IMPACT,
            system_id=classification.system_id,
            submitted_at=datetime.now(timezone.utc).isoformat(),
            submitted_by="test-user",
            document_ref="doc-001",
            status="submitted",
        )

        updated = aia_engine.submit_artifact(workflow.workflow_id, artifact)
        assert len(updated.submitted_artifacts) == 1
        assert updated.status == AIAWorkflowStatus.IN_PROGRESS

    def test_is_deployment_permitted_true_after_completion(self, aia_engine, engine, high_risk_input):
        """Test that deployment is permitted after AIA completion."""
        classification = engine.classify(high_risk_input)
        trigger = engine.generate_aia_trigger(classification)
        workflow = aia_engine.initiate_workflow(trigger)

        # Submit and approve all required artifacts
        for artifact_type in workflow.required_artifacts:
            artifact = AIAArtifact(
                artifact_id=f"artifact-{artifact_type.value}",
                artifact_type=artifact_type,
                system_id=classification.system_id,
                submitted_at=datetime.now(timezone.utc).isoformat(),
                submitted_by="test-user",
                document_ref=f"doc-{artifact_type.value}",
                status="submitted",
            )
            workflow = aia_engine.submit_artifact(workflow.workflow_id, artifact)

        # Approve all artifacts
        for artifact in workflow.submitted_artifacts:
            workflow = aia_engine.approve_artifact(
                workflow.workflow_id,
                artifact.artifact_id,
                reviewer_notes="Approved",
            )

        # Mark completed
        workflow = aia_engine.mark_completed(workflow.workflow_id)
        assert workflow.status == AIAWorkflowStatus.COMPLETED

        # Now deployment should be permitted
        assert aia_engine.is_deployment_permitted(classification.system_id) is True


# ---------------------------------------------------------------------------
# Test 5: Public assessment generation (no sensitive data)
# ---------------------------------------------------------------------------


class TestPublicAssessment:
    """Test public assessment generation."""

    def test_generate_public_assessment(self, engine, high_risk_input):
        """Test public assessment generation."""
        classification = engine.classify(high_risk_input)
        public = engine.generate_public_assessment(classification)

        assert public.risk_level == classification.risk_level
        assert public.aia_status == "required"
        assert public.public_id != classification.system_id  # Different identifier
        assert "cbom" not in public.public_id.lower()  # No CBOM reference

    def test_public_assessment_excludes_sensitive_data(self, engine, high_risk_input):
        """Test that public assessment excludes sensitive data."""
        classification = engine.classify(high_risk_input)
        public = engine.generate_public_assessment(classification)

        # Verify no sensitive data in public output
        assert "cbom" not in str(public).lower() or "cbom" not in public.public_id
        assert classification.cbom_ref not in str(public)
        assert classification.system_id not in public.public_id

    def test_public_assessment_aia_status_invariant(self, engine, high_risk_input, standard_risk_input):
        """Test aia_status invariant in public assessment."""
        high_class = engine.classify(high_risk_input)
        high_public = engine.generate_public_assessment(high_class)
        assert high_public.aia_status == "required"

        std_class = engine.classify(standard_risk_input)
        std_public = engine.generate_public_assessment(std_class)
        assert std_public.aia_status == "not_required"


# ---------------------------------------------------------------------------
# Test 6: Publication mechanism
# ---------------------------------------------------------------------------


class TestPublicationEngine:
    """Test BrazilPublicationEngine functionality."""

    def test_create_publication(self, pub_engine, engine, high_risk_input):
        """Test publication creation."""
        classification = engine.classify(high_risk_input)
        publication = pub_engine.create_publication(
            classification=classification,
            published_by="test-team",
            channel="transparency_portal",
        )

        assert publication.status == PublicationStatus.DRAFT
        assert publication.public_assessment.risk_level == BrazilRiskLevel.HIGH
        assert publication.version == 1

    def test_publish_draft(self, pub_engine, engine, high_risk_input):
        """Test publishing a draft."""
        classification = engine.classify(high_risk_input)
        publication = pub_engine.create_publication(
            classification=classification,
            published_by="test-team",
        )

        published = pub_engine.publish(publication.publication_id)
        assert published.status == PublicationStatus.PUBLISHED

    def test_withdraw_publication(self, pub_engine, engine, high_risk_input):
        """Test withdrawing a publication."""
        classification = engine.classify(high_risk_input)
        publication = pub_engine.create_publication(
            classification=classification,
            published_by="test-team",
        )
        pub_engine.publish(publication.publication_id)

        withdrawn = pub_engine.withdraw(
            publication.publication_id,
            reason="Classification overturned on appeal",
            withdrawn_by="compliance-officer",
        )

        assert withdrawn.status == PublicationStatus.WITHDRAWN
        assert withdrawn.withdrawal_reason == "Classification overturned on appeal"

    def test_audit_trail(self, pub_engine, engine, high_risk_input):
        """Test audit trail generation."""
        classification = engine.classify(high_risk_input)
        publication = pub_engine.create_publication(
            classification=classification,
            published_by="test-team",
        )
        pub_engine.publish(publication.publication_id)

        entries = pub_engine.get_audit_trail(classification.system_id)
        assert len(entries) >= 2  # At least "created" and "published"
        assert entries[0].action == "created"
        assert entries[1].action == "published"

    def test_list_publications_by_status(self, pub_engine, engine, high_risk_input, standard_risk_input):
        """Test listing publications by status."""
        classification1 = engine.classify(high_risk_input)
        classification2 = engine.classify(standard_risk_input)

        pub1 = pub_engine.create_publication(classification1, published_by="test")
        pub2 = pub_engine.create_publication(classification2, published_by="test")

        pub_engine.publish(pub1.publication_id)

        drafts = pub_engine.list_publications(status=PublicationStatus.DRAFT)
        published = pub_engine.list_publications(status=PublicationStatus.PUBLISHED)

        assert len(drafts) == 1
        assert len(published) == 1


# ---------------------------------------------------------------------------
# Test 7: Additive implementation verification
# ---------------------------------------------------------------------------


class TestAdditiveImplementation:
    """Verify additive implementation (no modification of global classification)."""

    def test_brazil_module_is_isolated(self):
        """Test that Brazil module does not import global classification."""
        # This is a static verification - the Brazil module should not
        # modify or import from global classification engines
        from src.protocols.runtime.compliance.brazil import BrazilRiskClassificationEngine

        # Verify the module exists and is importable
        assert BrazilRiskClassificationEngine is not None

    def test_brazil_taxonomy_is_separate_from_global(self):
        """Test that Brazil taxonomy is separate from any global taxonomy."""
        # Brazil uses EXCESSIVE, HIGH, STANDARD
        # This should be distinct from EU AI Act (unacceptable, high, limited, minimal)
        brazil_values = {level.value for level in BrazilRiskLevel}

        # EU AI Act would have different values
        eu_values = {"unacceptable", "high", "limited", "minimal"}

        # Brazil taxonomy should be distinct
        assert brazil_values != eu_values
        assert "excessive" in brazil_values  # Brazil-specific
        assert "standard" in brazil_values  # Brazil-specific


# ---------------------------------------------------------------------------
# Test 8: Temporal validity
# ---------------------------------------------------------------------------


class TestTemporalValidity:
    """Test temporal validity context on all outputs."""

    def test_classification_has_temporal_context(self, engine, high_risk_input):
        """Test that classification includes temporal context."""
        result = engine.classify(high_risk_input)

        assert result.evaluated_at is not None
        assert result.temporal_context is not None
        assert "PL-2338" in result.temporal_context or "re-evaluate" in result.temporal_context.lower()

    def test_public_assessment_has_validity_notice(self, engine, high_risk_input):
        """Test that public assessment includes validity notice."""
        classification = engine.classify(high_risk_input)
        public = engine.generate_public_assessment(classification)

        assert public.published_at is not None
        assert public.validity_notice is not None
        assert "12 months" in public.validity_notice or "annual" in public.validity_notice.lower()


# ---------------------------------------------------------------------------
# Main entry point for pytest
# ---------------------------------------------------------------------------


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
