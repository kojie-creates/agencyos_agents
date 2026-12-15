"""Pytest fixtures for Annex IV renderer tests (WQ-UNI-505)."""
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
def annex_iv_evf_result() -> EVFResult:
    """Canned EVFResult with 3 domains for Annex IV table."""
    return EVFResult(
        session_id="annex-iv-test-505-001",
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
def empty_annex_iv_evf_result() -> EVFResult:
    """Minimal EVFResult with no domain data."""
    return EVFResult(
        session_id="annex-iv-test-505-empty",
        generated_at="2026-05-07T12:00:00+00:00",
        schema_version="2.1.0",
    )


@pytest.fixture
def annex_iv_chrome_context() -> ChromeContext:
    """Minimal ChromeContext for ANNEX_IV doc type."""
    return ChromeContext(
        doc_type=DocType.ANNEX_IV,
        practitioner_name="Test Practitioner",
        client_org="Test Corp",
        report_ref="ANNEX-IV-505-TEST",
        date="2026-05-07",
        title="EU AI Act Technical Documentation",
        subtitle="Annex IV — Deployer Summary",
        disclaimer_text="Confidential test document",
    )
