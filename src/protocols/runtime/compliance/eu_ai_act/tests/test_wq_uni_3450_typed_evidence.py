# coding: utf-8
# WQ-UNI-3450
"""
Tests for typed evidence categories in Article 6(4) self-assessment.

Covers REQ-3450-001..006 via design §8 cases (a)-(j).
"""

from __future__ import annotations

import warnings
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.eu_ai_act.art6_3_filter_schema import (
    Art63FilterCondition,
    Art63MaterialInfluenceEvidence,
    TypedEvidenceRef,
)
from src.protocols.runtime.compliance.eu_ai_act.art6_4_self_assessment import (
    Art64SelfAssessment,
)


CREATED_AT = datetime(2026, 5, 19, 12, 0, 0, tzinfo=timezone.utc)
PLACED_AT = datetime(2026, 6, 1, 12, 0, 0, tzinfo=timezone.utc)


def _build(
    *,
    condition_basis: Art63FilterCondition,
    evidence_refs: tuple,
) -> Art64SelfAssessment:
    return Art64SelfAssessment(
        assessment_id="art64-sys-3450",
        system_id="sys-3450",
        provider_name="Provider Co",
        provider_rationale="Rationale for treating system as non-high-risk.",
        condition_basis=condition_basis,
        filter_assessment_ref="filter-sys-3450",
        evidence_refs=evidence_refs,
        reviewer_name="Kojie Montanez",
        reviewer_role="Product Steward",
        authority_basis="Provider Article 6(4) review authority",
        assessment_version="1.0",
        created_at=CREATED_AT,
        placed_on_market_date=PLACED_AT,
    )


