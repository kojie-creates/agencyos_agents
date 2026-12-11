"""
WQ-UNI-085 — Regulatory Conflict & Precedence Resolution Engine.

Tests for runtime/compliance/jurisdiction_conflict_engine.py scoped to the
WQ-UNI-085 acceptance criteria:

  - All regulatory conflicts explicitly identified.
  - Precedence rules enforced deterministically.
  - No ambiguous compliance states remain.
  - Unresolved or ambiguous inputs produce failure state (JurisdictionConflictError).
  - All outputs strictly derived from validated inputs; no implicit assumptions.

Coverage areas (per ticket):
  1. Conflict detection — divergent jurisdiction states produce a JurisdictionConflict.
  2. Precedence resolution — most-restrictive-wins ordering is deterministic:
       NON_COMPLIANT > PARTIAL > FULL.
  3. Regulatory scenario coverage — GDPR vs local law, EU vs UK divergence.
  4. Error/failure cases — empty input, mixed pairs, unresolvable state.
  5. Admissibility — no ambiguous states remain after resolution; full auditability.
"""
# WQ-UNI-085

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
# Helpers
# ---------------------------------------------------------------------------

GDPR_FRAMEWORK = "GDPR"
EU_AI_FRAMEWORK = "EU-AI-ACT"
UK_AI_FRAMEWORK = "UK-AI-ACT"
RULE_DATA_RETENTION = "DATA-RETENTION-001"
RULE_CONSENT = "CONSENT-002"


def make_state(
    jurisdiction: str,
    framework_id: str,
    rule_id: str,
    level: ComplianceLevel,
    effective_date: str = "2026-04-14",
    notes: str | None = None,
) -> JurisdictionComplianceState:
    return JurisdictionComplianceState(
        jurisdiction=jurisdiction,
        framework_id=framework_id,
        rule_id=rule_id,
        compliance_level=level,
        effective_date=effective_date,
        notes=notes,
    )


@pytest.fixture
def engine() -> JurisdictionConflictEngine:
    return JurisdictionConflictEngine()


# ---------------------------------------------------------------------------
# 1. Conflict detection — divergent states are detected
# ---------------------------------------------------------------------------


