# coding: utf-8
# WQ-UNI-3439
"""
Tests for deterministic public-authority relationship detection.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.eu_ai_act import (
    PublicAuthorityAssessment,
    PublicAuthorityDetector,
    PublicAuthorityRelationship,
    assess_public_authority_relationship,
)


class TestPublicAuthorityAssessmentSchema:
    def test_assessment_to_dict(self):
        assessment = PublicAuthorityAssessment(
            actor_id="actor-3439",
            relationship=PublicAuthorityRelationship.ACTING_ON_BEHALF,
            public_authority_ref="Ministry of Health",
            matched_signals=("acting on behalf of", "ministry"),
            delegated_basis="acting on behalf of Ministry of Health",
            reasoning="Descriptor contains delegation and public authority signals.",
            assessed_at=datetime(2026, 5, 19, 12, 0, 0, tzinfo=timezone.utc),
        )

        assert assessment.to_dict() == {
            "actor_id": "actor-3439",
            "relationship": "ACTING_ON_BEHALF",
            "public_authority_ref": "Ministry of Health",
            "matched_signals": ["acting on behalf of", "ministry"],
            "delegated_basis": "acting on behalf of Ministry of Health",
            "reasoning": "Descriptor contains delegation and public authority signals.",
            "assessed_at": "2026-05-19T12:00:00+00:00",
        }

    def test_delegated_relationship_requires_authority_ref_and_basis(self):
        with pytest.raises(ValueError, match="requires public_authority_ref"):
            PublicAuthorityAssessment(
                actor_id="actor-3439",
                relationship=PublicAuthorityRelationship.ACTING_ON_BEHALF,
                public_authority_ref=None,
                matched_signals=("acting on behalf of",),
                delegated_basis="acting on behalf of Ministry of Health",
                reasoning="invalid",
                assessed_at=datetime.now(timezone.utc),
            )

    def test_direct_relationship_requires_authority_ref(self):
        with pytest.raises(ValueError, match="requires public_authority_ref"):
            PublicAuthorityAssessment(
                actor_id="actor-3439",
                relationship=PublicAuthorityRelationship.DIRECT_PUBLIC_AUTHORITY,
                public_authority_ref=None,
                matched_signals=("regulator",),
                delegated_basis=None,
                reasoning="invalid",
                assessed_at=datetime.now(timezone.utc),
            )

    def test_naive_timestamp_rejected(self):
        with pytest.raises(ValueError, match="assessed_at must be timezone-aware"):
            PublicAuthorityAssessment(
                actor_id="actor-3439",
                relationship=PublicAuthorityRelationship.UNKNOWN,
                public_authority_ref=None,
                matched_signals=(),
                delegated_basis=None,
                reasoning="insufficient evidence",
                assessed_at=datetime.now(),
            )


class TestPublicAuthorityDetector:
    @pytest.fixture
    def detector(self):
        return PublicAuthorityDetector()

    def test_direct_public_authority_detection(self, detector):
        result = detector.assess(
            actor_id="agency-001",
            descriptor="The deployer is a national tax authority responsible for benefit eligibility decisions.",
        )

        assert result.relationship == PublicAuthorityRelationship.DIRECT_PUBLIC_AUTHORITY
        assert result.public_authority_ref == "tax authority"
        assert "tax authority" in result.matched_signals
        assert "direct public authority" in result.reasoning

    def test_private_actor_acting_on_behalf_detection(self, detector):
        result = detector.assess(
            actor_id="vendor-001",
            descriptor="Private vendor acting on behalf of the Ministry of Health under mandate from the public authority.",
        )

        assert result.relationship == PublicAuthorityRelationship.ACTING_ON_BEHALF
        assert result.public_authority_ref == "ministry"
        assert "acting on behalf of" in result.matched_signals
        assert "under mandate from" in result.matched_signals
        assert result.delegated_basis is not None

    def test_private_actor_without_authority_signal(self, detector):
        result = detector.assess(
            actor_id="vendor-002",
            descriptor="Private SaaS provider offering compliance workflow tooling to enterprise customers.",
        )

        assert result.relationship == PublicAuthorityRelationship.PRIVATE_ACTOR
        assert result.public_authority_ref is None
        assert "private" in result.matched_signals

    def test_public_sector_customer_language_is_unknown(self, detector):
        result = detector.assess(
            actor_id="vendor-003",
            descriptor="The company serves public sector customers and regulated enterprises.",
        )

        assert result.relationship == PublicAuthorityRelationship.UNKNOWN
        assert result.public_authority_ref is None
        assert "insufficient" in result.reasoning

    def test_delegation_without_public_authority_signal_is_unknown(self, detector):
        result = detector.assess(
            actor_id="vendor-004",
            descriptor="The contractor is commissioned by a private hospital network.",
        )

        assert result.relationship == PublicAuthorityRelationship.UNKNOWN
        assert result.public_authority_ref is None

    def test_optional_personhood_input_is_accepted_without_dependency(self, detector):
        result = detector.assess(
            actor_id="vendor-005",
            descriptor="Service provider to a municipal regulator under delegated authority.",
            personhood_assessment={"kind": "LEGAL_PERSON"},
        )

        assert result.relationship == PublicAuthorityRelationship.ACTING_ON_BEHALF
        assert "personhood:LEGAL_PERSON" in result.matched_signals

    def test_convenience_function(self):
        result = assess_public_authority_relationship(
            actor_id="court-001",
            descriptor="The actor is a court using the system for case triage.",
        )

        assert result.relationship == PublicAuthorityRelationship.DIRECT_PUBLIC_AUTHORITY
        assert result.public_authority_ref == "court"

    def test_empty_actor_id_raises(self, detector):
        with pytest.raises(ValueError, match="actor_id is required"):
            detector.assess(actor_id="", descriptor="public authority")

    def test_empty_descriptor_raises(self, detector):
        with pytest.raises(ValueError, match="descriptor is required"):
            detector.assess(actor_id="actor-3439", descriptor="")
