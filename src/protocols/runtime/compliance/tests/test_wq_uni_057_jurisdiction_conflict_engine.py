"""
Tests for WQ-UNI-057 — Jurisdiction Conflict Engine.

Validates:
    - No conflict returned when all jurisdictions agree.
    - Conflict detected and resolved when jurisdictions diverge.
    - Most-restrictive-wins resolution is deterministic:
        NON_COMPLIANT > PARTIAL > FULL.
    - JurisdictionConflictError raised on empty input.
    - JurisdictionConflictError raised on mixed (framework_id, rule_id) pairs.
    - JurisdictionConflict.to_dict() is fully serialisable and auditable.
    - Deterministic replay: identical inputs produce structurally identical outputs
      (timestamps differ but all other fields match).
"""
from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.compliance_schema import ComplianceLevel
from src.protocols.runtime.compliance.jurisdiction_compliance import JurisdictionComplianceState
from src.protocols.runtime.compliance.jurisdiction_conflict_engine import (
    JurisdictionConflict,
    JurisdictionConflictEngine,
    JurisdictionConflictError,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

FRAMEWORK = "EU-AI-ACT"
RULE = "GOV-R001"


def make_state(jurisdiction: str, level: ComplianceLevel) -> JurisdictionComplianceState:
    return JurisdictionComplianceState(
        jurisdiction=jurisdiction,
        framework_id=FRAMEWORK,
        rule_id=RULE,
        compliance_level=level,
        effective_date="2026-04-14",
    )


@pytest.fixture
def engine() -> JurisdictionConflictEngine:
    return JurisdictionConflictEngine()


# ---------------------------------------------------------------------------
# No-conflict cases
# ---------------------------------------------------------------------------


def test_no_conflict_all_full(engine: JurisdictionConflictEngine) -> None:
    """All jurisdictions FULL — no conflict."""
    states = [
        make_state("EU", ComplianceLevel.FULL),
        make_state("US-CA", ComplianceLevel.FULL),
        make_state("SG", ComplianceLevel.FULL),
    ]
    result = engine.evaluate(states)
    assert result is None


def test_no_conflict_all_partial(engine: JurisdictionConflictEngine) -> None:
    """All jurisdictions PARTIAL — no conflict."""
    states = [
        make_state("EU", ComplianceLevel.PARTIAL),
        make_state("US-CA", ComplianceLevel.PARTIAL),
    ]
    result = engine.evaluate(states)
    assert result is None


def test_no_conflict_all_non_compliant(engine: JurisdictionConflictEngine) -> None:
    """All jurisdictions NON_COMPLIANT — no conflict."""
    states = [make_state("EU", ComplianceLevel.NON_COMPLIANT)]
    result = engine.evaluate(states)
    assert result is None


def test_no_conflict_single_jurisdiction(engine: JurisdictionConflictEngine) -> None:
    """Single jurisdiction can never conflict with itself."""
    state = make_state("US-FED", ComplianceLevel.PARTIAL)
    result = engine.evaluate([state])
    assert result is None


# ---------------------------------------------------------------------------
# Conflict detection and resolution
# ---------------------------------------------------------------------------


def test_conflict_full_vs_partial(engine: JurisdictionConflictEngine) -> None:
    """FULL vs PARTIAL — resolves to PARTIAL."""
    states = [
        make_state("EU", ComplianceLevel.FULL),
        make_state("US-CA", ComplianceLevel.PARTIAL),
    ]
    result = engine.evaluate(states)
    assert isinstance(result, JurisdictionConflict)
    assert result.resolved_level == ComplianceLevel.PARTIAL


def test_conflict_full_vs_non_compliant(engine: JurisdictionConflictEngine) -> None:
    """FULL vs NON_COMPLIANT — resolves to NON_COMPLIANT."""
    states = [
        make_state("EU", ComplianceLevel.FULL),
        make_state("US-FED", ComplianceLevel.NON_COMPLIANT),
    ]
    result = engine.evaluate(states)
    assert isinstance(result, JurisdictionConflict)
    assert result.resolved_level == ComplianceLevel.NON_COMPLIANT


def test_conflict_partial_vs_non_compliant(engine: JurisdictionConflictEngine) -> None:
    """PARTIAL vs NON_COMPLIANT — resolves to NON_COMPLIANT."""
    states = [
        make_state("SG", ComplianceLevel.PARTIAL),
        make_state("US-FED", ComplianceLevel.NON_COMPLIANT),
    ]
    result = engine.evaluate(states)
    assert isinstance(result, JurisdictionConflict)
    assert result.resolved_level == ComplianceLevel.NON_COMPLIANT


def test_conflict_three_way(engine: JurisdictionConflictEngine) -> None:
    """Three-way divergence: FULL, PARTIAL, NON_COMPLIANT — resolves to NON_COMPLIANT."""
    states = [
        make_state("EU", ComplianceLevel.FULL),
        make_state("US-CA", ComplianceLevel.PARTIAL),
        make_state("US-FED", ComplianceLevel.NON_COMPLIANT),
    ]
    result = engine.evaluate(states)
    assert isinstance(result, JurisdictionConflict)
    assert result.resolved_level == ComplianceLevel.NON_COMPLIANT


# ---------------------------------------------------------------------------
# Conflict record completeness
# ---------------------------------------------------------------------------


def test_conflict_record_fields(engine: JurisdictionConflictEngine) -> None:
    """JurisdictionConflict carries all required audit fields."""
    states = [
        make_state("EU", ComplianceLevel.FULL),
        make_state("US-CA", ComplianceLevel.PARTIAL),
    ]
    result = engine.evaluate(states)
    assert result is not None
    assert result.framework_id == FRAMEWORK
    assert result.rule_id == RULE
    assert "EU" in result.conflicting_jurisdictions
    assert "US-CA" in result.conflicting_jurisdictions
    assert result.detected_at  # non-empty timestamp
    assert result.resolution_rationale  # non-empty rationale


def test_conflict_to_dict_serialisable(engine: JurisdictionConflictEngine) -> None:
    """to_dict() returns a plain dict with no non-serialisable types."""
    states = [
        make_state("EU", ComplianceLevel.FULL),
        make_state("US-FED", ComplianceLevel.NON_COMPLIANT),
    ]
    result = engine.evaluate(states)
    assert result is not None
    d = result.to_dict()
    assert isinstance(d, dict)
    assert d["resolved_level"] == "non_compliant"
    assert isinstance(d["conflicting_jurisdictions"], list)
    assert isinstance(d["jurisdiction_levels"], dict)
    assert "EU" in d["jurisdiction_levels"]
    assert d["jurisdiction_levels"]["EU"] == "full"
    assert "US-FED" in d["jurisdiction_levels"]
    assert d["jurisdiction_levels"]["US-FED"] == "non_compliant"


# ---------------------------------------------------------------------------
# Deterministic replay
# ---------------------------------------------------------------------------


def test_deterministic_replay_produces_identical_structure(
    engine: JurisdictionConflictEngine,
) -> None:
    """Identical inputs produce identical output structure (timestamps may differ)."""
    states = [
        make_state("EU", ComplianceLevel.FULL),
        make_state("US-CA", ComplianceLevel.PARTIAL),
        make_state("US-FED", ComplianceLevel.NON_COMPLIANT),
    ]
    result_a = engine.evaluate(states)
    result_b = engine.evaluate(states)
    assert result_a is not None and result_b is not None
    assert result_a.framework_id == result_b.framework_id
    assert result_a.rule_id == result_b.rule_id
    assert result_a.resolved_level == result_b.resolved_level
    assert result_a.conflicting_jurisdictions == result_b.conflicting_jurisdictions
    assert result_a.jurisdiction_levels == result_b.jurisdiction_levels


# ---------------------------------------------------------------------------
# Error cases — missing/invalid inputs must raise, never silently pass
# ---------------------------------------------------------------------------


def test_error_on_empty_input(engine: JurisdictionConflictEngine) -> None:
    """Empty input raises JurisdictionConflictError."""
    with pytest.raises(JurisdictionConflictError, match="empty input"):
        engine.evaluate([])


def test_error_on_mixed_framework_pairs(engine: JurisdictionConflictEngine) -> None:
    """States spanning multiple (framework_id, rule_id) pairs raise JurisdictionConflictError."""
    states = [
        JurisdictionComplianceState(
            jurisdiction="EU",
            framework_id="EU-AI-ACT",
            rule_id="GOV-R001",
            compliance_level=ComplianceLevel.FULL,
            effective_date="2026-04-14",
        ),
        JurisdictionComplianceState(
            jurisdiction="US-CA",
            framework_id="NIST-AI-RMF",    # different framework
            rule_id="GOV-R001",
            compliance_level=ComplianceLevel.PARTIAL,
            effective_date="2026-04-14",
        ),
    ]
    with pytest.raises(JurisdictionConflictError, match="multiple"):
        engine.evaluate(states)


def test_error_on_mixed_rule_pairs(engine: JurisdictionConflictEngine) -> None:
    """States spanning multiple rule_ids raise JurisdictionConflictError."""
    states = [
        JurisdictionComplianceState(
            jurisdiction="EU",
            framework_id=FRAMEWORK,
            rule_id="GOV-R001",
            compliance_level=ComplianceLevel.FULL,
            effective_date="2026-04-14",
        ),
        JurisdictionComplianceState(
            jurisdiction="US-CA",
            framework_id=FRAMEWORK,
            rule_id="GOV-R002",            # different rule
            compliance_level=ComplianceLevel.PARTIAL,
            effective_date="2026-04-14",
        ),
    ]
    with pytest.raises(JurisdictionConflictError, match="multiple"):
        engine.evaluate(states)


# ---------------------------------------------------------------------------
# Observability — system behavior fully auditable
# ---------------------------------------------------------------------------


def test_rationale_contains_all_jurisdictions(engine: JurisdictionConflictEngine) -> None:
    """Resolution rationale names all conflicting jurisdictions."""
    states = [
        make_state("EU", ComplianceLevel.FULL),
        make_state("US-CA", ComplianceLevel.PARTIAL),
        make_state("SG", ComplianceLevel.NON_COMPLIANT),
    ]
    result = engine.evaluate(states)
    assert result is not None
    assert "EU" in result.resolution_rationale
    assert "US-CA" in result.resolution_rationale
    assert "SG" in result.resolution_rationale


def test_rationale_states_resolution_rule(engine: JurisdictionConflictEngine) -> None:
    """Rationale explicitly names the most-restrictive-wins rule."""
    states = [
        make_state("EU", ComplianceLevel.FULL),
        make_state("US-FED", ComplianceLevel.NON_COMPLIANT),
    ]
    result = engine.evaluate(states)
    assert result is not None
    assert "most-restrictive-wins" in result.resolution_rationale
