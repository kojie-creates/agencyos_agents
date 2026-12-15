"""WQ-298: Data Classification Schema.

Defines the classification levels and ClassifiedInput wrapper.
Classification is declarative — no ML, no raw value storage.

Every input entering the governance system must be wrapped in
a ClassifiedInput before processing. The raw value is never
stored here — only an input_ref (identifier or hash) is retained.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


class DataClassification(str, Enum):
    """Four-level data classification taxonomy.

    Levels (least to most restricted):
    - PUBLIC: No sensitivity. May be shared freely.
    - INTERNAL: Internal use only. Not for external export.
    - SENSITIVE: Restricted access. May not appear in logs, dashboards,
      or exports.
    - REGULATED: Subject to regulatory constraints (e.g., GDPR, HIPAA).
      May only be processed in regulated_workflow contexts.
    """
    PUBLIC = "public"
    INTERNAL = "internal"
    SENSITIVE = "sensitive"
    REGULATED = "regulated"


@dataclass(frozen=True)
class ClassifiedInput:
    """Wraps an input reference with its data classification metadata.

    Stores the input_ref (identifier/reference) only — never the raw value.
    This ensures sensitive data is not persisted through the classification layer.
    """

    input_ref: str                 # Stable identifier for this input (never the raw value)
    classification: DataClassification
    source: str                    # Origin label (e.g. "user_submission", "external_feed")
    classified_by: str             # Actor or system that applied classification
    classified_at: str             # ISO8601 UTC timestamp

    def to_dict(self) -> dict:
        return {
            "input_ref": self.input_ref,
            "classification": self.classification.value,
            "source": self.source,
            "classified_by": self.classified_by,
            "classified_at": self.classified_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ClassifiedInput":
        return cls(
            input_ref=data["input_ref"],
            classification=DataClassification(data["classification"]),
            source=data["source"],
            classified_by=data["classified_by"],
            classified_at=data["classified_at"],
        )


def make_classified_input(
    input_ref: str,
    classification: DataClassification,
    source: str,
    classified_by: str,
    classified_at: Optional[str] = None,
) -> ClassifiedInput:
    """Convenience constructor for ClassifiedInput with auto-timestamp."""
    ts = classified_at or datetime.now(timezone.utc).isoformat()
    return ClassifiedInput(
        input_ref=input_ref,
        classification=classification,
        source=source,
        classified_by=classified_by,
        classified_at=ts,
    )
