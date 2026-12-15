"""Pytest fixtures for ACR renderer tests (WQ-UNI-509)."""
from __future__ import annotations

import pytest

from src.protocols.runtime.evf.engine._result import (
    AISystem,
    CompositeIndicators,
    DomainResult,
    EVFResult,
    RiskSignal,
)
from src.protocols.runtime.reporting.chrome import ChromeContext, DocType


@pytest.fixture
def acr_evf_result() -> EVFResult:
    """EVFResult with multiple domains whose keys hit _DOMAIN_ARTICLE_MAP."""
    return EVFResult(
        session_id="acr-test-509-001",
        generated_at="2026-05-08T12:00:00+00:00",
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
                },
                session_notes="",
                derived_indicators={"execution_boundary_owned_by_operator": True},
            ),
            DomainResult(
                domain_id=2,
                domain_key="incentive_alignment",
                domain_label="Incentive Alignment",
                risk_signal=RiskSignal.CRITICAL,
                confidence="medium",
                question_answers={
                    "ia_operator_benefit_mechanism": "Revenue linked to approval speed",
                },
                session_notes="",
                derived_indicators={"incentive_inversion_present": True},
            ),
            DomainResult(
                domain_id=3,
                domain_key="adoption_pathway",
                domain_label="Adoption Pathway",
                risk_signal=RiskSignal.PASS,
                confidence="high",
                question_answers={
                    "ap_q1": "Pilot rollout to two branches",
                },
                session_notes="",
                derived_indicators={},
            ),
        ),
        composite_indicators=CompositeIndicators(
            execution_boundary_owned_by_operator=True,
            incentive_inversion_present=True,
            mandate_applies=False,
            adversarial_robustness_demonstrated=False,
            drift_detection_active=False,
        ),
        system_count=1,
        systems=(
            AISystem(
                system_index=1,
                name="Loan Engine",
                vendor="Internal",
                high_risk_classified=True,
                intended_purpose="Automated loan approval",
            ),
        ),
    )


@pytest.fixture
def acr_evf_result_unknown_domain() -> EVFResult:
    """EVFResult whose lone domain has a key not in _DOMAIN_ARTICLE_MAP."""
    return EVFResult(
        session_id="acr-test-509-unknown",
        generated_at="2026-05-08T12:00:00+00:00",
        schema_version="2.1.0",
        domain_results=(
            DomainResult(
                domain_id=99,
                domain_key="not_in_map",
                domain_label="Unknown Domain",
                risk_signal=RiskSignal.PASS,
                confidence="low",
                question_answers={"unk_q1": "answer"},
                session_notes="",
                derived_indicators={},
            ),
        ),
    )


@pytest.fixture
def empty_acr_evf_result() -> EVFResult:
    """Minimal EVFResult with no domain data."""
    return EVFResult(
        session_id="acr-test-509-empty",
        generated_at="2026-05-08T12:00:00+00:00",
        schema_version="2.1.0",
    )


@pytest.fixture
def acr_evf_result_empty_answer() -> EVFResult:
    """EVFResult with one question whose answer is empty string."""
    return EVFResult(
        session_id="acr-test-509-empty-answer",
        generated_at="2026-05-08T12:00:00+00:00",
        schema_version="2.1.0",
        domain_results=(
            DomainResult(
                domain_id=1,
                domain_key="execution_boundary_ownership",
                domain_label="Execution Boundary Ownership",
                risk_signal=RiskSignal.PASS,
                confidence="high",
                question_answers={"ebo_q_blank": ""},
                session_notes="",
                derived_indicators={},
            ),
        ),
    )


@pytest.fixture
def acr_chrome_context() -> ChromeContext:
    """Minimal ChromeContext for ACR doc type."""
    return ChromeContext(
        doc_type=DocType.ACR,
        practitioner_name="Test Practitioner",
        client_org="Test Corp",
        report_ref="ACR-509-TEST",
        date="2026-05-08",
        title="Algorithmic Compliance Report",
        subtitle="ACR — Regulatory Filing",
        disclaimer_text="Confidential test document",
    )
