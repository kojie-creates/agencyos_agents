# coding: utf-8
# WQ-UNI-3447
"""
Tests for Article 6(4) placed_on_market_date precedence.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.compliance.eu_ai_act import (
    Art49RegistrationPayload,
    Art63FilterCondition,
    Art64SelfAssessment,
    FilterAssessment,
    build_art6_4_package,
)


def _filter(exempted: bool = True) -> FilterAssessment:
    return FilterAssessment(
        system_id="sys-3447",
        condition_applied=(
            Art63FilterCondition.PREPARATORY_TASK
            if exempted
            else Art63FilterCondition.NONE
        ),
        exempted=exempted,
        reasoning="Article 6(3)(d): preparatory task.",
        assessed_at=datetime(2026, 5, 19, 12, 0, 0, tzinfo=timezone.utc),
    )


def _self_assessment_kwargs(**overrides):
    base = dict(
        assessment_id="art64-sys-3447",
        system_id="sys-3447",
        provider_name="Provider Co",
        provider_rationale="Prepares evidence for human assessment.",
        condition_basis=Art63FilterCondition.PREPARATORY_TASK,
        filter_assessment_ref="filter-sys-3447",
        evidence_refs=("evidence://filter-sys-3447",),
        reviewer_name="Kojie Montanez",
        reviewer_role="Product Steward",
        authority_basis="Provider Article 6(4) review authority",
        assessment_version="1.0",
        created_at=datetime(2026, 5, 19, 12, 0, 0, tzinfo=timezone.utc),
        placed_on_market_date=datetime(2026, 5, 19, 12, 5, 0, tzinfo=timezone.utc),
    )
    base.update(overrides)
    return base


def _registration_kwargs(**overrides):
    base = dict(
        registration_id="art71-sys-3447",
        system_id="sys-3447",
        provider_name="Provider Co",
        provider_country="IE",
        provider_contact="ai-governance@example.test",
        system_name="Assessment Prep Tool",
        system_description="Prepares evidence for later human assessment.",
        annex_iii_area="education",
        art6_3_condition=Art63FilterCondition.PREPARATORY_TASK,
        self_assessment_ref="art64-sys-3447",
        evidence_refs=("evidence://filter-sys-3447",),
        public_summary="Not high-risk under Article 6(3)(d).",
        prepared_at=datetime(2026, 5, 19, 12, 10, 0, tzinfo=timezone.utc),
        placed_on_market_date=datetime(2026, 5, 19, 12, 5, 0, tzinfo=timezone.utc),
    )
    base.update(overrides)
    return base


class TestPlacedOnMarketPrecedence:
    def test_a_strict_less_than_succeeds(self):
        created = datetime(2026, 5, 19, 12, 0, 0, tzinfo=timezone.utc)
        placed = created + timedelta(minutes=5)
        assessment = Art64SelfAssessment(**_self_assessment_kwargs(
            created_at=created, placed_on_market_date=placed,
        ))
        assert assessment.to_dict()["placed_on_market_date"] == placed.isoformat()

    def test_b_equal_timestamps_rejected(self):
        ts = datetime(2026, 5, 19, 12, 0, 0, tzinfo=timezone.utc)
        with pytest.raises(ValueError, match="Art 6\\(4\\) assessment must predate placement on market"):
            Art64SelfAssessment(**_self_assessment_kwargs(
                created_at=ts, placed_on_market_date=ts,
            ))

    def test_c_created_after_placed_rejected(self):
        created = datetime(2026, 5, 19, 12, 0, 1, tzinfo=timezone.utc)
        placed = datetime(2026, 5, 19, 12, 0, 0, tzinfo=timezone.utc)
        with pytest.raises(ValueError, match="Art 6\\(4\\) assessment must predate placement on market"):
            Art64SelfAssessment(**_self_assessment_kwargs(
                created_at=created, placed_on_market_date=placed,
            ))

    def test_d_naive_placed_on_market_rejected(self):
        with pytest.raises(ValueError, match="placed_on_market_date must be timezone-aware"):
            Art64SelfAssessment(**_self_assessment_kwargs(
                placed_on_market_date=datetime(2026, 5, 19, 12, 5, 0),
            ))

    def test_e_article49_prepared_before_placed_warns_not_raises(self, caplog):
        prepared = datetime(2026, 5, 19, 12, 0, 0, tzinfo=timezone.utc)
        placed = datetime(2026, 6, 1, 0, 0, 0, tzinfo=timezone.utc)
        with caplog.at_level(logging.WARNING):
            payload = Art49RegistrationPayload(**_registration_kwargs(
                prepared_at=prepared, placed_on_market_date=placed,
            ))
        assert payload.to_dict()["placed_on_market_date"] == placed.isoformat()
        warning_records = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert any(
            "prepared_at" in r.getMessage() and "placed_on_market_date" in r.getMessage()
            for r in warning_records
        )

    def test_f_engine_threads_placed_on_market_date_to_both(self):
        placed = datetime(2099, 1, 1, tzinfo=timezone.utc)
        result = build_art6_4_package(
            filter_assessment=_filter(),
            provider_name="Provider Co",
            provider_country="IE",
            provider_contact="ai-governance@example.test",
            system_name="Assessment Prep Tool",
            system_description="Prepares evidence for later human assessment.",
            annex_iii_area="education",
            provider_rationale="The tool prepares evidence and does not replace human assessment.",
            evidence_refs=("evidence://filter-sys-3447",),
            reviewer_name="Kojie Montanez",
            reviewer_role="Product Steward",
            authority_basis="Provider Article 6(4) review authority",
            placed_on_market_date=placed,
        )
        assert result.self_assessment.placed_on_market_date == placed
        assert result.registration_payload.placed_on_market_date == placed
