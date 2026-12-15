"""Claim-tag taxonomy + IDK marker for the honesty pack (WQ-UNI-3303).

REQ 3303-R4: `ClaimType` enum (4 members).
REQ 3303-R5: `ClaimTag` frozen dataclass.
REQ 3303-R6: `ClaimTagSet` mixed-claim decomposition invariant.
REQ 3303-R7: `default_keyword_tagger` covering all 4 ClaimType members + unknown fallback.
REQ 3303-R8: `IDontKnowMarker` + `assert_no_inference_alongside_idk` co-presence rejection.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Iterable, Literal, Mapping


class ClaimType(str, Enum):
    """REQ 3303-R4 — exactly 4 members."""

    market = "market"
    technical = "technical"
    legal = "legal"
    unknown = "unknown"


Confidence = Literal["low", "medium", "high"]


# REQ 3303-R8 — first-class IDK marker.
IDontKnowMarker: str = "<I_DO_NOT_KNOW>"


class HonestyPackError(Exception):
    """REQ 3303-R18 — common base for honesty-pack exceptions."""


class MixedHonestyError(HonestyPackError):
    """Raised when IDK marker co-exists with non-unknown ClaimTag."""


class HygieneConfigError(HonestyPackError):
    """Raised on invalid hygiene/pack configuration."""


class PackRoutingError(HonestyPackError):
    """Raised when rule-change routing through 5b lifecycle fails."""


@dataclass(frozen=True)
class ClaimTag:
    """REQ 3303-R5 — one tag per (claim_text, claim_type) pair."""

    claim_text: str
    claim_type: ClaimType
    confidence: Confidence
    tagger_id: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim_text": self.claim_text,
            "claim_type": self.claim_type.value,
            "confidence": self.confidence,
            "tagger_id": self.tagger_id,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ClaimTag":
        return cls(
            claim_text=payload["claim_text"],
            claim_type=ClaimType(payload["claim_type"]),
            confidence=payload["confidence"],
            tagger_id=payload["tagger_id"],
        )


@dataclass(frozen=True)
class ClaimTagSet:
    """REQ 3303-R6 — mixed-claim invariant enforced at construction.

    A single sentence carrying multiple `claim_type` values MUST decompose
    into multiple `ClaimTag` entries. A composite (single tag with mixed
    type) is structurally impossible because `claim_type` is a scalar; this
    class additionally guards that any sentence appearing in multiple tags
    does so with *distinct* claim_types (never a duplicate tag per type).
    """

    tags: tuple[ClaimTag, ...]
    tagged_at: str

    def __post_init__(self) -> None:
        # Guard: same claim_text + same claim_type duplicated is a structural
        # invariant violation (a sentence with mixed types must be decomposed
        # into distinct (text, type) pairs, not duplicated).
        seen: set[tuple[str, ClaimType]] = set()
        for t in self.tags:
            key = (t.claim_text, t.claim_type)
            if key in seen:
                raise HygieneConfigError(
                    f"duplicate (claim_text, claim_type) tag: {key!r}"
                )
            seen.add(key)

    def to_dict(self) -> dict[str, Any]:
        return {
            "tags": [t.to_dict() for t in self.tags],
            "tagged_at": self.tagged_at,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ClaimTagSet":
        return cls(
            tags=tuple(ClaimTag.from_dict(t) for t in payload["tags"]),
            tagged_at=payload["tagged_at"],
        )

    def claim_types(self) -> tuple[ClaimType, ...]:
        return tuple(t.claim_type for t in self.tags)


# REQ 3303-R7 — `ClaimTagger` callable contract.
ClaimTagger = Callable[[str], ClaimTagSet]


# Keyword heuristics for the default tagger.
_MARKET_KEYWORDS = ("market", "revenue", "pricing", "customer", "sales", "tam")
_TECHNICAL_KEYWORDS = ("api", "latency", "throughput", "schema", "deploy", "spec", "rfc")
_LEGAL_KEYWORDS = ("statute", "regulation", "gdpr", "compliance", "legal", "court", "law")


def _sentence_split(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p for p in parts if p]


def _classify_sentence(sentence: str) -> list[ClaimType]:
    s = sentence.lower()
    matched: list[ClaimType] = []
    if any(k in s for k in _MARKET_KEYWORDS):
        matched.append(ClaimType.market)
    if any(k in s for k in _TECHNICAL_KEYWORDS):
        matched.append(ClaimType.technical)
    if any(k in s for k in _LEGAL_KEYWORDS):
        matched.append(ClaimType.legal)
    return matched


def default_keyword_tagger(text: str) -> ClaimTagSet:
    """REQ 3303-R7 — simple keyword tagger.

    Sentences with no recognized keyword tag as `claim_type=unknown` with
    `confidence=low`. Sentences matching multiple categories decompose into
    one `ClaimTag` per matched type (REQ 3303-R6 mixed-claim invariant).
    """
    from datetime import datetime, timezone

    tags: list[ClaimTag] = []
    for sentence in _sentence_split(text):
        matched = _classify_sentence(sentence)
        if not matched:
            tags.append(
                ClaimTag(
                    claim_text=sentence,
                    claim_type=ClaimType.unknown,
                    confidence="low",
                    tagger_id="default_keyword_tagger",
                )
            )
            continue
        for ct in matched:
            tags.append(
                ClaimTag(
                    claim_text=sentence,
                    claim_type=ct,
                    confidence="medium",
                    tagger_id="default_keyword_tagger",
                )
            )
    return ClaimTagSet(
        tags=tuple(tags),
        tagged_at=datetime.now(timezone.utc).isoformat(),
    )


def tag_claim(text: str, *, tagger: ClaimTagger | None = None) -> ClaimTagSet:
    """REQ 3303-R7 — public tagging entry point."""
    fn = tagger if tagger is not None else default_keyword_tagger
    return fn(text)


def assert_no_inference_alongside_idk(text: str, tags: Iterable[ClaimTag]) -> None:
    """REQ 3303-R8 — IDK + non-unknown ClaimTag co-presence is a violation."""
    if IDontKnowMarker not in text:
        return
    for t in tags:
        if t.claim_type is not ClaimType.unknown:
            raise MixedHonestyError(
                "I_DO_NOT_KNOW marker cannot coexist with non-unknown ClaimTag "
                f"(found claim_type={t.claim_type.value!r})"
            )
