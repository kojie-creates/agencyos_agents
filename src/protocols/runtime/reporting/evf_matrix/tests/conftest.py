"""Pytest fixtures for EVF matrix renderer tests."""
from __future__ import annotations

import pytest

from src.protocols.runtime.evf.engine._result import (
    AISystem,
    ArchetypeHit,
    CompositeIndicators,
    DomainResult,
    EVFResult,
    RiskSignal,
)
from src.protocols.runtime.reporting.chrome import ChromeContext, DocType


@pytest.fixture
def sample_evf_result() -> EVFResult:
    """Canned EVFResult with 3 domains for render tests."""
    return EVFResult(
        session_id="evf-test-500-001",
        generated_at="2026-05-07T12:00:00+00:00",
        schema_version="2.1.0",
        evf_version="evf-engine-v2",
        domain_results=(
            DomainResult(
                domain_id=1,
                domain_key="execution_boundary_ownership",
                domain_label="Execution Boundary Ownership",
                risk_signal=RiskSignal.GAP,
                confidence="high",
                question_answers={
                    "ebo_system_and_decision_type": "Internal loan approval system",
                    "ebo_governance_auditor_alignment": "Same entity operates and audits",
                },
                session_notes="Overlap between operator and auditor",
                derived_indicators={"execution_boundary_owned_by_operator": True},
            ),
            DomainResult(
                domain_id=2,
                domain_key="incentive_alignment",
                domain_label="Incentive Alignment",
                risk_signal=RiskSignal.CRITICAL,
                confidence="high",
                question_answers={
                    "ia_operator_benefit_mechanism": "Revenue linked to approval speed",
                },
                session_notes="Financial incentive to bypass controls",
                derived_indicators={"incentive_inversion_present": True},
            ),
            DomainResult(
                domain_id=3,
                domain_key="adoption_pathway",
                domain_label="Adoption Pathway",
                risk_signal=RiskSignal.PASS,
                confidence="medium",
                question_answers={
                    "ap_voluntary_or_mandated": "Voluntary with pending mandate",
                },
                session_notes="Preparing for mandate proactively",
                derived_indicators={"mandate_applies": False},
            ),
        ),
        composite_indicators=CompositeIndicators(
            execution_boundary_owned_by_operator=True,
            incentive_inversion_present=True,
            mandate_applies=False,
            adversarial_robustness_demonstrated=False,
            drift_detection_active=False,
        ),
        archetype_hits=(),
        system_count=1,
        systems=(
            AISystem(
                system_index=1,
                name="Loan Decision Engine",
                vendor="Internal",
                high_risk_classified=True,
                intended_purpose="Automated loan approval decisions",
            ),
        ),
        practitioner_recommendations=(
            "Separate audit from operations",
        ),
    )


@pytest.fixture
def chrome_context() -> ChromeContext:
    """Minimal ChromeContext for PDF pipeline tests."""
    return ChromeContext(
        doc_type=DocType.MATRIX,
        practitioner_name="Test Practitioner",
        client_org="Test Corp",
        report_ref="MAT-500-TEST",
        date="2026-05-07",
        title="EVF Compliance Matrix",
        subtitle="Test Render",
        disclaimer_text="Confidential test document",
    )
