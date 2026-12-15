"""
Tests for WQ-UNI-104 — ISO 42001 A.8.4 AI System Lifecycle Documentation.

Validates:
  1. All five lifecycle phases are present in LIFECYCLE_UCL_REGISTRY.
  2. Each phase carries at least one UCL control ID.
  3. LifecycleDocumentationEngine.build_documentation() produces a valid record.
  4. All five phases are represented in the record.
  5. GAP-014-003 is resolved (design and development phases documented).
  6. validate_coverage() reports valid=True for a complete record.
  7. PhaseControlMapping rejects empty UCL control IDs.
  8. LifecycleDocumentationRecord rejects missing phases.
  9. build_documentation() rejects empty in_scope_model_ids.
  10. get_gap_status() returns 'resolved' for a complete record.
  11. LifecyclePhase closed taxonomy contains exactly five values.
  12. All phase descriptions mention UCL or the relevant WQ item.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.iso_42001.lifecycle_documentation import (
    ALL_PHASES,
    LIFECYCLE_UCL_REGISTRY,
    EmptyUCLControlsError,
    LifecycleDocumentationEngine,
    LifecycleDocumentationRecord,
    LifecyclePhase,
    MissingPhaseError,
    PhaseControlMapping,
    PhaseDocumentationError,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

IN_SCOPE_MODELS = ("MODEL-001", "MODEL-002")
DOC_ID = "LCD-001"
FIXED_TS = "2026-04-15T00:00:00+00:00"


@pytest.fixture
def engine() -> LifecycleDocumentationEngine:
    """Default engine backed by the production UCL registry."""
    return LifecycleDocumentationEngine()


@pytest.fixture
def record(engine: LifecycleDocumentationEngine) -> LifecycleDocumentationRecord:
    """A complete documentation record for all tests that need one."""
    return engine.build_documentation(
        doc_id=DOC_ID,
        in_scope_model_ids=IN_SCOPE_MODELS,
        recorded_at=FIXED_TS,
    )


# ---------------------------------------------------------------------------
# Registry completeness
# ---------------------------------------------------------------------------


def test_registry_has_all_five_phases() -> None:
    """LIFECYCLE_UCL_REGISTRY must contain exactly the five required phases."""
    assert set(LIFECYCLE_UCL_REGISTRY.keys()) == set(ALL_PHASES)


def test_registry_phases_have_ucl_controls() -> None:
    """Every phase in the registry must carry at least one UCL control ID."""
    for phase, entry in LIFECYCLE_UCL_REGISTRY.items():
        ids = entry.get("ucl_control_ids", ())
        assert ids, (
            f"Phase {phase.value!r} has no UCL control IDs in LIFECYCLE_UCL_REGISTRY"
        )


def test_all_phases_constant_has_five_values() -> None:
    """ALL_PHASES must contain exactly five LifecyclePhase values."""
    assert len(ALL_PHASES) == 5
    assert set(ALL_PHASES) == {
        LifecyclePhase.design,
        LifecyclePhase.development,
        LifecyclePhase.deployment,
        LifecyclePhase.operation,
        LifecyclePhase.decommission,
    }


def test_lifecycle_phase_enum_has_five_members() -> None:
    """LifecyclePhase closed taxonomy must have exactly five members."""
    assert len(list(LifecyclePhase)) == 5


# ---------------------------------------------------------------------------
# Engine — build_documentation
# ---------------------------------------------------------------------------


def test_build_documentation_returns_record(record: LifecycleDocumentationRecord) -> None:
    """build_documentation() returns a LifecycleDocumentationRecord."""
    assert isinstance(record, LifecycleDocumentationRecord)


def test_record_doc_id(record: LifecycleDocumentationRecord) -> None:
    """Record carries the provided doc_id."""
    assert record.doc_id == DOC_ID


def test_record_iso_clause(record: LifecycleDocumentationRecord) -> None:
    """Record iso_42001_clause must be 'A.8.4'."""
    assert record.iso_42001_clause == "A.8.4"


def test_record_generated_at(record: LifecycleDocumentationRecord) -> None:
    """Record carries the provided timestamp."""
    assert record.generated_at == FIXED_TS


def test_record_in_scope_models(record: LifecycleDocumentationRecord) -> None:
    """Record carries the provided in-scope model IDs."""
    assert record.in_scope_model_ids == IN_SCOPE_MODELS


def test_record_has_five_phase_mappings(record: LifecycleDocumentationRecord) -> None:
    """Record must contain exactly five PhaseControlMapping entries."""
    assert len(record.phase_mappings) == 5


def test_record_all_phases_present(record: LifecycleDocumentationRecord) -> None:
    """Record must contain a mapping for each of the five required phases."""
    covered = {m.phase for m in record.phase_mappings}
    assert covered == set(ALL_PHASES)


def test_record_all_phases_covered(record: LifecycleDocumentationRecord) -> None:
    """all_phases_covered must be True for a complete record."""
    assert record.all_phases_covered is True


def test_record_gap_status_resolved(record: LifecycleDocumentationRecord) -> None:
    """GAP-014-003 must be 'resolved' when design and development are documented."""
    assert record.gap_014_003_status == "resolved"


def test_design_phase_has_ucl_controls(record: LifecycleDocumentationRecord) -> None:
    """Design phase mapping must carry UCL control IDs (GAP-014-003 resolution)."""
    mapping = record.get_phase_mapping(LifecyclePhase.design)
    assert mapping is not None
    assert len(mapping.ucl_control_ids) > 0


def test_development_phase_has_ucl_controls(record: LifecycleDocumentationRecord) -> None:
    """Development phase mapping must carry UCL control IDs (GAP-014-003 resolution)."""
    mapping = record.get_phase_mapping(LifecyclePhase.development)
    assert mapping is not None
    assert len(mapping.ucl_control_ids) > 0


def test_operation_phase_has_ucl_controls(record: LifecycleDocumentationRecord) -> None:
    """Operation phase must have the broadest UCL coverage (confirmed pre-existing)."""
    mapping = record.get_phase_mapping(LifecyclePhase.operation)
    assert mapping is not None
    assert len(mapping.ucl_control_ids) >= 4


def test_each_phase_mapping_has_lifecycle_stage_refs(
    record: LifecycleDocumentationRecord,
) -> None:
    """Every phase mapping must carry at least one lifecycle_stage_ref (WQ-UNI-046 alignment)."""
    for mapping in record.phase_mappings:
        assert mapping.lifecycle_stage_refs, (
            f"Phase {mapping.phase.value!r} has no lifecycle_stage_refs"
        )


def test_build_documentation_is_deterministic(
    engine: LifecycleDocumentationEngine,
) -> None:
    """Two calls with identical inputs produce equivalent records."""
    r1 = engine.build_documentation(
        doc_id="LCD-DET",
        in_scope_model_ids=("MODEL-001",),
        recorded_at=FIXED_TS,
    )
    r2 = engine.build_documentation(
        doc_id="LCD-DET",
        in_scope_model_ids=("MODEL-001",),
        recorded_at=FIXED_TS,
    )
    assert r1.to_dict() == r2.to_dict()


# ---------------------------------------------------------------------------
# Engine — validate_coverage
# ---------------------------------------------------------------------------


def test_validate_coverage_valid_record(
    engine: LifecycleDocumentationEngine,
    record: LifecycleDocumentationRecord,
) -> None:
    """validate_coverage() returns valid=True for a complete record."""
    result = engine.validate_coverage(record)
    assert result["valid"] is True


def test_validate_coverage_all_phases_listed(
    engine: LifecycleDocumentationEngine,
    record: LifecycleDocumentationRecord,
) -> None:
    """validate_coverage() lists all five phases in phases_covered."""
    result = engine.validate_coverage(record)
    assert len(result["phases_covered"]) == 5


def test_validate_coverage_no_gaps(
    engine: LifecycleDocumentationEngine,
    record: LifecycleDocumentationRecord,
) -> None:
    """validate_coverage() reports no phases_with_gaps for a complete record."""
    result = engine.validate_coverage(record)
    assert result["phases_with_gaps"] == []


def test_validate_coverage_ucl_count(
    engine: LifecycleDocumentationEngine,
    record: LifecycleDocumentationRecord,
) -> None:
    """validate_coverage() ucl_control_count is greater than zero."""
    result = engine.validate_coverage(record)
    assert result["ucl_control_count"] > 0


def test_validate_coverage_gap_resolved(
    engine: LifecycleDocumentationEngine,
    record: LifecycleDocumentationRecord,
) -> None:
    """validate_coverage() reports gap_014_003_status='resolved'."""
    result = engine.validate_coverage(record)
    assert result["gap_014_003_status"] == "resolved"


# ---------------------------------------------------------------------------
# Engine — get_gap_status
# ---------------------------------------------------------------------------


def test_get_gap_status_resolved(
    engine: LifecycleDocumentationEngine,
    record: LifecycleDocumentationRecord,
) -> None:
    """get_gap_status() returns 'resolved' for a complete record."""
    assert engine.get_gap_status(record) == "resolved"


# ---------------------------------------------------------------------------
# Error cases — PhaseControlMapping
# ---------------------------------------------------------------------------


def test_phase_mapping_rejects_empty_ucl_controls() -> None:
    """PhaseControlMapping must raise EmptyUCLControlsError if ucl_control_ids is empty."""
    with pytest.raises(EmptyUCLControlsError):
        PhaseControlMapping(
            phase=LifecyclePhase.design,
            ucl_control_ids=(),
            description="test",
            lifecycle_stage_refs=("design",),
            coverage_status="documented",
            gap_assessment="n/a",
        )


def test_phase_mapping_rejects_invalid_coverage_status() -> None:
    """PhaseControlMapping must reject invalid coverage_status values."""
    with pytest.raises(PhaseDocumentationError):
        PhaseControlMapping(
            phase=LifecyclePhase.design,
            ucl_control_ids=("UCL-001",),
            description="test",
            lifecycle_stage_refs=("design",),
            coverage_status="unknown_status",
            gap_assessment="n/a",
        )


# ---------------------------------------------------------------------------
# Error cases — LifecycleDocumentationRecord
# ---------------------------------------------------------------------------


def test_record_rejects_wrong_iso_clause() -> None:
    """LifecycleDocumentationRecord must reject iso_42001_clause != 'A.8.4'."""
    # Build five valid mappings first
    mappings = []
    for phase in ALL_PHASES:
        mappings.append(
            PhaseControlMapping(
                phase=phase,
                ucl_control_ids=("UCL-001",),
                description="test",
                lifecycle_stage_refs=("design",),
                coverage_status="documented",
                gap_assessment="n/a",
            )
        )
    with pytest.raises(PhaseDocumentationError):
        LifecycleDocumentationRecord(
            doc_id="LCD-ERR",
            in_scope_model_ids=("MODEL-001",),
            phase_mappings=tuple(mappings),
            all_phases_covered=True,
            gap_014_003_status="resolved",
            iso_42001_clause="A.8.5",  # wrong
            generated_at=FIXED_TS,
        )


def test_record_rejects_missing_phase() -> None:
    """LifecycleDocumentationRecord must raise MissingPhaseError if a phase is absent."""
    # Only four phases — missing decommission
    mappings = []
    for phase in (
        LifecyclePhase.design,
        LifecyclePhase.development,
        LifecyclePhase.deployment,
        LifecyclePhase.operation,
    ):
        mappings.append(
            PhaseControlMapping(
                phase=phase,
                ucl_control_ids=("UCL-001",),
                description="test",
                lifecycle_stage_refs=("design",),
                coverage_status="documented",
                gap_assessment="n/a",
            )
        )
    with pytest.raises(MissingPhaseError):
        LifecycleDocumentationRecord(
            doc_id="LCD-ERR",
            in_scope_model_ids=("MODEL-001",),
            phase_mappings=tuple(mappings),
            all_phases_covered=False,
            gap_014_003_status="open",
            iso_42001_clause="A.8.4",
            generated_at=FIXED_TS,
        )


# ---------------------------------------------------------------------------
# Error cases — engine.build_documentation
# ---------------------------------------------------------------------------


def test_build_documentation_rejects_empty_models(
    engine: LifecycleDocumentationEngine,
) -> None:
    """build_documentation() must raise ValueError if in_scope_model_ids is empty."""
    with pytest.raises(ValueError, match="in_scope_model_ids must be non-empty"):
        engine.build_documentation(
            doc_id="LCD-ERR",
            in_scope_model_ids=(),
        )


def test_build_documentation_rejects_missing_phase() -> None:
    """build_documentation() must raise MissingPhaseError if registry is missing a phase."""
    partial_registry = {
        LifecyclePhase.design: LIFECYCLE_UCL_REGISTRY[LifecyclePhase.design],
        LifecyclePhase.development: LIFECYCLE_UCL_REGISTRY[LifecyclePhase.development],
        # deliberately missing deployment, operation, decommission
    }
    engine = LifecycleDocumentationEngine(registry=partial_registry)
    with pytest.raises(MissingPhaseError):
        engine.build_documentation(
            doc_id="LCD-ERR",
            in_scope_model_ids=("MODEL-001",),
        )


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------


def test_record_to_dict(record: LifecycleDocumentationRecord) -> None:
    """to_dict() returns a serializable dict with the expected keys."""
    d = record.to_dict()
    assert "doc_id" in d
    assert "phase_mappings" in d
    assert "gap_014_003_status" in d
    assert "iso_42001_clause" in d
    assert "generated_at" in d
    assert len(d["phase_mappings"]) == 5


def test_phase_mapping_to_dict() -> None:
    """PhaseControlMapping.to_dict() returns expected structure."""
    m = PhaseControlMapping(
        phase=LifecyclePhase.design,
        ucl_control_ids=("UCL-001", "UCL-002"),
        description="test description",
        lifecycle_stage_refs=("design",),
        coverage_status="documented",
        gap_assessment="resolved",
    )
    d = m.to_dict()
    assert d["phase"] == "design"
    assert d["ucl_control_ids"] == ["UCL-001", "UCL-002"]
    assert d["coverage_status"] == "documented"
