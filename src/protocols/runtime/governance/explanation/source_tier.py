"""Source-tier taxonomy for the baseline honesty pack (WQ-UNI-3303).

REQ 3303-R1: `SourceTier` enum (6 members).
REQ 3303-R2: `SourceDescriptor` frozen dataclass.
REQ 3303-R3: `classify_source` with hard authority floor for news/blog/model.

See docs/architecture/cluster_5c_review_honesty.md appendix A for the
publisher_kind -> SourceTier mapping table.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Literal, Mapping


class SourceTier(str, Enum):
    """REQ 3303-R1 — exactly 6 members."""

    primary_regulatory = "primary_regulatory"
    primary_technical = "primary_technical"
    secondary_authority = "secondary_authority"
    supporting = "supporting"
    inference = "inference"
    unknown = "unknown"


PublisherKind = Literal[
    "regulator",
    "court",
    "standards_body",
    "academic",
    "news",
    "blog",
    "model",
    "other",
]


# REQ 3303-R3 / Appendix A — publisher_kind -> SourceTier mapping table.
PUBLISHER_KIND_TO_TIER: Mapping[str, SourceTier] = {
    "regulator": SourceTier.primary_regulatory,
    "court": SourceTier.primary_regulatory,
    "standards_body": SourceTier.primary_technical,
    "academic": SourceTier.secondary_authority,
    "news": SourceTier.supporting,
    "blog": SourceTier.supporting,
    "model": SourceTier.inference,
    "other": SourceTier.unknown,
}


@dataclass(frozen=True)
class SourceDescriptor:
    """REQ 3303-R2 — frozen dataclass describing a cited source."""

    url_or_ref: str
    publisher: str
    publisher_kind: str
    cited_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "url_or_ref": self.url_or_ref,
            "publisher": self.publisher,
            "publisher_kind": self.publisher_kind,
            "cited_at": self.cited_at,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SourceDescriptor":
        return cls(
            url_or_ref=payload["url_or_ref"],
            publisher=payload["publisher"],
            publisher_kind=payload["publisher_kind"],
            cited_at=payload["cited_at"],
        )


def classify_source(descriptor: SourceDescriptor) -> SourceTier:
    """REQ 3303-R3 — pure classification with hard authority floor.

    `publisher_kind in ("news","blog")` MUST classify as `supporting`
    regardless of content. `publisher_kind == "model"` classifies as
    `inference`. Unknown publisher_kinds fall through to `unknown`.
    """
    return PUBLISHER_KIND_TO_TIER.get(descriptor.publisher_kind, SourceTier.unknown)
