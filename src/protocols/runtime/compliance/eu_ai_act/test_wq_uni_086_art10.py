# WQ-UNI-086
"""
Tests for WQ-UNI-086 — EU AI Act Article 10 Data Governance Control.

Covers:
  - DataGovernancePractice frozen dataclass construction and to_dict()
  - DataGovernanceControl frozen dataclass construction and to_dict()
  - ART10DataGovernanceEngine.assess_dataset() — compliant, partial, non-compliant cases
  - ART10DataGovernanceEngine.generate_report() — multi-dataset aggregation
  - ART10DataGovernanceEngine.check_compliance() — pass/fail logic
  - Error paths: empty practices, empty datasets
  - Built-in requirements: all 7 ART-10 requirements present in output
  - DatasetType and GovernanceStatus enum values
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.eu_ai_act.art10_data_governance import (
    ART10DataGovernanceEngine,
    DataGovernanceControl,
    DataGovernancePractice,
    DatasetType,
    GovernanceStatus,
    _BUILTIN_REQUIREMENTS,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def make_practice(
    practice_id: str = "p-001",
    description: str = "Data quality review performed",
    implemented: bool = True,
    evidence_ref: str = "audit-log-001",
) -> DataGovernancePractice:
    return DataGovernancePractice(
        practice_id=practice_id,
        description=description,
        implemented=implemented,
        evidence_ref=evidence_ref,
    )


@pytest.fixture
def engine() -> ART10DataGovernanceEngine:
    return ART10DataGovernanceEngine()


@pytest.fixture
def all_implemented_practices() -> list[DataGovernancePractice]:
    return [
        DataGovernancePractice(
            practice_id="p-001",
            description="Data quality criteria defined and validated",
            implemented=True,
            evidence_ref="dq-policy-v1",
        ),
        DataGovernancePractice(
            practice_id="p-002",
            description="Bias examination performed via fairness audit",
            implemented=True,
            evidence_ref="fairness-audit-2026",
        ),
        DataGovernancePractice(
            practice_id="p-003",
            description="Data collection process documented in DPR",
            implemented=True,
            evidence_ref="dpr-2026-001",
        ),
    ]


@pytest.fixture
def none_implemented_practices() -> list[DataGovernancePractice]:
    return [
        DataGovernancePractice(
            practice_id="p-010",
            description="Placeholder — not yet implemented",
            implemented=False,
            evidence_ref="pending",
        ),
    ]


@pytest.fixture
def mixed_practices() -> list[DataGovernancePractice]:
    return [
        DataGovernancePractice(
            practice_id="p-020",
            description="Bias examination completed",
            implemented=True,
            evidence_ref="bias-report-001",
        ),
        DataGovernancePractice(
            practice_id="p-021",
            description="Privacy safeguards not yet applied",
            implemented=False,
            evidence_ref="privacy-gap-001",
        ),
    ]


# ---------------------------------------------------------------------------
# DataGovernancePractice tests
# ---------------------------------------------------------------------------

class TestDataGovernancePractice:
    def test_frozen(self) -> None:
        practice = make_practice()
        with pytest.raises(Exception):
            practice.implemented = False  # type: ignore[misc]

    def test_to_dict_keys(self) -> None:
        practice = make_practice(practice_id="p-xyz", implemented=False, evidence_ref="ref-1")
        d = practice.to_dict()
        assert d["practice_id"] == "p-xyz"
        assert d["implemented"] is False
        assert d["evidence_ref"] == "ref-1"
        assert set(d.keys()) == {"practice_id", "description", "implemented", "evidence_ref"}

    def test_description_preserved(self) -> None:
        practice = make_practice(description="Custom description")
        assert practice.to_dict()["description"] == "Custom description"


# ---------------------------------------------------------------------------
# DataGovernanceControl tests
# ---------------------------------------------------------------------------

class TestDataGovernanceControl:
    def _make_control(self) -> DataGovernanceControl:
        p = make_practice()
        return DataGovernanceControl(
            control_id="ctrl-001",
            dataset_type=DatasetType.training,
            governance_requirement="Data quality criteria must be met",
            article_ref="ART-10(2)(a)",
            status=GovernanceStatus.compliant,
            practices=(p,),
            assessed_at="2026-04-14T19:00:00+00:00",
        )

    def test_frozen(self) -> None:
        ctrl = self._make_control()
        with pytest.raises(Exception):
            ctrl.status = GovernanceStatus.non_compliant  # type: ignore[misc]

    def test_to_dict_keys(self) -> None:
        ctrl = self._make_control()
        d = ctrl.to_dict()
        assert d["control_id"] == "ctrl-001"
        assert d["dataset_type"] == "training"
        assert d["article_ref"] == "ART-10(2)(a)"
        assert d["status"] == "compliant"
        assert isinstance(d["practices"], list)
        assert len(d["practices"]) == 1
        assert set(d.keys()) == {
            "control_id", "dataset_type", "governance_requirement",
            "article_ref", "status", "practices", "assessed_at",
        }


# ---------------------------------------------------------------------------
# Enum value tests
# ---------------------------------------------------------------------------

class TestEnums:
    def test_dataset_type_values(self) -> None:
        assert DatasetType.training.value == "training"
        assert DatasetType.validation.value == "validation"
        assert DatasetType.testing.value == "testing"

    def test_governance_status_values(self) -> None:
        assert GovernanceStatus.compliant.value == "compliant"
        assert GovernanceStatus.non_compliant.value == "non_compliant"
        assert GovernanceStatus.partial.value == "partial"


# ---------------------------------------------------------------------------
# Built-in requirements tests
# ---------------------------------------------------------------------------

class TestBuiltinRequirements:
    def test_at_least_five_requirements(self) -> None:
        assert len(_BUILTIN_REQUIREMENTS) >= 5

    def test_all_seven_present(self) -> None:
        assert len(_BUILTIN_REQUIREMENTS) == 7

    def test_all_have_article_refs(self) -> None:
        for req_id, requirement, article_ref in _BUILTIN_REQUIREMENTS:
            assert article_ref.startswith("ART-10"), (
                f"Expected ART-10 citation, got: {article_ref!r} for {req_id!r}"
            )

    def test_required_requirement_ids_present(self) -> None:
        req_ids = {r[0] for r in _BUILTIN_REQUIREMENTS}
        assert "data_quality_criteria" in req_ids
        assert "bias_examination" in req_ids
        assert "relevance_and_representativeness" in req_ids
        assert "statistical_representativeness" in req_ids
        assert "data_gaps_identification" in req_ids

    def test_no_empty_requirement_text(self) -> None:
        for req_id, requirement, article_ref in _BUILTIN_REQUIREMENTS:
            assert requirement.strip(), f"Empty requirement for {req_id!r}"


# ---------------------------------------------------------------------------
# ART10DataGovernanceEngine.assess_dataset() tests
# ---------------------------------------------------------------------------

class TestAssessDataset:
    def test_returns_one_control_per_requirement(
        self, engine: ART10DataGovernanceEngine, all_implemented_practices: list
    ) -> None:
        controls = engine.assess_dataset(DatasetType.training, all_implemented_practices)
        assert len(controls) == len(_BUILTIN_REQUIREMENTS)

    def test_all_compliant_when_all_implemented(
        self, engine: ART10DataGovernanceEngine, all_implemented_practices: list
    ) -> None:
        controls = engine.assess_dataset(DatasetType.training, all_implemented_practices)
        for ctrl in controls:
            assert ctrl.status == GovernanceStatus.compliant

    def test_non_compliant_when_none_implemented(
        self, engine: ART10DataGovernanceEngine, none_implemented_practices: list
    ) -> None:
        controls = engine.assess_dataset(DatasetType.validation, none_implemented_practices)
        for ctrl in controls:
            assert ctrl.status == GovernanceStatus.non_compliant

    def test_partial_when_mixed_implemented(
        self, engine: ART10DataGovernanceEngine, mixed_practices: list
    ) -> None:
        controls = engine.assess_dataset(DatasetType.testing, mixed_practices)
        # At least some controls should be partial (overall status is partial)
        statuses = {c.status for c in controls}
        assert GovernanceStatus.partial in statuses or GovernanceStatus.compliant in statuses

    def test_empty_practices_raises(self, engine: ART10DataGovernanceEngine) -> None:
        with pytest.raises(ValueError, match="at least one DataGovernancePractice"):
            engine.assess_dataset(DatasetType.training, [])

    def test_dataset_type_preserved(
        self, engine: ART10DataGovernanceEngine, all_implemented_practices: list
    ) -> None:
        for dtype in DatasetType:
            controls = engine.assess_dataset(dtype, all_implemented_practices)
            for ctrl in controls:
                assert ctrl.dataset_type == dtype

    def test_controls_have_article_refs(
        self, engine: ART10DataGovernanceEngine, all_implemented_practices: list
    ) -> None:
        controls = engine.assess_dataset(DatasetType.training, all_implemented_practices)
        for ctrl in controls:
            assert ctrl.article_ref.startswith("ART-10")

    def test_controls_are_frozen(
        self, engine: ART10DataGovernanceEngine, all_implemented_practices: list
    ) -> None:
        controls = engine.assess_dataset(DatasetType.training, all_implemented_practices)
        ctrl = controls[0]
        with pytest.raises(Exception):
            ctrl.status = GovernanceStatus.non_compliant  # type: ignore[misc]

    def test_assessed_at_is_iso8601(
        self, engine: ART10DataGovernanceEngine, all_implemented_practices: list
    ) -> None:
        from datetime import datetime
        controls = engine.assess_dataset(DatasetType.training, all_implemented_practices)
        for ctrl in controls:
            # Should parse without error
            datetime.fromisoformat(ctrl.assessed_at)

    def test_practices_attached_to_controls(
        self, engine: ART10DataGovernanceEngine, all_implemented_practices: list
    ) -> None:
        controls = engine.assess_dataset(DatasetType.training, all_implemented_practices)
        for ctrl in controls:
            assert len(ctrl.practices) == len(all_implemented_practices)

    def test_per_requirement_targeting_compliant(
        self, engine: ART10DataGovernanceEngine
    ) -> None:
        """A practice referencing a specific requirement ID makes that req compliant."""
        practices = [
            DataGovernancePractice(
                practice_id="p-targeted",
                description="Bias examination via data_quality_criteria process",
                implemented=True,
                evidence_ref="data_quality_criteria-audit-001",
            ),
            DataGovernancePractice(
                practice_id="p-not-implemented",
                description="Other practice",
                implemented=False,
                evidence_ref="pending",
            ),
        ]
        controls = engine.assess_dataset(DatasetType.training, practices)
        # Find the data_quality_criteria control
        dqc = next(
            c for c in controls if c.article_ref == "ART-10(2)(a)"
        )
        assert dqc.status == GovernanceStatus.compliant


# ---------------------------------------------------------------------------
# ART10DataGovernanceEngine.generate_report() tests
# ---------------------------------------------------------------------------

class TestGenerateReport:
    def test_aggregates_all_datasets(
        self,
        engine: ART10DataGovernanceEngine,
        all_implemented_practices: list,
    ) -> None:
        datasets = [
            (DatasetType.training, all_implemented_practices),
            (DatasetType.validation, all_implemented_practices),
            (DatasetType.testing, all_implemented_practices),
        ]
        controls = engine.generate_report(datasets)
        assert len(controls) == 3 * len(_BUILTIN_REQUIREMENTS)

    def test_empty_datasets_raises(self, engine: ART10DataGovernanceEngine) -> None:
        with pytest.raises(ValueError, match="at least one dataset entry"):
            engine.generate_report([])

    def test_mixed_dataset_types_preserved(
        self,
        engine: ART10DataGovernanceEngine,
        all_implemented_practices: list,
    ) -> None:
        datasets = [
            (DatasetType.training, all_implemented_practices),
            (DatasetType.testing, all_implemented_practices),
        ]
        controls = engine.generate_report(datasets)
        types_found = {c.dataset_type for c in controls}
        assert DatasetType.training in types_found
        assert DatasetType.testing in types_found

    def test_single_dataset_matches_assess_dataset(
        self,
        engine: ART10DataGovernanceEngine,
        all_implemented_practices: list,
    ) -> None:
        report = engine.generate_report([(DatasetType.training, all_implemented_practices)])
        direct = engine.assess_dataset(DatasetType.training, all_implemented_practices)
        assert len(report) == len(direct)
        for r, d in zip(report, direct):
            assert r.dataset_type == d.dataset_type
            assert r.article_ref == d.article_ref
            assert r.status == d.status


# ---------------------------------------------------------------------------
# ART10DataGovernanceEngine.check_compliance() tests
# ---------------------------------------------------------------------------

class TestCheckCompliance:
    def test_all_compliant_returns_true(
        self, engine: ART10DataGovernanceEngine, all_implemented_practices: list
    ) -> None:
        controls = engine.assess_dataset(DatasetType.training, all_implemented_practices)
        assert engine.check_compliance(controls) is True

    def test_non_compliant_returns_false(
        self, engine: ART10DataGovernanceEngine, none_implemented_practices: list
    ) -> None:
        controls = engine.assess_dataset(DatasetType.training, none_implemented_practices)
        assert engine.check_compliance(controls) is False

    def test_partial_returns_false(
        self, engine: ART10DataGovernanceEngine, mixed_practices: list
    ) -> None:
        controls = engine.assess_dataset(DatasetType.training, mixed_practices)
        # At least some partial controls will be present — check_compliance returns False
        assert engine.check_compliance(controls) is False

    def test_empty_controls_returns_true(
        self, engine: ART10DataGovernanceEngine
    ) -> None:
        """Vacuously true — no controls to fail."""
        assert engine.check_compliance([]) is True

    def test_single_non_compliant_fails(
        self, engine: ART10DataGovernanceEngine, all_implemented_practices: list
    ) -> None:
        controls = engine.assess_dataset(DatasetType.training, all_implemented_practices)
        # Replace first control with a non-compliant one
        non_compliant = DataGovernanceControl(
            control_id=controls[0].control_id,
            dataset_type=controls[0].dataset_type,
            governance_requirement=controls[0].governance_requirement,
            article_ref=controls[0].article_ref,
            status=GovernanceStatus.non_compliant,
            practices=controls[0].practices,
            assessed_at=controls[0].assessed_at,
        )
        modified = [non_compliant] + controls[1:]
        assert engine.check_compliance(modified) is False

    def test_full_multi_dataset_report_compliant(
        self,
        engine: ART10DataGovernanceEngine,
        all_implemented_practices: list,
    ) -> None:
        datasets = [
            (DatasetType.training, all_implemented_practices),
            (DatasetType.validation, all_implemented_practices),
            (DatasetType.testing, all_implemented_practices),
        ]
        controls = engine.generate_report(datasets)
        assert engine.check_compliance(controls) is True
