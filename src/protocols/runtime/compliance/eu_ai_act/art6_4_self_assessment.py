# coding: utf-8
# WQ-UNI-3437
"""
EU AI Act Article 6(4) self-assessment and Article 49 registration package.

This module prepares local evidence artifacts for systems a provider treats as
not high-risk under Article 6(3). It does not submit to the EU database.
"""

from __future__ import annotations

import logging
import warnings
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import TYPE_CHECKING, Optional

from src.protocols.runtime.compliance.eu_ai_act.art6_3_filter_schema import (
    Art63FilterCondition,
    Art63MaterialInfluenceEvidence,
    FilterAssessment,
    TypedEvidenceRef,
)
from src.protocols.runtime.compliance.eu_ai_act.eu_db_submission_adapter import SubmissionStatus

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.eu_ai_act.provider_jurisdiction import ProviderJurisdiction

logger = logging.getLogger(__name__)

# WQ-UNI-3450: categories that materially evidence non-influence over
# decision-making for Art 6(3)(c) — DETECTS_DECISION_PATTERNS.
REQUIRED_MATERIAL_INFLUENCE_CATEGORIES = frozenset({
    Art63MaterialInfluenceEvidence.OUTPUT_BYPASS_RATE,
    Art63MaterialInfluenceEvidence.HUMAN_REVIEW_STEP_COUNT,
    Art63MaterialInfluenceEvidence.OVERRIDE_TELEMETRY_REF,
})


def _require_text(name: str, value: str) -> str:
    if not value or not value.strip():
        raise ValueError(f"{name} is required and must be non-empty")
    return value.strip()


def _require_timezone(name: str, value: datetime) -> None:
    if value.tzinfo is None:
        raise ValueError(f"{name} must be timezone-aware")


@dataclass(frozen=True)
class Art64SelfAssessment:
    """
    Provider self-assessment record for Article 6(4).

    The record documents the provider's basis for treating an Annex III system
    as not high-risk after a valid Article 6(3) filter assessment.
    """

    assessment_id: str
    system_id: str
    provider_name: str
    provider_rationale: str
    condition_basis: Art63FilterCondition
    filter_assessment_ref: str
    evidence_refs: tuple[TypedEvidenceRef | str, ...]
    reviewer_name: str
    reviewer_role: str
    authority_basis: str
    assessment_version: str
    created_at: datetime
    placed_on_market_date: datetime
    article_ref: str = "Article 6(4)"

    def __post_init__(self) -> None:
        for name in (
            "assessment_id",
            "system_id",
            "provider_name",
            "provider_rationale",
            "filter_assessment_ref",
            "reviewer_name",
            "reviewer_role",
            "authority_basis",
            "assessment_version",
        ):
            _require_text(name, getattr(self, name))
        if self.condition_basis == Art63FilterCondition.NONE:
            raise ValueError("condition_basis must be an Article 6(3) exemption")
        if not self.evidence_refs:
            raise ValueError("evidence_refs must be non-empty")
        # WQ-UNI-3450: normalise evidence_refs to TypedEvidenceRef tuple.
        normalised: list[TypedEvidenceRef] = []
        saw_str = False
        for item in self.evidence_refs:
            if isinstance(item, TypedEvidenceRef):
                normalised.append(item)
            elif isinstance(item, str):
                saw_str = True
                _require_text("evidence_ref", item)
                normalised.append(TypedEvidenceRef(
                    category=Art63MaterialInfluenceEvidence.UNCLASSIFIED,
                    ref=item.strip(),
                ))
            else:
                raise TypeError(
                    "evidence_refs entries must be TypedEvidenceRef or str"
                )
        if saw_str:
            warnings.warn(
                "Plain-string evidence_refs are deprecated; pass TypedEvidenceRef "
                "with an Art63MaterialInfluenceEvidence category.",
                DeprecationWarning,
                stacklevel=2,
            )
        object.__setattr__(self, "evidence_refs", tuple(normalised))
        if self.condition_basis == Art63FilterCondition.DETECTS_DECISION_PATTERNS:
            present = {e.category for e in self.evidence_refs}
            if not (present & REQUIRED_MATERIAL_INFLUENCE_CATEGORIES):
                raise ValueError(
                    "condition_basis=DETECTS_DECISION_PATTERNS requires at least "
                    "one evidence_ref with category in "
                    "{OUTPUT_BYPASS_RATE, HUMAN_REVIEW_STEP_COUNT, OVERRIDE_TELEMETRY_REF}"
                )
        _require_timezone("created_at", self.created_at)
        _require_timezone("placed_on_market_date", self.placed_on_market_date)
        if not (self.created_at < self.placed_on_market_date):
            raise ValueError("Art 6(4) assessment must predate placement on market")

    def to_dict(self) -> dict:
        return {
            "assessment_id": self.assessment_id,
            "system_id": self.system_id,
            "provider_name": self.provider_name,
            "provider_rationale": self.provider_rationale,
            "condition_basis": self.condition_basis.value,
            "filter_assessment_ref": self.filter_assessment_ref,
            "evidence_refs": [e.to_dict() for e in self.evidence_refs],
            "reviewer_name": self.reviewer_name,
            "reviewer_role": self.reviewer_role,
            "authority_basis": self.authority_basis,
            "assessment_version": self.assessment_version,
            "created_at": self.created_at.isoformat(),
            "placed_on_market_date": self.placed_on_market_date.isoformat(),
            "article_ref": self.article_ref,
        }


