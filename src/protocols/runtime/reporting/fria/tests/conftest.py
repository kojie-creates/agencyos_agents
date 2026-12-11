"""Pytest fixtures for FRIA renderer tests (WQ-UNI-503)."""
from __future__ import annotations

import pytest

from src.protocols.runtime.evf.engine._result import (
    CompositeIndicators,
    DomainResult,
    EVFResult,
    RiskSignal,
)
from src.protocols.runtime.reporting.chrome import ChromeContext, DocType


def _dpia_domain() -> DomainResult:
    """Populated DPIA DomainResult for use inside FRIA fixtures."""
    return DomainResult(
        domain_id=19,
        domain_key="dpia",
        domain_label="Data Protection Impact Assessment",
        risk_signal=RiskSignal.GAP,
        confidence="high",
        question_answers={
            "dpia_processing_description": "Loan approval system processing personal financial data",
            "dpia_data_categories": "Financial history, employment status",
            "dpia_risk_identification": "Risk of incorrect denial",
            "dpia_mitigation": "Human review on request per Art 22(3)",
        },
        session_notes="DPIA required for automated profiling.",
        derived_indicators={
            "automated_decision_making": True,
            "high_risk_processing": True,
        },
    )


def _fria_domain_full() -> DomainResult:
    """Fully populated FRIA DomainResult covering all 9 schema v2.1 fields."""
    return DomainResult(
        domain_id=17,
        domain_key="fria",
        domain_label="Fundamental Rights Impact Assessment",
        risk_signal=RiskSignal.HARD_BLOCK,
        confidence="high",
        question_answers={
            "fria_applicability_confirmed": "yes",
            "fria_assessment_status": "in_progress",
            "fria_decision_role": "Chief Risk Officer",
            "fria_assessment_conducted": "Loan-decisioning system, daily batch use across EU branches",
            "fria_affected_parties_informed": "Loan applicants notified per Art 26(11)",
            "fria_concern_escalation_path": "Escalate via DPO to FRA national contact point",
            "fria_residual_risk_accepted": "accepted",
            "fria_session_notes": "FRIA covers Art 27(1)(a-f); residual risk reviewed quarterly.",
            "fria_risk_signal": "HARD-BLOCK",
        },
        session_notes="FRIA covers Art 27(1)(a-f); residual risk reviewed quarterly.",
        derived_indicators={
            "art27_applicability_confirmed": True,
            "human_oversight_designated": True,
        },
    )


@pytest.fixture
def fria_evf_result() -> EVFResult:
    """EVFResult with fully populated FRIA + DPIA domains."""
    return EVFResult(
        session_id="fria-test-503-001",
        generated_at="2026-05-08T12:00:00+00:00",
        schema_version="2.1.0",
        evf_version="evf-engine-v2",
        domain_results=(_fria_domain_full(), _dpia_domain()),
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
def empty_fria_evf_result() -> EVFResult:
    """EVFResult with neither fria nor dpia domain rows."""
    return EVFResult(
        session_id="fria-test-503-empty",
        generated_at="2026-05-08T12:00:00+00:00",
        schema_version="2.1.0",
    )


@pytest.fixture
def fria_evf_result_with_dpia_only() -> EVFResult:
    """EVFResult with no fria but populated dpia (verifies embed isolation)."""
    return EVFResult(
        session_id="fria-test-503-dpia-only",
        generated_at="2026-05-08T12:00:00+00:00",
        schema_version="2.1.0",
        evf_version="evf-engine-v2",
        domain_results=(_dpia_domain(),),
    )


@pytest.fixture
def fria_evf_result_empty_fields() -> EVFResult:
    """EVFResult with fria domain row present but empty fields."""
    return EVFResult(
        session_id="fria-test-503-empty-fields",
        generated_at="2026-05-08T12:00:00+00:00",
        schema_version="2.1.0",
        evf_version="evf-engine-v2",
        domain_results=(
            DomainResult(
                domain_id=17,
                domain_key="fria",
                domain_label="FRIA",
                risk_signal=RiskSignal.PASS,
                confidence="low",
                question_answers={},
                session_notes="",
                derived_indicators={},
            ),
        ),
    )


@pytest.fixture
def fria_chrome_context() -> ChromeContext:
    """Minimal ChromeContext for FRIA doc type."""
    return ChromeContext(
        doc_type=DocType.FRIA,
        practitioner_name="Test Practitioner",
        client_org="Test Corp",
        report_ref="FRIA-503-TEST",
        date="2026-05-08",
        title="Fundamental Rights Impact Assessment",
        subtitle="EU AI Act Article 27",
        disclaimer_text="Confidential test document",
    )
