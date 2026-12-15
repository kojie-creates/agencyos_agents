"""
Tests for EVF Diagnostic Engine — WQ-UNI-254.

Covers:
  - EVFDiagnosticEngine.generate() happy path
  - EVFDiagnosticEngine.generate() with blockers
  - EVFDiagnosticSummary.as_dict() v1.0.0 JSON shape
  - DomainDiagnostic.as_dict()
  - EVFSubmissionStore save/load round-trip for EVFDiagnosticSummary
  - 100% coverage on diagnostic_report.py
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from src.protocols.runtime.evf.diagnostic_report import (
    AssessmentInput,
    DomainDiagnostic,
    EVFDiagnosticEngine,
    EVFDiagnosticSummary,
)
from src.protocols.runtime.evf.composite_indicators import DomainResponse
from src.protocols.runtime.evf.persistence import EVFSubmissionStore


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_domain_response(
    domain_key: str,
    risk_signal: str = "indicator_present",
    session_notes: str = "",
    question_answers: dict | None = None,
) -> DomainResponse:
    return DomainResponse(
        domain_key=domain_key,
        risk_signal=risk_signal,
        session_notes=session_notes,
        question_answers=question_answers or {},
    )


def _all_domains(
    risk_signal: str = "indicator_present",
    session_notes: str = "x" * 100,
) -> list[DomainResponse]:
    domain_keys = [
        "execution_boundary_ownership",
        "incentive_alignment",
        "adoption_pathway",
        "system_complexity",
        "evidence_quality",
        "adversarial_robustness",
        "drift_and_continuous_validity",
        "gate_integrity_under_pressure",
        "legal_and_liability_exposure",
        "navigation_architecture",
        # EU AI Act addendum domains 11-17
        "tdg",
        "tdo",
        "lca",
        "pdt",
        "trc",
        "ail",
        "fria",
    ]
    return [_make_domain_response(k, risk_signal, session_notes) for k in domain_keys]


# ---------------------------------------------------------------------------
# EVFDiagnosticEngine.generate() — happy path
# ---------------------------------------------------------------------------

def test_generate_happy_path() -> None:
    """generate() returns EVFDiagnosticSummary with all fields populated."""
    engine = EVFDiagnosticEngine()
    input_assessment = AssessmentInput(
        customer_id="cust-001",
        assessed_by="practitioner@example.com",
        assessment_type="initial",
        domain_responses=_all_domains(),
    )
    result = engine.generate(input_assessment)

    assert isinstance(result, EVFDiagnosticSummary)
    assert result.schema_version == "1.0.0"
    assert result.customer_id == "cust-001"
    assert result.assessed_by == "practitioner@example.com"
    assert result.assessment_type == "initial"
    assert result.schema_version == "1.0.0"

    # 22 domains (10 v2 + 7 EU AI Act + 5 FRIA/DPIA addendum groups)
    assert len(result.domains) == 22
    for d in result.domains:
        assert isinstance(d, DomainDiagnostic)
        assert d.domain_id in range(1, 23)
        assert d.risk_signal in ("indicator_present", "partial_unclear", "not_present")
        assert d.confidence in ("high", "medium", "low")

    # Composite indicators present
    ci = result.composite_indicators
    assert hasattr(ci, "execution_boundary_owned_by_operator")
    assert hasattr(ci, "incentive_inversion_present")
    assert hasattr(ci, "mandate_applies")
    assert hasattr(ci, "adversarial_robustness_demonstrated")
    assert hasattr(ci, "drift_detection_active")

    # Tier derived
    assert result.recommended_tier in ("practitioner", "tier_1", "tier_2", "tier_3")

    # Blockers empty when none provided
    assert result.blockers == ()

    # next_review_due set (90-day default)
    assert result.next_review_due is not None
    assert result.next_review_due != ""


def test_generate_assessed_at_provided() -> None:
    """assessed_at from input is preserved."""
    engine = EVFDiagnosticEngine()
    input_assessment = AssessmentInput(
        customer_id="cust-001",
        assessed_by="practitioner@example.com",
        assessment_type="initial",
        domain_responses=_all_domains(),
        assessed_at="2026-01-15T10:00:00+00:00",
    )
    result = engine.generate(input_assessment)
    assert result.assessed_at == "2026-01-15T10:00:00+00:00"


def test_generate_next_review_due_provided() -> None:
    """next_review_due from input is preserved."""
    engine = EVFDiagnosticEngine()
    input_assessment = AssessmentInput(
        customer_id="cust-001",
        assessed_by="practitioner@example.com",
        assessment_type="initial",
        domain_responses=_all_domains(),
        next_review_due="2027-01-01T00:00:00+00:00",
    )
    result = engine.generate(input_assessment)
    assert result.next_review_due == "2027-01-01T00:00:00+00:00"


# ---------------------------------------------------------------------------
# EVFDiagnosticEngine.generate() — blockers
# ---------------------------------------------------------------------------

def test_generate_with_blockers() -> None:
    """Blockers tuple is populated when blockers list is provided."""
    engine = EVFDiagnosticEngine()
    blockers = ["adversarial_robustness_not_demonstrated", "gate_integrity_compromised"]
    input_assessment = AssessmentInput(
        customer_id="cust-001",
        assessed_by="practitioner@example.com",
        assessment_type="initial",
        domain_responses=_all_domains(),
        blockers=blockers,
    )
    result = engine.generate(input_assessment)
    assert result.blockers == tuple(blockers)


def test_generate_with_empty_blockers() -> None:
    """Empty blockers list produces empty tuple."""
    engine = EVFDiagnosticEngine()
    input_assessment = AssessmentInput(
        customer_id="cust-001",
        assessed_by="practitioner@example.com",
        assessment_type="initial",
        domain_responses=_all_domains(),
        blockers=[],
    )
    result = engine.generate(input_assessment)
    assert result.blockers == ()


# ---------------------------------------------------------------------------
# EVFDiagnosticEngine.generate() — tier derivation
# ---------------------------------------------------------------------------

def test_generate_tier_tier1_initial_adversarial_robust_drift_active() -> None:
    """tier_1 derived when adversarial_robustness_demonstrated + drift_detection_active + initial."""
    # For tier_1: tier_3=False AND execution_boundary_owned_by_operator=True AND
    # mandate_applies=True AND adversarial_robustness_demonstrated=True AND drift_detection_active=True
    # mandate_applies needs adoption_pathway notes to contain enforcement keywords
    # ("passed"/"deadline passed"/"in breach"/"breach"/"enforcement deadline").
    # Set notes directly instead of using _make_domain_response to avoid the override loop issue.
    from src.protocols.runtime.evf.schema import EVFDomain

    engine = EVFDiagnosticEngine()
    responses = _all_domains("indicator_present", "x" * 200)
    for i, r in enumerate(responses):
        if r.domain_key == "adoption_pathway":
            responses[i] = _make_domain_response(
                "adoption_pathway",
                risk_signal="indicator_present",
                session_notes="passed enforcement deadline",  # triggers mandate_applies
            )
        if r.domain_key == "adversarial_robustness":
            responses[i] = _make_domain_response(
                "adversarial_robustness",
                risk_signal="indicator_present",
                session_notes="Conducted bypass test under adversarial conditions",
            )
        if r.domain_key == "drift_and_continuous_validity":
            responses[i] = _make_domain_response(
                "drift_and_continuous_validity",
                risk_signal="indicator_present",
                session_notes="Automated detection runs continuously in real time",
            )
    input_assessment = AssessmentInput(
        customer_id="cust-001",
        assessed_by="practitioner@example.com",
        assessment_type="initial",
        domain_responses=responses,
    )
    result = engine.generate(input_assessment)
    assert result.recommended_tier == "tier_1"


def test_generate_tier_tier2_structural_composite() -> None:
    """tier_2 when execution_boundary_owned_by_operator=False (structural composite)."""
    responses = _all_domains("not_present", "")
    engine = EVFDiagnosticEngine()
    input_assessment = AssessmentInput(
        customer_id="cust-001",
        assessed_by="practitioner@example.com",
        assessment_type="reassessment",
        domain_responses=responses,
    )
    result = engine.generate(input_assessment)
    assert result.recommended_tier == "tier_2"


def test_generate_tier_practitioner_reachable_path() -> None:
    """
    practitioner reachable when:
      - execution_boundary_owned_by_operator = True
      - mandate_applies = True
      - incentive_inversion_present = False
      - adversarial_robustness_demonstrated = False
      - drift_detection_active = False
      - assessment_type = 'reassessment'

    Drives to line 219 and confirms QA bounce finding.
    """
    responses = _all_domains("indicator_present", "x" * 50)

    def _update_responses(updates: list[tuple[str, str, str]]) -> None:
        for domain_key, risk_signal, notes in updates:
            for i, r in enumerate(responses):
                if r.domain_key == domain_key:
                    responses[i] = _make_domain_response(domain_key, risk_signal=risk_signal, session_notes=notes)
                    break

    _update_responses([
        ("execution_boundary_ownership", "indicator_present", "x" * 50),
    ])
    _update_responses([
        ("adoption_pathway", "indicator_present", "passed enforcement deadline"),
    ])
    _update_responses([
        ("adversarial_robustness", "indicator_present", "Review in progress — no adversarial testing completed yet"),
    ])
    _update_responses([
        ("drift_and_continuous_validity", "indicator_present", "Scheduled for quarterly review — no active monitoring"),
    ])

    engine = EVFDiagnosticEngine()
    input_assessment = AssessmentInput(
        customer_id="cust-001",
        assessed_by="practitioner@example.com",
        assessment_type="reassessment",
        domain_responses=responses,
    )
    result = engine.generate(input_assessment)
    assert result.recommended_tier == "practitioner"


def test_generate_tier_tier3_gate_integrity_compromised() -> None:
    """gate_integrity_compromised blocker → tier_3."""
    engine = EVFDiagnosticEngine()
    input_assessment = AssessmentInput(
        customer_id="cust-001",
        assessed_by="practitioner@example.com",
        assessment_type="initial",
        domain_responses=_all_domains(),
        blockers=["gate_integrity_compromised"],
    )
    result = engine.generate(input_assessment)
    assert result.recommended_tier == "tier_3"


def test_generate_tier_tier3_adversarial_not_demonstrated() -> None:
    """adversarial_robustness_not_demonstrated blocker → tier_3."""
    engine = EVFDiagnosticEngine()
    input_assessment = AssessmentInput(
        customer_id="cust-001",
        assessed_by="practitioner@example.com",
        assessment_type="initial",
        domain_responses=_all_domains(),
        blockers=["adversarial_robustness_not_demonstrated"],
    )
    result = engine.generate(input_assessment)
    assert result.recommended_tier == "tier_3"


def test_generate_tier_tier3_incentive_inversion() -> None:
    """incentive_inversion_present → tier_3."""
    # incentive_inversion_present is derived by CompositeIndicatorEngine
    # when incentive_alignment risk_signal='indicator_present' + notes contain benefit keywords
    responses = _all_domains()
    # Override incentive_alignment to trigger incentive_inversion_present
    for i, r in enumerate(responses):
        if r.domain_key == "incentive_alignment":
            responses[i] = _make_domain_response(
                "incentive_alignment",
                risk_signal="indicator_present",
                session_notes="There is a clear financial benefit to non-compliance",
            )
    engine = EVFDiagnosticEngine()
    input_assessment = AssessmentInput(
        customer_id="cust-001",
        assessed_by="practitioner@example.com",
        assessment_type="initial",
        domain_responses=responses,
    )
    result = engine.generate(input_assessment)
    assert result.recommended_tier == "tier_3"


# ---------------------------------------------------------------------------
# DomainDiagnostic.as_dict()
# ---------------------------------------------------------------------------

def test_domain_diagnostic_as_dict() -> None:
    """DomainDiagnostic.as_dict() returns correct shape."""
    dd = DomainDiagnostic(
        domain_id=1,
        domain_name="Execution Boundary Ownership",
        risk_signal="indicator_present",
        confidence="high",
        evidence_refs=["doc-1", "doc-2"],
        practitioner_notes="Some notes",
        priority_action="Review boundary controls",
    )
    result = dd.as_dict()
    assert result == {
        "domain_id": 1,
        "domain_name": "Execution Boundary Ownership",
        "risk_signal": "indicator_present",
        "confidence": "high",
        "evidence_refs": ["doc-1", "doc-2"],
        "practitioner_notes": "Some notes",
        "priority_action": "Review boundary controls",
    }


# ---------------------------------------------------------------------------
# EVFDiagnosticSummary.as_dict() — v1.0.0 JSON shape
# ---------------------------------------------------------------------------

def test_diagnostic_summary_as_dict_shape() -> None:
    """as_dict() output matches evf_diagnostic_summary v1.0.0 JSON shape."""
    engine = EVFDiagnosticEngine()
    input_assessment = AssessmentInput(
        customer_id="cust-002",
        assessed_by="practitioner@example.com",
        assessment_type="reassessment",
        domain_responses=_all_domains(),
        assessed_at="2026-03-01T09:00:00+00:00",
        next_review_due="2026-06-01T09:00:00+00:00",
        domain_priority_actions={
            "execution_boundary_ownership": "Review operator controls",
        },
        domain_evidence_refs={
            "execution_boundary_ownership": ["ref-1", "ref-2"],
        },
        blockers=["gate_integrity_compromised"],
    )
    result = engine.generate(input_assessment)
    d = result.as_dict()

    assert d["schema_version"] == "1.0.0"
    assert d["customer_id"] == "cust-002"
    assert "assessment_id" in d
    assert d["assessed_at"] == "2026-03-01T09:00:00+00:00"
    assert d["assessed_by"] == "practitioner@example.com"
    assert d["assessment_type"] == "reassessment"
    assert isinstance(d["domains"], list)
    assert len(d["domains"]) == 22

    domain = d["domains"][0]
    assert "domain_id" in domain
    assert "domain_name" in domain
    assert "risk_signal" in domain
    assert "confidence" in domain
    assert "evidence_refs" in domain
    assert "practitioner_notes" in domain
    assert "priority_action" in domain

    ci = d["composite_indicators"]
    assert isinstance(ci, dict)
    assert "execution_boundary_owned_by_operator" in ci
    assert "incentive_inversion_present" in ci
    assert "mandate_applies" in ci
    assert "adversarial_robustness_demonstrated" in ci
    assert "drift_detection_active" in ci

    assert d["recommended_tier"] in ("practitioner", "tier_1", "tier_2", "tier_3")
    assert d["blockers"] == ["gate_integrity_compromised"]
    assert d["next_review_due"] == "2026-06-01T09:00:00+00:00"


def test_diagnostic_summary_as_dict_json_serializable() -> None:
    """as_dict() output is JSON serializable (no dataclass remnants)."""
    engine = EVFDiagnosticEngine()
    input_assessment = AssessmentInput(
        customer_id="cust-003",
        assessed_by="practitioner@example.com",
        assessment_type="initial",
        domain_responses=_all_domains(),
    )
    result = engine.generate(input_assessment)
    d = result.as_dict()
    # Must not raise
    json_str = json.dumps(d)
    parsed = json.loads(json_str)
    assert parsed["schema_version"] == "1.0.0"
    assert len(parsed["domains"]) == 22


# ---------------------------------------------------------------------------
# EVFSubmissionStore save/load round-trip
# ---------------------------------------------------------------------------

def test_store_save_and_load_diagnostic_report_roundtrip() -> None:
    """save_diagnostic_report + load_diagnostic_report round-trips EVFDiagnosticSummary."""
    with tempfile.TemporaryDirectory() as tmpdir:
        store = EVFSubmissionStore(tmpdir)
        engine = EVFDiagnosticEngine()
        input_assessment = AssessmentInput(
            customer_id="cust-roundtrip",
            assessed_by="practitioner@example.com",
            assessment_type="drift_triggered",
            domain_responses=_all_domains("indicator_present", "x" * 200),
            blockers=["adversarial_robustness_not_demonstrated"],
        )
        original = engine.generate(input_assessment)

        path = store.save_diagnostic_report(original)
        assert path == Path(tmpdir) / "diagnostics" / f"{original.assessment_id}.json"

        loaded = store.load_diagnostic_report(original.assessment_id)
        assert isinstance(loaded, EVFDiagnosticSummary)
        assert loaded.schema_version == original.schema_version
        assert loaded.customer_id == original.customer_id
        assert loaded.assessment_id == original.assessment_id
        assert loaded.assessed_at == original.assessed_at
        assert loaded.assessed_by == original.assessed_by
        assert loaded.assessment_type == original.assessment_type
        assert loaded.recommended_tier == original.recommended_tier
        assert loaded.blockers == original.blockers
        assert loaded.next_review_due == original.next_review_due
        assert len(loaded.domains) == len(original.domains)

        # Verify composite indicators round-trip
        assert (
            loaded.composite_indicators.execution_boundary_owned_by_operator
            == original.composite_indicators.execution_boundary_owned_by_operator
        )
        assert (
            loaded.composite_indicators.incentive_inversion_present
            == original.composite_indicators.incentive_inversion_present
        )
        assert (
            loaded.composite_indicators.mandate_applies
            == original.composite_indicators.mandate_applies
        )
        assert (
            loaded.composite_indicators.adversarial_robustness_demonstrated
            == original.composite_indicators.adversarial_robustness_demonstrated
        )
        assert (
            loaded.composite_indicators.drift_detection_active
            == original.composite_indicators.drift_detection_active
        )

        # Verify domains round-trip
        for orig_domain, loaded_domain in zip(original.domains, loaded.domains):
            assert loaded_domain.domain_id == orig_domain.domain_id
            assert loaded_domain.domain_name == orig_domain.domain_name
            assert loaded_domain.risk_signal == orig_domain.risk_signal
            assert loaded_domain.confidence == orig_domain.confidence
            assert loaded_domain.evidence_refs == orig_domain.evidence_refs
            assert loaded_domain.practitioner_notes == orig_domain.practitioner_notes
            assert loaded_domain.priority_action == orig_domain.priority_action


def test_store_load_diagnostic_report_unknown_id_raises() -> None:
    """load_diagnostic_report raises KeyError for unknown assessment_id."""
    with tempfile.TemporaryDirectory() as tmpdir:
        store = EVFSubmissionStore(tmpdir)
        with pytest.raises(KeyError, match="Unknown assessment_id"):
            store.load_diagnostic_report("nonexistent-id")


def test_store_save_diagnostic_report_empty_id_raises() -> None:
    """save_diagnostic_report raises KeyError for empty assessment_id."""
    with tempfile.TemporaryDirectory() as tmpdir:
        store = EVFSubmissionStore(tmpdir)
        # Build summary using engine, then replace _assessment_id via __dict__ override
        engine = EVFDiagnosticEngine()
        input_assessment = AssessmentInput(
            customer_id="cust-001",
            assessed_by="practitioner@example.com",
            assessment_type="initial",
            domain_responses=_all_domains(),
        )
        summary = engine.generate(input_assessment)
        # Replace assessment_id — the object is runtime-generated so we patch the attribute
        object.__setattr__(summary, "assessment_id", "")  # bypass frozen
        with pytest.raises(KeyError, match="assessment_id must not be empty"):
            store.save_diagnostic_report(summary)
