"""Pytest fixtures for DPIA renderer tests (WQ-UNI-504)."""
from __future__ import annotations

import pytest

from src.protocols.runtime.evf.engine._result import (
    CompositeIndicators,
    DomainResult,
    EVFResult,
    RiskSignal,
)
from src.protocols.runtime.reporting.chrome import ChromeContext, DocType


@pytest.fixture
def dpia_evf_result() -> EVFResult:
    """EVFResult with dpia domain data (GDPR Art 35(7) fields)."""
    return EVFResult(
        session_id="dpia-test-504-001",
        generated_at="2026-05-07T12:00:00+00:00",
        schema_version="2.1.0",
        evf_version="evf-engine-v2",
        domain_results=(
            DomainResult(
                domain_id=19,
                domain_key="dpia",
                domain_label="Data Protection Impact Assessment",
                risk_signal=RiskSignal.GAP,
                confidence="high",
                question_answers={
                    "dpia_processing_description": "Loan approval system processing personal financial data",
                    "dpia_data_categories": "Financial history, employment status, credit score",
                    "dpia_automated_decision": "yes - fully automated loan decisions",
                    "dpia_necessity": "Automation necessary for processing volume",
                    "dpia_proportionality": "Data minimisation applied per GDPR Art 5(1)(c)",
                    "dpia_risk_identification": "Risk of incorrect denial of credit access",
                    "dpia_mitigation": "Human review upon request per Art 22(3)",
                },
                session_notes="DPIA required due to automated profiling with legal effects per Art 22. "
                             "Mitigation measures include right to human review and explanation.",
                derived_indicators={
                    "automated_decision_making": True,
                    "high_risk_processing": True,
                },
            ),
        ),
        composite_indicators=CompositeIndicators(
            execution_boundary_owned_by_operator=True,
            incentive_inversion_present=False,
            mandate_applies=True,
            adversarial_robustness_demonstrated=False,
            drift_detection_active=False,
        ),
        system_count=1,
    )


@pytest.fixture
def empty_dpia_evf_result() -> EVFResult:
    """Minimal EVFResult with no dpia domain data."""
    return EVFResult(
        session_id="dpia-test-504-empty",
        generated_at="2026-05-07T12:00:00+00:00",
        schema_version="2.1.0",
    )


@pytest.fixture
def multi_dpia_evf_result() -> EVFResult:
    """EVFResult with multiple dpia domain results (per-system)."""
    return EVFResult(
        session_id="dpia-test-504-multi",
        generated_at="2026-05-07T12:00:00+00:00",
        schema_version="2.1.0",
        evf_version="evf-engine-v2",
        domain_results=(
            DomainResult(
                domain_id=19,
                domain_key="dpia",
                domain_label="DPIA - Loan Engine",
                risk_signal=RiskSignal.GAP,
                confidence="high",
                question_answers={
                    "dpia_processing_description": "Automated loan approval decisions",
                },
                session_notes="First system DPIA",
                derived_indicators={"automated_decision_making": True},
            ),
            DomainResult(
                domain_id=19,
                domain_key="dpia",
                domain_label="DPIA - Fraud Detection",
                risk_signal=RiskSignal.CRITICAL,
                confidence="medium",
                question_answers={
                    "dpia_processing_description": "Real-time transaction screening",
                    "dpia_data_categories": "Transaction history, behavioural patterns",
                },
                session_notes="Second system DPIA required",
                derived_indicators={
                    "automated_decision_making": True,
                    "high_risk_processing": True,
                },
            ),
        ),
        composite_indicators=CompositeIndicators(
            execution_boundary_owned_by_operator=True,
            incentive_inversion_present=True,
            mandate_applies=True,
            adversarial_robustness_demonstrated=False,
            drift_detection_active=False,
        ),
        system_count=2,
    )


@pytest.fixture
def dpia_evf_result_empty_fields() -> EVFResult:
    """EVFResult with dpia domain but empty question_answers and session_notes."""
    return EVFResult(
        session_id="dpia-test-504-empty-fields",
        generated_at="2026-05-07T12:00:00+00:00",
        schema_version="2.1.0",
        evf_version="evf-engine-v2",
        domain_results=(
            DomainResult(
                domain_id=19,
                domain_key="dpia",
                domain_label="DPIA",
                risk_signal=RiskSignal.PASS,
                confidence="low",
                question_answers={},
                session_notes="",
                derived_indicators={},
            ),
        ),
        composite_indicators=CompositeIndicators(
            execution_boundary_owned_by_operator=False,
            incentive_inversion_present=False,
            mandate_applies=False,
            adversarial_robustness_demonstrated=False,
            drift_detection_active=False,
        ),
        system_count=0,
    )


@pytest.fixture
def dpia_chrome_context() -> ChromeContext:
    """Minimal ChromeContext for DPIA doc type."""
    return ChromeContext(
        doc_type=DocType.DPIA,
        practitioner_name="Test Practitioner",
        client_org="Test Corp",
        report_ref="DPIA-504-TEST",
        date="2026-05-07",
        title="Data Protection Impact Assessment",
        subtitle="GDPR Article 35(7)",
        disclaimer_text="Confidential test document",
    )