class TestTypedEvidence:
    # (a) REQ-3450-002, REQ-3450-003
    def test_a_typed_refs_no_warning(self):
        refs = (
            TypedEvidenceRef(
                category=Art63MaterialInfluenceEvidence.CONTROL_HIERARCHY_DIAGRAM,
                ref="doc://diagram-1",
            ),
        )
        with warnings.catch_warnings():
            warnings.simplefilter("error", DeprecationWarning)
            assessment = _build(
                condition_basis=Art63FilterCondition.NARROW_PROCEDURAL_TASK,
                evidence_refs=refs,
            )
        assert isinstance(assessment.evidence_refs[0], TypedEvidenceRef)
        assert (
            assessment.evidence_refs[0].category
            == Art63MaterialInfluenceEvidence.CONTROL_HIERARCHY_DIAGRAM
        )

    # (b) REQ-3450-003, REQ-3450-005
    def test_b_plain_strings_emit_deprecation_and_coerce(self):
        with pytest.warns(DeprecationWarning):
            assessment = _build(
                condition_basis=Art63FilterCondition.NARROW_PROCEDURAL_TASK,
                evidence_refs=("evidence://a", "evidence://b"),
            )
        for entry in assessment.evidence_refs:
            assert isinstance(entry, TypedEvidenceRef)
            assert entry.category == Art63MaterialInfluenceEvidence.UNCLASSIFIED

    # (c) REQ-3450-003 — mixed
    def test_c_mixed_tuple_one_warning(self):
        typed = TypedEvidenceRef(
            category=Art63MaterialInfluenceEvidence.DECISION_DELTA_STUDY,
            ref="doc://study-1",
        )
        with pytest.warns(DeprecationWarning) as records:
            assessment = _build(
                condition_basis=Art63FilterCondition.NARROW_PROCEDURAL_TASK,
                evidence_refs=(typed, "evidence://legacy"),
            )
        assert sum(1 for r in records if issubclass(r.category, DeprecationWarning)) == 1
        assert (
            assessment.evidence_refs[0].category
            == Art63MaterialInfluenceEvidence.DECISION_DELTA_STUDY
        )
        assert (
            assessment.evidence_refs[1].category
            == Art63MaterialInfluenceEvidence.UNCLASSIFIED
        )

    # (d) REQ-3450-004 — insufficient categories
    def test_d_detects_decision_patterns_requires_material_influence(self):
        refs = (
            TypedEvidenceRef(
                category=Art63MaterialInfluenceEvidence.DECISION_DELTA_STUDY,
                ref="doc://1",
            ),
            TypedEvidenceRef(
                category=Art63MaterialInfluenceEvidence.USER_AUTONOMY_AUDIT,
                ref="doc://2",
            ),
        )
        with pytest.raises(ValueError) as exc:
            _build(
                condition_basis=Art63FilterCondition.DETECTS_DECISION_PATTERNS,
                evidence_refs=refs,
            )
        msg = str(exc.value)
        assert "OUTPUT_BYPASS_RATE" in msg
        assert "HUMAN_REVIEW_STEP_COUNT" in msg
        assert "OVERRIDE_TELEMETRY_REF" in msg

    # (e) REQ-3450-004 — satisfied
    def test_e_detects_decision_patterns_with_output_bypass_rate(self):
        refs = (
            TypedEvidenceRef(
                category=Art63MaterialInfluenceEvidence.OUTPUT_BYPASS_RATE,
                ref="metric://bypass",
                quantitative_metric=0.02,
            ),
            TypedEvidenceRef(
                category=Art63MaterialInfluenceEvidence.USER_AUTONOMY_AUDIT,
                ref="doc://audit",
            ),
        )
        assessment = _build(
            condition_basis=Art63FilterCondition.DETECTS_DECISION_PATTERNS,
            evidence_refs=refs,
        )
        assert assessment.condition_basis == Art63FilterCondition.DETECTS_DECISION_PATTERNS

    # (f) REQ-3450-004 — rule does not apply to other conditions
    @pytest.mark.parametrize(
        "condition",
        [
            Art63FilterCondition.NARROW_PROCEDURAL_TASK,
            Art63FilterCondition.IMPROVES_COMPLETED_HUMAN_ACTIVITY,
            Art63FilterCondition.PREPARATORY_TASK,
        ],
    )
    def test_f_other_conditions_no_material_influence_gate(self, condition):
        refs = (
            TypedEvidenceRef(
                category=Art63MaterialInfluenceEvidence.CONTROL_HIERARCHY_DIAGRAM,
                ref="doc://diagram",
            ),
        )
        assessment = _build(condition_basis=condition, evidence_refs=refs)
        assert assessment.condition_basis == condition

    # (g) REQ-3450-002 — TypedEvidenceRef construction variants
    def test_g_typed_evidence_ref_construction(self):
        a = TypedEvidenceRef(
            category=Art63MaterialInfluenceEvidence.OUTPUT_BYPASS_RATE,
            ref="ref-1",
            quantitative_metric=None,
        )
        b = TypedEvidenceRef(
            category=Art63MaterialInfluenceEvidence.OUTPUT_BYPASS_RATE,
            ref="ref-2",
            quantitative_metric=0.0,
        )
        assert a.quantitative_metric is None
        assert b.quantitative_metric == 0.0

    # (h) REQ-3450-005 — round-trip
    def test_h_round_trip_to_dict_from_dict(self):
        refs = (
            TypedEvidenceRef(
                category=Art63MaterialInfluenceEvidence.OUTPUT_BYPASS_RATE,
                ref="metric://bypass",
                quantitative_metric=0.05,
            ),
            TypedEvidenceRef(
                category=Art63MaterialInfluenceEvidence.HUMAN_REVIEW_STEP_COUNT,
                ref="metric://steps",
                quantitative_metric=3.0,
            ),
        )
        original = _build(
            condition_basis=Art63FilterCondition.DETECTS_DECISION_PATTERNS,
            evidence_refs=refs,
        )
        serialised = original.to_dict()
        rebuilt_refs = tuple(
            TypedEvidenceRef.from_dict(e) for e in serialised["evidence_refs"]
        )
        rebuilt = _build(
            condition_basis=Art63FilterCondition.DETECTS_DECISION_PATTERNS,
            evidence_refs=rebuilt_refs,
        )
        assert rebuilt.evidence_refs == original.evidence_refs

    # (i) — whitespace-only ref rejected
    def test_i_typed_evidence_ref_whitespace_rejected(self):
        with pytest.raises(ValueError, match="ref is required"):
            TypedEvidenceRef(
                category=Art63MaterialInfluenceEvidence.OUTPUT_BYPASS_RATE,
                ref="   ",
            )

    # (j) — non-enum category rejected
    def test_j_typed_evidence_ref_non_enum_category_rejected(self):
        with pytest.raises(TypeError, match="category must be"):
            TypedEvidenceRef(
                category="OUTPUT_BYPASS_RATE",  # type: ignore[arg-type]
                ref="ref-1",
            )
