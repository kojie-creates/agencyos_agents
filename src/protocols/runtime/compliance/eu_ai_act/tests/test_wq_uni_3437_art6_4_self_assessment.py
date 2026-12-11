# coding: utf-8
# WQ-UNI-3437
"""
Tests for Article 6(4) self-assessment and Article 49 registration packaging.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.eu_ai_act import (
    Art49RegistrationPayload,
    Art63FilterCondition,
    Art64SelfAssessment,
    Art64SelfAssessmentEngine,
    FilterAssessment,
    build_art6_4_package,
)


def _filter(exempted: bool = True) -> FilterAssessment:
    return FilterAssessment(
        system_id="sys-3437",
        condition_applied=(
            Art63FilterCondition.PREPARATORY_TASK
            if exempted
            else Art63FilterCondition.NONE
        ),
        exempted=exempted,
        reasoning="Article 6(3)(d): preparatory task.",
        assessed_at=datetime(2026, 5, 19, 12, 0, 0, tzinfo=timezone.utc),
    )


class TestArt64SelfAssessmentSchema:
    def test_self_assessment_to_dict(self):
        assessment = Art64SelfAssessment(
            assessment_id="art64-sys-3437",
            system_id="sys-3437",
            provider_name="Provider Co",
            provider_rationale="The system only prepares evidence for human assessment.",
            condition_basis=Art63FilterCondition.PREPARATORY_TASK,
            filter_assessment_ref="filter-sys-3437",
            evidence_refs=("evidence://filter-sys-3437",),
            reviewer_name="Kojie Montanez",
            reviewer_role="Product Steward",
            authority_basis="Provider Article 6(4) review authority",
            assessment_version="1.0",
            created_at=datetime(2026, 5, 19, 12, 5, 0, tzinfo=timezone.utc),
            placed_on_market_date=datetime(2026, 6, 1, tzinfo=timezone.utc),
        )

        assert assessment.to_dict()["condition_basis"] == "PREPARATORY_TASK"
        assert assessment.to_dict()["article_ref"] == "Article 6(4)"
        # WQ-UNI-3450: evidence_refs now serialise as typed nested dicts;
        # plain-string inputs coerce to UNCLASSIFIED category.
        assert assessment.to_dict()["evidence_refs"] == [
            {
                "category": "UNCLASSIFIED",
                "ref": "evidence://filter-sys-3437",
                "quantitative_metric": None,
            }
        ]

    def test_self_assessment_requires_reviewer_authority_and_evidence(self):
        with pytest.raises(ValueError, match="evidence_refs must be non-empty"):
            Art64SelfAssessment(
                assessment_id="art64-sys-3437",
                system_id="sys-3437",
                provider_name="Provider Co",
                provider_rationale="rationale",
                condition_basis=Art63FilterCondition.PREPARATORY_TASK,
                filter_assessment_ref="filter-sys-3437",
                evidence_refs=(),
                reviewer_name="Kojie Montanez",
                reviewer_role="Product Steward",
                authority_basis="Provider Article 6(4) review authority",
                assessment_version="1.0",
                created_at=datetime.now(timezone.utc),
                placed_on_market_date=datetime(2026, 6, 1, tzinfo=timezone.utc),
            )

    def test_self_assessment_rejects_none_condition(self):
        with pytest.raises(ValueError, match="condition_basis must be an Article 6\\(3\\) exemption"):
            Art64SelfAssessment(
                assessment_id="art64-sys-3437",
                system_id="sys-3437",
                provider_name="Provider Co",
                provider_rationale="rationale",
                condition_basis=Art63FilterCondition.NONE,
                filter_assessment_ref="filter-sys-3437",
                evidence_refs=("evidence://filter-sys-3437",),
                reviewer_name="Kojie Montanez",
                reviewer_role="Product Steward",
                authority_basis="Provider Article 6(4) review authority",
                assessment_version="1.0",
                created_at=datetime.now(timezone.utc),
                placed_on_market_date=datetime(2026, 6, 1, tzinfo=timezone.utc),
            )


class TestArt49RegistrationPayload:
    def test_registration_payload_to_dict(self):
        payload = Art49RegistrationPayload(
            registration_id="art49-sys-3437",
            system_id="sys-3437",
            provider_name="Provider Co",
            provider_country="IE",
            provider_contact="ai-governance@example.test",
            system_name="Assessment Prep Tool",
            system_description="Prepares evidence for later human assessment.",
            annex_iii_area="education",
            art6_3_condition=Art63FilterCondition.PREPARATORY_TASK,
            self_assessment_ref="art64-sys-3437",
            evidence_refs=("evidence://filter-sys-3437",),
            public_summary="Not high-risk under Article 6(3)(d), registered under Article 49.",
            prepared_at=datetime(2026, 5, 19, 12, 10, 0, tzinfo=timezone.utc),
            placed_on_market_date=datetime(2026, 6, 1, tzinfo=timezone.utc),
        )

        data = payload.to_dict()
        assert data["article_ref"] == "Article 49"
        assert data["registration_path"] == "Article 6(4) + Article 49"
        assert data["submission_status"] == "prepared_not_submitted"

    def test_registration_payload_requires_two_letter_country(self):
        with pytest.raises(ValueError, match="provider_country must be a 2-letter"):
            Art49RegistrationPayload(
                registration_id="art49-sys-3437",
                system_id="sys-3437",
                provider_name="Provider Co",
                provider_country="Ireland",
                provider_contact="ai-governance@example.test",
                system_name="Assessment Prep Tool",
                system_description="Prepares evidence for later human assessment.",
                annex_iii_area="education",
                art6_3_condition=Art63FilterCondition.PREPARATORY_TASK,
                self_assessment_ref="art64-sys-3437",
                evidence_refs=("evidence://filter-sys-3437",),
                public_summary="summary",
                prepared_at=datetime.now(timezone.utc),
                placed_on_market_date=datetime(2026, 6, 1, tzinfo=timezone.utc),
            )


class TestArt64SelfAssessmentEngine:
    def test_builds_self_assessment_and_article_49_payload(self):
        result = build_art6_4_package(
            filter_assessment=_filter(),
            provider_name="Provider Co",
            provider_country="IE",
            provider_contact="ai-governance@example.test",
            system_name="Assessment Prep Tool",
            system_description="Prepares evidence for later human assessment.",
            annex_iii_area="education",
            provider_rationale="The tool prepares evidence and does not replace human assessment.",
            evidence_refs=("evidence://filter-sys-3437", "evidence://review-note"),
            reviewer_name="Kojie Montanez",
            reviewer_role="Product Steward",
            authority_basis="Provider Article 6(4) review authority",
            placed_on_market_date=datetime(2099, 1, 1, tzinfo=timezone.utc),
        )

        assert result.self_assessment.condition_basis == Art63FilterCondition.PREPARATORY_TASK
        assert result.registration_payload.art6_3_condition == Art63FilterCondition.PREPARATORY_TASK
        assert result.registration_payload.self_assessment_ref == result.self_assessment.assessment_id
        assert result.to_dict()["package_type"] == "art6_4_self_assessment_article49_registration"

    def test_rejects_non_exempt_filter_assessment(self):
        engine = Art64SelfAssessmentEngine()

        with pytest.raises(ValueError, match="requires an exempted Article 6\\(3\\)"):
            engine.build_package(
                filter_assessment=_filter(exempted=False),
                provider_name="Provider Co",
                provider_country="IE",
                provider_contact="ai-governance@example.test",
                system_name="Assessment Prep Tool",
                system_description="Prepares evidence for later human assessment.",
                annex_iii_area="education",
                provider_rationale="The tool prepares evidence.",
                evidence_refs=("evidence://filter-sys-3437",),
                reviewer_name="Kojie Montanez",
                reviewer_role="Product Steward",
                authority_basis="Provider Article 6(4) review authority",
                placed_on_market_date=datetime(2099, 1, 1, tzinfo=timezone.utc),
            )

    def test_package_is_deterministic_except_timestamps(self):
        kwargs = dict(
            filter_assessment=_filter(),
            provider_name="Provider Co",
            provider_country="IE",
            provider_contact="ai-governance@example.test",
            system_name="Assessment Prep Tool",
            system_description="Prepares evidence for later human assessment.",
            annex_iii_area="education",
            provider_rationale="The tool prepares evidence.",
            evidence_refs=("evidence://filter-sys-3437",),
            reviewer_name="Kojie Montanez",
            reviewer_role="Product Steward",
            authority_basis="Provider Article 6(4) review authority",
            placed_on_market_date=datetime(2099, 1, 1, tzinfo=timezone.utc),
        )

        first = build_art6_4_package(**kwargs)
        second = build_art6_4_package(**kwargs)

        assert first.self_assessment.assessment_id == second.self_assessment.assessment_id
        assert first.registration_payload.registration_id == second.registration_payload.registration_id
        assert first.self_assessment.created_at.tzinfo is not None
        assert second.registration_payload.prepared_at.tzinfo is not None