@dataclass(frozen=True)
class Art49RegistrationPayload:
    """
    Prepared Article 49 registration payload for Article 6(3) non-high-risk systems.

    The payload is submission-ready data, not proof that an external EU database
    submission occurred.
    """

    registration_id: str
    system_id: str
    provider_name: str
    provider_country: str
    provider_contact: str
    system_name: str
    system_description: str
    annex_iii_area: str
    art6_3_condition: Art63FilterCondition
    self_assessment_ref: str
    evidence_refs: tuple[str, ...]
    public_summary: str
    prepared_at: datetime
    placed_on_market_date: datetime
    submission_status: str = "prepared_not_submitted"
    registration_path: str = "Article 6(4) + Article 49"
    article_ref: str = "Article 49"
    provider_jurisdiction: Optional[ProviderJurisdiction] = None

    def __post_init__(self) -> None:
        for name in (
            "registration_id",
            "system_id",
            "provider_name",
            "provider_country",
            "provider_contact",
            "system_name",
            "system_description",
            "annex_iii_area",
            "self_assessment_ref",
            "public_summary",
        ):
            _require_text(name, getattr(self, name))
        if len(self.provider_country.strip()) != 2:
            raise ValueError("provider_country must be a 2-letter country code")
        if self.art6_3_condition == Art63FilterCondition.NONE:
            raise ValueError("art6_3_condition must be an Article 6(3) exemption")
        if not self.evidence_refs:
            raise ValueError("evidence_refs must be non-empty")
        for ref in self.evidence_refs:
            _require_text("evidence_ref", ref)
        allowed = {s.value for s in SubmissionStatus}
        if self.submission_status not in allowed:
            raise ValueError(
                f"submission_status must be one of {sorted(allowed)}, "
                f"got {self.submission_status!r}"
            )
        _require_timezone("prepared_at", self.prepared_at)
        _require_timezone("placed_on_market_date", self.placed_on_market_date)
        if self.prepared_at < self.placed_on_market_date:
            logger.warning(
                "Article 49 payload prepared_at=%s precedes placed_on_market_date=%s "
                "(registration prepared pre-placement; permitted but unusual)",
                self.prepared_at.isoformat(),
                self.placed_on_market_date.isoformat(),
            )

    def to_dict(self) -> dict:
        result = {
            "registration_id": self.registration_id,
            "system_id": self.system_id,
            "provider_name": self.provider_name,
            "provider_country": self.provider_country,
            "provider_contact": self.provider_contact,
            "system_name": self.system_name,
            "system_description": self.system_description,
            "annex_iii_area": self.annex_iii_area,
            "art6_3_condition": self.art6_3_condition.value,
            "self_assessment_ref": self.self_assessment_ref,
            "evidence_refs": list(self.evidence_refs),
            "public_summary": self.public_summary,
            "prepared_at": self.prepared_at.isoformat(),
            "placed_on_market_date": self.placed_on_market_date.isoformat(),
            "submission_status": self.submission_status,
            "registration_path": self.registration_path,
            "article_ref": self.article_ref,
        }
        if self.provider_jurisdiction is not None:
            result["provider_jurisdiction"] = self.provider_jurisdiction.to_dict()
        return result


@dataclass(frozen=True)
class Art64Art49Package:
    """Combined Article 6(4) self-assessment and Article 49 registration package."""

    self_assessment: Art64SelfAssessment
    registration_payload: Art49RegistrationPayload
    package_type: str = "art6_4_self_assessment_article49_registration"

    def to_dict(self) -> dict:
        return {
            "package_type": self.package_type,
            "self_assessment": self.self_assessment.to_dict(),
            "registration_payload": self.registration_payload.to_dict(),
        }


