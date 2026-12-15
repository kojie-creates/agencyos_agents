"""Pytest fixtures for UK Regulatory Pack renderer tests (WQ-UNI-507)."""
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
def uk_evf_result() -> EVFResult:
    """Canned EVFResult covering SMCR + UK GDPR clause families."""
    return EVFResult(
        session_id="uk-pack-test-507-001",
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
                domain_id=16,
                domain_key="ail",
                domain_label="Automated Individual Liability",
                risk_signal=RiskSignal.CRITICAL,
                confidence="medium",
                question_answers={
                    "ail_adm_decision_type": "Fully automated credit decision",
                },
                session_notes="",
                derived_indicators={},
            ),
        ),
        composite_indicators=CompositeIndicators(
            execution_boundary_owned_by_operator=True,
            incentive_inversion_present=False,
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
def empty_uk_evf_result() -> EVFResult:
    """Minimal EVFResult with no domain data."""
    return EVFResult(
        session_id="uk-pack-test-507-empty",
        generated_at="2026-05-08T12:00:00+00:00",
        schema_version="2.1.0",
    )


@pytest.fixture
def uk_chrome_context() -> ChromeContext:
    """Minimal ChromeContext for UK_REGULATORY_PACK doc type."""
    return ChromeContext(
        doc_type=DocType.UK_REGULATORY_PACK,
        practitioner_name="Test Practitioner",
        client_org="Test Corp",
        report_ref="UK-PACK-507-TEST",
        date="2026-05-08",
        title="UK Regulatory Pack",
        subtitle="SMCR / FCA / PRA / UK GDPR",
        disclaimer_text="Confidential test document",
    )
