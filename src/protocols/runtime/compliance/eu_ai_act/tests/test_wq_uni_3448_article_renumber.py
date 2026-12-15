# coding: utf-8
# WQ-UNI-3448
"""
Regression tests for the draft Article 71 -> final Article 49 registration
dataclass rename + backward-compat shim.

Post-market engine relocation (draft Art 49 -> final Art 72) is DEFERRED
per amended architect design sections 3 and 11; not exercised here.
"""

from __future__ import annotations

import warnings
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.eu_ai_act import (
    Art49RegistrationPayload,
    Art63FilterCondition,
    Art64Art49Package,
    Art64SelfAssessment,
    Article71RegistrationPayload,
    Art64Article71Package,
)


def _registration_kwargs(**overrides):
    base = dict(
        registration_id="art49-sys-3448",
        system_id="sys-3448",
        provider_name="Provider Co",
        provider_country="IE",
        provider_contact="ai-governance@example.test",
        system_name="Assessment Prep Tool",
        system_description="Prepares evidence for later human assessment.",
        annex_iii_area="education",
        art6_3_condition=Art63FilterCondition.PREPARATORY_TASK,
        self_assessment_ref="art64-sys-3448",
        evidence_refs=("evidence://filter-sys-3448",),
        public_summary="Not high-risk under Article 6(3)(d).",
        prepared_at=datetime(2026, 5, 19, 12, 10, 0, tzinfo=timezone.utc),
        placed_on_market_date=datetime(2026, 5, 19, 12, 5, 0, tzinfo=timezone.utc),
    )
    base.update(overrides)
    return base


def _self_assessment() -> Art64SelfAssessment:
    return Art64SelfAssessment(
        assessment_id="art64-sys-3448",
        system_id="sys-3448",
        provider_name="Provider Co",
        provider_rationale="Prepares evidence for human assessment.",
        condition_basis=Art63FilterCondition.PREPARATORY_TASK,
        filter_assessment_ref="filter-sys-3448",
        evidence_refs=("evidence://filter-sys-3448",),
        reviewer_name="Kojie Montanez",
        reviewer_role="Product Steward",
        authority_basis="Provider Article 6(4) review authority",
        assessment_version="1.0",
        created_at=datetime(2026, 5, 19, 12, 0, 0, tzinfo=timezone.utc),
        placed_on_market_date=datetime(2026, 5, 19, 12, 5, 0, tzinfo=timezone.utc),
    )


class TestArt49RegistrationPayloadRename:
    def test_a_constructs_with_article_49_default(self):
        payload = Art49RegistrationPayload(**_registration_kwargs())
        assert payload.article_ref == "Article 49"
        assert payload.registration_path == "Article 6(4) + Article 49"

    def test_c_to_dict_serialises_article_49(self):
        payload = Art49RegistrationPayload(**_registration_kwargs())
        data = payload.to_dict()
        assert data["article_ref"] == "Article 49"
        assert data["registration_path"] == "Article 6(4) + Article 49"


class TestBackwardCompatShim:
    def test_b_article71_alias_emits_deprecation_and_returns_equivalent_payload(self):
        kwargs = _registration_kwargs()
        with pytest.warns(DeprecationWarning, match="Art49RegistrationPayload"):
            legacy = Article71RegistrationPayload(**kwargs)

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            canonical = Art49RegistrationPayload(**kwargs)

        # Field-by-field equivalence (constructed via the shim is identical to
        # constructing the canonical class directly).
        assert legacy.registration_id == canonical.registration_id
        assert legacy.article_ref == canonical.article_ref == "Article 49"
        assert legacy.registration_path == canonical.registration_path
        assert legacy.to_dict() == canonical.to_dict()

    def test_d_art64_article71_package_alias_renames_and_warns(self):
        sa = _self_assessment()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            payload = Art49RegistrationPayload(**_registration_kwargs())

        with pytest.warns(DeprecationWarning, match="Art64Art49Package"):
            pkg_legacy = Art64Article71Package(
                self_assessment=sa,
                registration_payload=payload,
            )

        pkg_canonical = Art64Art49Package(
            self_assessment=sa,
            registration_payload=payload,
        )

        assert pkg_legacy.package_type == pkg_canonical.package_type
        assert pkg_legacy.package_type == "art6_4_self_assessment_article49_registration"
        assert pkg_legacy.to_dict() == pkg_canonical.to_dict()