class TestConflictDetection:
    """Regulatory conflicts between jurisdictions must be explicitly identified."""

    def test_gdpr_vs_local_law_conflict_detected(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """GDPR-compliant EU vs non-compliant local-law jurisdiction detected."""
        states = [
            make_state("EU", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.FULL),
            make_state(
                "US-STATE-X",
                GDPR_FRAMEWORK,
                RULE_DATA_RETENTION,
                ComplianceLevel.NON_COMPLIANT,
                notes="Local law permits longer retention; conflicts with GDPR Art.5(1)(e)",
            ),
        ]
        result = engine.evaluate(states)
        assert isinstance(result, JurisdictionConflict), (
            "GDPR vs local-law divergence must produce a JurisdictionConflict"
        )

    def test_eu_vs_uk_divergence_detected(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """EU-AI-ACT full compliance vs UK post-Brexit partial compliance detected."""
        states = [
            make_state("EU", EU_AI_FRAMEWORK, RULE_CONSENT, ComplianceLevel.FULL),
            make_state(
                "UK",
                EU_AI_FRAMEWORK,
                RULE_CONSENT,
                ComplianceLevel.PARTIAL,
                notes="UK post-Brexit divergence: DPDIB equivalent only partially aligned",
            ),
        ]
        result = engine.evaluate(states)
        assert isinstance(result, JurisdictionConflict), (
            "EU vs UK AI framework divergence must produce a JurisdictionConflict"
        )

    def test_three_jurisdiction_conflict_detected(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """Three-way conflict (EU FULL, UK PARTIAL, US NON_COMPLIANT) detected."""
        states = [
            make_state("EU", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.FULL),
            make_state("UK", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.PARTIAL),
            make_state(
                "US-FED", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.NON_COMPLIANT
            ),
        ]
        result = engine.evaluate(states)
        assert isinstance(result, JurisdictionConflict)
        assert len(result.conflicting_jurisdictions) == 3

    def test_no_conflict_when_all_agree_full(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """No conflict returned when all jurisdictions agree at FULL."""
        states = [
            make_state("EU", GDPR_FRAMEWORK, RULE_CONSENT, ComplianceLevel.FULL),
            make_state("UK", GDPR_FRAMEWORK, RULE_CONSENT, ComplianceLevel.FULL),
            make_state("SG", GDPR_FRAMEWORK, RULE_CONSENT, ComplianceLevel.FULL),
        ]
        result = engine.evaluate(states)
        assert result is None, "All-FULL agreement must not produce a conflict"

    def test_no_conflict_when_all_agree_non_compliant(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """No conflict returned when all jurisdictions agree at NON_COMPLIANT."""
        states = [
            make_state(
                "EU", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.NON_COMPLIANT
            ),
            make_state(
                "UK", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.NON_COMPLIANT
            ),
        ]
        result = engine.evaluate(states)
        assert result is None, "Uniform NON_COMPLIANT is not a conflict — all jurisdictions agree"

    def test_conflict_records_all_involved_jurisdictions(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """Conflict record must name every jurisdiction involved, not just the extremes."""
        states = [
            make_state("EU", EU_AI_FRAMEWORK, RULE_CONSENT, ComplianceLevel.FULL),
            make_state("UK", EU_AI_FRAMEWORK, RULE_CONSENT, ComplianceLevel.PARTIAL),
            make_state("US-CA", EU_AI_FRAMEWORK, RULE_CONSENT, ComplianceLevel.NON_COMPLIANT),
        ]
        result = engine.evaluate(states)
        assert result is not None
        assert "EU" in result.conflicting_jurisdictions
        assert "UK" in result.conflicting_jurisdictions
        assert "US-CA" in result.conflicting_jurisdictions


# ---------------------------------------------------------------------------
# 2. Precedence resolution — deterministic most-restrictive-wins
# ---------------------------------------------------------------------------


class TestPrecedenceResolution:
    """Precedence rules must be enforced deterministically: NON_COMPLIANT > PARTIAL > FULL."""

    def test_non_compliant_beats_full(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """NON_COMPLIANT wins over FULL."""
        states = [
            make_state("EU", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.FULL),
            make_state(
                "US-FED", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.NON_COMPLIANT
            ),
        ]
        result = engine.evaluate(states)
        assert result is not None
        assert result.resolved_level == ComplianceLevel.NON_COMPLIANT

    def test_non_compliant_beats_partial(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """NON_COMPLIANT wins over PARTIAL."""
        states = [
            make_state("UK", GDPR_FRAMEWORK, RULE_CONSENT, ComplianceLevel.PARTIAL),
            make_state(
                "US-FED", GDPR_FRAMEWORK, RULE_CONSENT, ComplianceLevel.NON_COMPLIANT
            ),
        ]
        result = engine.evaluate(states)
        assert result is not None
        assert result.resolved_level == ComplianceLevel.NON_COMPLIANT

    def test_partial_beats_full(self, engine: JurisdictionConflictEngine) -> None:
        """PARTIAL wins over FULL."""
        states = [
            make_state("EU", EU_AI_FRAMEWORK, RULE_CONSENT, ComplianceLevel.FULL),
            make_state("UK", EU_AI_FRAMEWORK, RULE_CONSENT, ComplianceLevel.PARTIAL),
        ]
        result = engine.evaluate(states)
        assert result is not None
        assert result.resolved_level == ComplianceLevel.PARTIAL

    def test_three_way_non_compliant_dominates(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """In FULL/PARTIAL/NON_COMPLIANT conflict, NON_COMPLIANT always dominates."""
        states = [
            make_state("EU", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.FULL),
            make_state("UK", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.PARTIAL),
            make_state(
                "US-STATE-X",
                GDPR_FRAMEWORK,
                RULE_DATA_RETENTION,
                ComplianceLevel.NON_COMPLIANT,
            ),
        ]
        result = engine.evaluate(states)
        assert result is not None
        assert result.resolved_level == ComplianceLevel.NON_COMPLIANT

    def test_resolution_is_deterministic_on_identical_input(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """Identical inputs always produce the same resolved_level (deterministic)."""
        states = [
            make_state("EU", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.FULL),
            make_state("UK", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.PARTIAL),
        ]
        results = [engine.evaluate(states) for _ in range(5)]
        assert all(r is not None for r in results)
        assert all(r.resolved_level == ComplianceLevel.PARTIAL for r in results), (  # type: ignore[union-attr]
            "Precedence resolution must be deterministic across multiple calls"
        )

    def test_resolution_same_structure_on_replay(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """Replay produces identical structural output; only timestamp may differ."""
        states = [
            make_state("EU", EU_AI_FRAMEWORK, RULE_CONSENT, ComplianceLevel.FULL),
            make_state("UK", EU_AI_FRAMEWORK, RULE_CONSENT, ComplianceLevel.NON_COMPLIANT),
        ]
        r1 = engine.evaluate(states)
        r2 = engine.evaluate(states)
        assert r1 is not None and r2 is not None
        assert r1.framework_id == r2.framework_id
        assert r1.rule_id == r2.rule_id
        assert r1.resolved_level == r2.resolved_level
        assert r1.conflicting_jurisdictions == r2.conflicting_jurisdictions
        assert r1.jurisdiction_levels == r2.jurisdiction_levels

    def test_no_ambiguous_state_after_resolution(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """After resolution, resolved_level is a definite ComplianceLevel — never ambiguous."""
        states = [
            make_state("EU", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.FULL),
            make_state(
                "US-FED", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.NON_COMPLIANT
            ),
        ]
        result = engine.evaluate(states)
        assert result is not None
        assert result.resolved_level in set(ComplianceLevel), (
            "Resolved level must be a valid, unambiguous ComplianceLevel"
        )


# ---------------------------------------------------------------------------
# 3. Regulatory scenario coverage — GDPR, EU vs UK, cross-framework
# ---------------------------------------------------------------------------


class TestRegulatoryScenarios:
    """Real-world regulatory conflict scenarios from ticket failure_modes."""

    def test_gdpr_art5_data_retention_conflict(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """
        GDPR Art.5(1)(e) storage limitation vs US state law:
        EU=FULL, US-STATE=NON_COMPLIANT → NON_COMPLIANT wins.
        """
        states = [
            make_state(
                "EU",
                GDPR_FRAMEWORK,
                RULE_DATA_RETENTION,
                ComplianceLevel.FULL,
                notes="Compliant with GDPR Art.5(1)(e) storage limitation",
            ),
            make_state(
                "US-STATE-X",
                GDPR_FRAMEWORK,
                RULE_DATA_RETENTION,
                ComplianceLevel.NON_COMPLIANT,
                notes="State law permits indefinite retention for law enforcement",
            ),
        ]
        result = engine.evaluate(states)
        assert result is not None
        assert result.resolved_level == ComplianceLevel.NON_COMPLIANT
        assert result.framework_id == GDPR_FRAMEWORK
        assert result.rule_id == RULE_DATA_RETENTION

    def test_eu_uk_post_brexit_divergence(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """
        EU-AI-ACT full compliance vs UK post-Brexit partial alignment.
        Resolved to PARTIAL as UK has partial but not full equivalence.
        """
        states = [
            make_state(
                "EU",
                EU_AI_FRAMEWORK,
                RULE_CONSENT,
                ComplianceLevel.FULL,
                notes="Full EU-AI-ACT conformity post-2026 deadline",
            ),
            make_state(
                "UK",
                EU_AI_FRAMEWORK,
                RULE_CONSENT,
                ComplianceLevel.PARTIAL,
                notes="UK DPDIB not fully equivalent; post-Brexit divergence",
            ),
        ]
        result = engine.evaluate(states)
        assert result is not None
        assert result.resolved_level == ComplianceLevel.PARTIAL
        assert "EU" in result.conflicting_jurisdictions
        assert "UK" in result.conflicting_jurisdictions

    def test_conflict_record_carries_framework_and_rule(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """Conflict record must carry framework_id and rule_id for cross-system traceability."""
        states = [
            make_state("EU", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.FULL),
            make_state(
                "SG", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.PARTIAL
            ),
        ]
        result = engine.evaluate(states)
        assert result is not None
        assert result.framework_id == GDPR_FRAMEWORK
        assert result.rule_id == RULE_DATA_RETENTION

    def test_conflict_to_dict_fully_serialisable(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """to_dict() output is fully serialisable with no complex types."""
        states = [
            make_state("EU", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.FULL),
            make_state(
                "US-FED", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.NON_COMPLIANT
            ),
        ]
        result = engine.evaluate(states)
        assert result is not None
        d = result.to_dict()
        assert isinstance(d, dict)
        assert d["framework_id"] == GDPR_FRAMEWORK
        assert d["rule_id"] == RULE_DATA_RETENTION
        assert d["resolved_level"] == "non_compliant"
        assert isinstance(d["conflicting_jurisdictions"], list)
        assert isinstance(d["jurisdiction_levels"], dict)
        assert d["jurisdiction_levels"]["EU"] == "full"
        assert d["jurisdiction_levels"]["US-FED"] == "non_compliant"
        assert d["detected_at"]  # non-empty timestamp
        assert d["resolution_rationale"]  # non-empty rationale

    def test_conflict_rationale_names_resolution_rule(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """Rationale explicitly states most-restrictive-wins for auditability."""
        states = [
            make_state("EU", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.FULL),
            make_state(
                "US-FED", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.NON_COMPLIANT
            ),
        ]
        result = engine.evaluate(states)
        assert result is not None
        assert "most-restrictive-wins" in result.resolution_rationale

    def test_duplicate_jurisdiction_last_writer_wins(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """
        Duplicate jurisdiction entries: last occurrence takes precedence.
        EU appears twice — second entry (PARTIAL) overrides first (FULL).
        EU=PARTIAL, UK=NON_COMPLIANT → NON_COMPLIANT.
        """
        states = [
            make_state("EU", GDPR_FRAMEWORK, RULE_CONSENT, ComplianceLevel.FULL),
            make_state("EU", GDPR_FRAMEWORK, RULE_CONSENT, ComplianceLevel.PARTIAL),  # overrides
            make_state(
                "UK", GDPR_FRAMEWORK, RULE_CONSENT, ComplianceLevel.NON_COMPLIANT
            ),
        ]
        result = engine.evaluate(states)
        assert result is not None
        assert result.resolved_level == ComplianceLevel.NON_COMPLIANT


# ---------------------------------------------------------------------------
# 4. Error / failure cases — failure state on invalid inputs
# ---------------------------------------------------------------------------


class TestErrorCases:
    """Invalid or ambiguous inputs must produce JurisdictionConflictError — never silently pass."""

    def test_empty_input_raises(self, engine: JurisdictionConflictEngine) -> None:
        """Empty input is not a valid evaluation — must raise JurisdictionConflictError."""
        with pytest.raises(JurisdictionConflictError, match="empty input"):
            engine.evaluate([])

    def test_mixed_framework_id_raises(self, engine: JurisdictionConflictEngine) -> None:
        """States spanning multiple framework_ids raise JurisdictionConflictError."""
        states = [
            make_state("EU", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.FULL),
            make_state(
                "UK", EU_AI_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.PARTIAL
            ),
        ]
        with pytest.raises(JurisdictionConflictError, match="multiple"):
            engine.evaluate(states)

    def test_mixed_rule_id_raises(self, engine: JurisdictionConflictEngine) -> None:
        """States spanning multiple rule_ids raise JurisdictionConflictError."""
        states = [
            make_state("EU", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.FULL),
            make_state("UK", GDPR_FRAMEWORK, RULE_CONSENT, ComplianceLevel.NON_COMPLIANT),
        ]
        with pytest.raises(JurisdictionConflictError, match="multiple"):
            engine.evaluate(states)

    def test_mixed_framework_and_rule_raises(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """States spanning different framework_id AND rule_id raise JurisdictionConflictError."""
        states = [
            make_state("EU", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.FULL),
            make_state("UK", EU_AI_FRAMEWORK, RULE_CONSENT, ComplianceLevel.NON_COMPLIANT),
        ]
        with pytest.raises(JurisdictionConflictError, match="multiple"):
            engine.evaluate(states)

    def test_error_message_identifies_mixed_pairs(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """Error message must identify the conflicting pairs for audit traceability."""
        states = [
            make_state("EU", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.FULL),
            make_state("UK", EU_AI_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.PARTIAL),
        ]
        with pytest.raises(JurisdictionConflictError) as exc_info:
            engine.evaluate(states)
        assert "multiple" in str(exc_info.value).lower()


# ---------------------------------------------------------------------------
# 5. Admissibility — outputs auditable, all required fields present
# ---------------------------------------------------------------------------


class TestAdmissibility:
    """All outputs must be fully auditable; no implicit precedence assumptions."""

    def test_conflict_has_detected_at_timestamp(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """JurisdictionConflict must carry a detected_at ISO8601 timestamp."""
        states = [
            make_state("EU", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.FULL),
            make_state(
                "US-FED", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.NON_COMPLIANT
            ),
        ]
        result = engine.evaluate(states)
        assert result is not None
        assert result.detected_at, "detected_at must be non-empty"
        assert "T" in result.detected_at, "detected_at must be ISO8601 format"

    def test_conflict_has_non_empty_rationale(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """Resolution rationale must be non-empty for audit traceability."""
        states = [
            make_state("EU", GDPR_FRAMEWORK, RULE_CONSENT, ComplianceLevel.FULL),
            make_state("UK", GDPR_FRAMEWORK, RULE_CONSENT, ComplianceLevel.PARTIAL),
        ]
        result = engine.evaluate(states)
        assert result is not None
        assert result.resolution_rationale.strip(), "Resolution rationale must not be empty"

    def test_jurisdiction_levels_map_carries_all_jurisdictions(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """jurisdiction_levels must map every input jurisdiction — full auditability."""
        states = [
            make_state("EU", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.FULL),
            make_state("UK", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.PARTIAL),
            make_state(
                "US-FED", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.NON_COMPLIANT
            ),
        ]
        result = engine.evaluate(states)
        assert result is not None
        d = result.to_dict()
        levels = d["jurisdiction_levels"]
        assert levels["EU"] == "full"
        assert levels["UK"] == "partial"
        assert levels["US-FED"] == "non_compliant"

    def test_single_jurisdiction_returns_no_conflict(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """Single jurisdiction cannot conflict with itself — None returned."""
        state = make_state(
            "EU", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.NON_COMPLIANT
        )
        result = engine.evaluate([state])
        assert result is None

    def test_conflict_frozen_immutable(
        self, engine: JurisdictionConflictEngine
    ) -> None:
        """JurisdictionConflict is frozen — mutation must raise AttributeError."""
        states = [
            make_state("EU", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.FULL),
            make_state(
                "US-FED", GDPR_FRAMEWORK, RULE_DATA_RETENTION, ComplianceLevel.NON_COMPLIANT
            ),
        ]
        result = engine.evaluate(states)
        assert result is not None
        with pytest.raises((AttributeError, TypeError)):
            result.resolved_level = ComplianceLevel.FULL  # type: ignore[misc]
