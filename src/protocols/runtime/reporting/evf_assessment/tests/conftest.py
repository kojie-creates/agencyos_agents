"""Pytest fixtures for EVF assessment renderer tests (WQ-UNI-501)."""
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
    """Canned EVFResult with 2 domains + archetypes + recommendations."""
    return EVFResult(
        session_id="evf-test-501-001",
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
                session_notes="Operator-auditor overlap detected",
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
                session_notes="Financial incentive inversion present",
                derived_indicators={"incentive_inversion_present": True},
            ),
        ),
        composite_indicators=CompositeIndicators(
            execution_boundary_owned_by_operator=True,
            incentive_inversion_present=True,
            mandate_applies=False,
            adversarial_robustness_demonstrated=False,
            drift_detection_active=False,
        ),
        archetype_hits=(
            ArchetypeHit(
                archetype="curatorial_parasite",
                detected=True,
                confidence="high",
                evidence=("Operator controls evidence generation",),
            ),
            ArchetypeHit(
                archetype="incentive_inversion",
                detected=True,
                confidence="high",
                evidence=("Revenue linked to approval speed",),
            ),
        ),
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
            "Separate audit function from operations",
            "Implement incentive-neutral governance gates",
        ),
    )


@pytest.fixture
def empty_evf_result() -> EVFResult:
    """Minimal EVFResult with no domain data."""
    return EVFResult(
        session_id="evf-test-501-empty",
        generated_at="2026-05-07T12:00:00+00:00",
        schema_version="2.1.0",
    )


@pytest.fixture
def chrome_context() -> ChromeContext:
    """Minimal ChromeContext for ASSESSMENT doc type."""
    return ChromeContext(
        doc_type=DocType.ASSESSMENT,
        practitioner_name="Test Practitioner",
        client_org="Test Corp",
        report_ref="ASMT-501-TEST",
        date="2026-05-07",
        title="EVF Assessment Report",
        subtitle="Board Summary",
        disclaimer_text="Confidential test document",
    )