class Art64SelfAssessmentEngine:
    """Build Article 6(4) self-assessment and Article 49 registration packages."""

    FRAMEWORK_ID = "EU-AI-ACT"

    def build_package(
        self,
        *,
        filter_assessment: FilterAssessment,
        provider_name: str,
        provider_country: str,
        provider_contact: str,
        system_name: str,
        system_description: str,
        annex_iii_area: str,
        provider_rationale: str,
        evidence_refs: tuple[str, ...],
        reviewer_name: str,
        reviewer_role: str,
        authority_basis: str,
        placed_on_market_date: datetime,
        assessment_version: str = "1.0",
        provider_domicile: str = "",
        output_jurisdictions: tuple[str, ...] = (),
        eu_aia_deferral_date: Optional[date] = None,
    ) -> Art64Art49Package:
        if not filter_assessment.exempted:
            raise ValueError(
                "Article 6(4) package requires an exempted Article 6(3) filter assessment"
            )
        condition = filter_assessment.condition_applied
        if condition == Art63FilterCondition.NONE:
            raise ValueError(
                "Article 6(4) package requires an Article 6(3) exemption condition"
            )

        system_id = _require_text("system_id", filter_assessment.system_id)
        assessment_id = f"art64-{system_id}"
        registration_id = f"art49-{system_id}"
        filter_ref = f"filter-{system_id}"
        now = datetime.now(timezone.utc)

        self_assessment = Art64SelfAssessment(
            assessment_id=assessment_id,
            system_id=system_id,
            provider_name=provider_name,
            provider_rationale=provider_rationale,
            condition_basis=condition,
            filter_assessment_ref=filter_ref,
            evidence_refs=tuple(evidence_refs),
            reviewer_name=reviewer_name,
            reviewer_role=reviewer_role,
            authority_basis=authority_basis,
            assessment_version=assessment_version,
            created_at=now,
            placed_on_market_date=placed_on_market_date,
        )
        # Build ProviderJurisdiction when domicile is provided
        pj: Optional[ProviderJurisdiction] = None
        if provider_domicile:
            from src.protocols.runtime.compliance.eu_ai_act.provider_jurisdiction import (
                ProviderJurisdiction,
            )
            pj = ProviderJurisdiction(
                provider_domicile=provider_domicile,
                output_jurisdictions=output_jurisdictions,
                eu_aia_deferral_date=eu_aia_deferral_date,
            )

        registration_payload = Art49RegistrationPayload(
            registration_id=registration_id,
            system_id=system_id,
            provider_name=provider_name,
            provider_country=provider_country,
            provider_contact=provider_contact,
            system_name=system_name,
            system_description=system_description,
            annex_iii_area=annex_iii_area,
            art6_3_condition=condition,
            self_assessment_ref=assessment_id,
            evidence_refs=tuple(evidence_refs),
            public_summary=(
                f"{system_name} is prepared for Article 49 registration as an "
                f"Article 6(3) non-high-risk system based on {condition.value}."
            ),
            prepared_at=now,
            placed_on_market_date=placed_on_market_date,
            provider_jurisdiction=pj,
        )
        return Art64Art49Package(
            self_assessment=self_assessment,
            registration_payload=registration_payload,
        )


def build_art6_4_package(**kwargs) -> Art64Art49Package:
    """Convenience wrapper for Art64SelfAssessmentEngine.build_package()."""

    return Art64SelfAssessmentEngine().build_package(**kwargs)


# WQ-UNI-3448: backward-compat shims for the draft Article 71 → final Article 49
# renumbering. Construction via these aliases emits DeprecationWarning. Scheduled
# for removal in a follow-up cleanup ticket.
def Article71RegistrationPayload(*args, **kwargs):  # noqa: N802 - preserves legacy name
    """Deprecated. Use Art49RegistrationPayload."""
    warnings.warn(
        "Article71RegistrationPayload is deprecated; use Art49RegistrationPayload "
        "(Regulation 2024/1689 renumbering).",
        DeprecationWarning,
        stacklevel=2,
    )
    return Art49RegistrationPayload(*args, **kwargs)


def Art64Article71Package(*args, **kwargs):  # noqa: N802 - preserves legacy name
    """Deprecated. Use Art64Art49Package."""
    warnings.warn(
        "Art64Article71Package is deprecated; use Art64Art49Package "
        "(Regulation 2024/1689 renumbering).",
        DeprecationWarning,
        stacklevel=2,
    )
    return Art64Art49Package(*args, **kwargs)
