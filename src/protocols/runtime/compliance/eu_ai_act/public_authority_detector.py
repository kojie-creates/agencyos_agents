# coding: utf-8
# WQ-UNI-3439
"""
EU AI Act public-authority relationship detector.

The detector is conservative and evidence-based. It distinguishes direct public
authority actors from private actors acting on behalf of public authorities,
ordinary private actors, and insufficient-evidence cases.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Iterable


class PublicAuthorityRelationship(str, Enum):
    """Relationship between an actor and a public authority."""

    DIRECT_PUBLIC_AUTHORITY = "DIRECT_PUBLIC_AUTHORITY"
    ACTING_ON_BEHALF = "ACTING_ON_BEHALF"
    PRIVATE_ACTOR = "PRIVATE_ACTOR"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class PublicAuthorityAssessment:
    """Immutable public-authority relationship assessment."""

    actor_id: str
    relationship: PublicAuthorityRelationship
    public_authority_ref: str | None
    matched_signals: tuple[str, ...]
    delegated_basis: str | None
    reasoning: str
    assessed_at: datetime

    def __post_init__(self) -> None:
        if not self.actor_id or not self.actor_id.strip():
            raise ValueError("actor_id is required and must be non-empty")
        if not self.reasoning or not self.reasoning.strip():
            raise ValueError("reasoning is required and must be non-empty")
        if self.assessed_at.tzinfo is None:
            raise ValueError("assessed_at must be timezone-aware")
        if self.relationship in (
            PublicAuthorityRelationship.DIRECT_PUBLIC_AUTHORITY,
            PublicAuthorityRelationship.ACTING_ON_BEHALF,
        ) and not self.public_authority_ref:
            raise ValueError(
                f"{self.relationship.value} requires public_authority_ref"
            )
        if (
            self.relationship == PublicAuthorityRelationship.ACTING_ON_BEHALF
            and not self.delegated_basis
        ):
            raise ValueError("ACTING_ON_BEHALF requires delegated_basis")

    def to_dict(self) -> dict:
        return {
            "actor_id": self.actor_id,
            "relationship": self.relationship.value,
            "public_authority_ref": self.public_authority_ref,
            "matched_signals": list(self.matched_signals),
            "delegated_basis": self.delegated_basis,
            "reasoning": self.reasoning,
            "assessed_at": self.assessed_at.isoformat(),
        }


class PublicAuthorityDetector:
    """Deterministic public-authority relationship detector."""

    FRAMEWORK_ID = "EU-AI-ACT"

    _PUBLIC_AUTHORITY_SIGNALS: tuple[str, ...] = (
        "government agency",
        "ministry",
        "regulator",
        "municipality",
        "public authority",
        "law enforcement authority",
        "court",
        "tax authority",
        "social security authority",
        "municipal regulator",
    )
    _DELEGATION_SIGNALS: tuple[str, ...] = (
        "acting on behalf of",
        "under mandate from",
        "delegated by",
        "delegated authority",
        "commissioned by",
        "procured by",
        "service provider to",
        "contractor for",
        "processor for",
    )
    _PRIVATE_SIGNALS: tuple[str, ...] = (
        "private",
        "company",
        "vendor",
        "provider",
        "enterprise",
        "saas",
        "contractor",
    )
    _WEAK_PUBLIC_SECTOR_SIGNALS: tuple[str, ...] = (
        "public sector customers",
        "public-sector customers",
        "public sector",
    )

    def assess(
        self,
        actor_id: str,
        descriptor: str,
        personhood_assessment: Any | None = None,
    ) -> PublicAuthorityAssessment:
        if not actor_id or not actor_id.strip():
            raise ValueError("actor_id is required and must be non-empty")
        if not descriptor or not descriptor.strip():
            raise ValueError("descriptor is required and must be non-empty")

        actor_id = actor_id.strip()
        normalized = self._normalize(descriptor)
        authority_signals = self._matches(normalized, self._PUBLIC_AUTHORITY_SIGNALS)
        delegation_signals = self._matches(normalized, self._DELEGATION_SIGNALS)
        private_signals = self._matches(normalized, self._PRIVATE_SIGNALS)
        weak_signals = self._matches(normalized, self._WEAK_PUBLIC_SECTOR_SIGNALS)
        personhood_signals = self._personhood_signals(personhood_assessment)

        matched: list[str] = []
        matched.extend(private_signals)
        matched.extend(delegation_signals)
        matched.extend(authority_signals)
        matched.extend(personhood_signals)

        if weak_signals and not authority_signals and not delegation_signals:
            return PublicAuthorityAssessment(
                actor_id=actor_id,
                relationship=PublicAuthorityRelationship.UNKNOWN,
                public_authority_ref=None,
                matched_signals=tuple(weak_signals + personhood_signals),
                delegated_basis=None,
                reasoning=(
                    "insufficient evidence to determine direct public authority or "
                    "delegated public-authority relationship."
                ),
                assessed_at=datetime.now(timezone.utc),
            )

        if authority_signals and delegation_signals:
            authority_ref = authority_signals[0]
            basis = self._delegated_basis(delegation_signals, authority_ref)
            return PublicAuthorityAssessment(
                actor_id=actor_id,
                relationship=PublicAuthorityRelationship.ACTING_ON_BEHALF,
                public_authority_ref=authority_ref,
                matched_signals=tuple(matched),
                delegated_basis=basis,
                reasoning=(
                    "Descriptor contains delegation and public authority signals; "
                    "classified as acting on behalf of a public authority."
                ),
                assessed_at=datetime.now(timezone.utc),
            )

        if authority_signals and not private_signals:
            authority_ref = authority_signals[0]
            return PublicAuthorityAssessment(
                actor_id=actor_id,
                relationship=PublicAuthorityRelationship.DIRECT_PUBLIC_AUTHORITY,
                public_authority_ref=authority_ref,
                matched_signals=tuple(authority_signals + personhood_signals),
                delegated_basis=None,
                reasoning=(
                    "Descriptor contains direct public authority evidence; "
                    "classified as direct public authority."
                ),
                assessed_at=datetime.now(timezone.utc),
            )

        if private_signals and not authority_signals and not delegation_signals:
            return PublicAuthorityAssessment(
                actor_id=actor_id,
                relationship=PublicAuthorityRelationship.PRIVATE_ACTOR,
                public_authority_ref=None,
                matched_signals=tuple(private_signals + personhood_signals),
                delegated_basis=None,
                reasoning=(
                    "Descriptor contains private actor evidence and no public "
                    "authority delegation evidence."
                ),
                assessed_at=datetime.now(timezone.utc),
            )

        signals = weak_signals + delegation_signals + personhood_signals
        return PublicAuthorityAssessment(
            actor_id=actor_id,
            relationship=PublicAuthorityRelationship.UNKNOWN,
            public_authority_ref=None,
            matched_signals=tuple(signals),
            delegated_basis=None,
            reasoning=(
                "insufficient evidence to determine direct public authority or "
                "delegated public-authority relationship."
            ),
            assessed_at=datetime.now(timezone.utc),
        )

    @staticmethod
    def _normalize(value: str) -> str:
        return " ".join(value.lower().split())

    @classmethod
    def _matches(cls, normalized: str, signals: Iterable[str]) -> list[str]:
        found: list[str] = []
        for signal in signals:
            normalized_signal = cls._normalize(signal)
            if normalized_signal in normalized:
                found.append(signal)
        return found

    @staticmethod
    def _delegated_basis(delegation_signals: list[str], authority_ref: str) -> str:
        return f"{delegation_signals[0]} {authority_ref}"

    @staticmethod
    def _personhood_signals(personhood_assessment: Any | None) -> list[str]:
        if personhood_assessment is None:
            return []
        kind: Any = None
        if isinstance(personhood_assessment, dict):
            kind = personhood_assessment.get("kind")
        else:
            kind = getattr(personhood_assessment, "kind", None)
        if kind is None:
            return []
        value = getattr(kind, "value", kind)
        return [f"personhood:{value}"]


def assess_public_authority_relationship(
    actor_id: str,
    descriptor: str,
    personhood_assessment: Any | None = None,
) -> PublicAuthorityAssessment:
    """Convenience wrapper for PublicAuthorityDetector.assess()."""

    return PublicAuthorityDetector().assess(
        actor_id=actor_id,
        descriptor=descriptor,
        personhood_assessment=personhood_assessment,
    )
