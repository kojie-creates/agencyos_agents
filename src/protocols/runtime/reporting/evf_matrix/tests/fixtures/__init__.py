"""
Sample EVFResult fixture for WQ-UNI-500 matrix renderer tests.
Synthetic data representing a 3-domain assessment result.
"""
from datetime import datetime, timezone

from src.protocols.runtime.evf.engine._result import (
    AISystem,
    ArchetypeHit,
    CompositeIndicators,
    DomainResult,
    EVFResult,
    RiskSignal,
)

_now = datetime.now(timezone.utc).isoformat()

_SAMPLE_EVF_RESULT = EVFResult(
    session_id="evf-test-500-001",
    generated_at=_now,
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
                "ebo_system_and_decision_type": "Internal loan approval system operated by credit committee",
                "ebo_governance_auditor_alignment": "Same entity operates and audits",
                "ebo_operator_controls_evidence": "Operator controls all evidence generation",
            },
            session_notes="Notable overlap between operator and auditor roles",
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
                "ia_noncompliance_benefit_scenario": "Faster approvals increase fee income",
            },
            session_notes="Direct financial incentive to bypass controls",
            derived_indicators={"incentive_inversion_present": True},
        ),
        DomainResult(
            domain_id=3,
            domain_key="adoption_pathway",
            domain_label="Adoption Pathway",
            risk_signal=RiskSignal.PASS,
            confidence="medium",
            question_answers={
                "ap_voluntary_or_mandated": "Voluntary with pending EU AI Act mandate",
                "ap_deadlines_passed": "No deadlines passed yet",
            },
            session_notes="Organisation preparing for mandate proactively",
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
        "Separate audit function from operations",
        "Implement incentive-neutral governance gates",
    ),
)
