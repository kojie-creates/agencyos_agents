"""WQ-UNI-3543 — Classification Gate.

Applies ClassifiedInput tagging to inbound governed inputs before admissibility.
Creates DataLineageRecord for every classified intake.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
import hashlib

from src.protocols.runtime.governance.data_classification import (
    ClassifiedInput,
    DataClassification,
    make_classified_input,
)
from src.protocols.runtime.governance.data_lineage import DataLineageRecord


@dataclass(frozen=True)
class ClassificationResult:
    classified_input: ClassifiedInput
    lineage: DataLineageRecord
    classified: bool = True

    def to_dict(self) -> dict:
        return {
            "classified": self.classified,
            "classification": self.classified_input.classification.value,
            "source": self.classified_input.source,
            "classified_by": self.classified_input.classified_by,
            "classified_at": self.classified_input.classified_at,
            "lineage_id": self.lineage.lineage_id,
            "usage_context": self.lineage.usage_context,
        }


def _hash_input(raw_input: str) -> str:
    return hashlib.sha256(raw_input.encode()).hexdigest()


def classify_governed_input(
    raw_input: str,
    source: str = "user_submission",
    classification: DataClassification = DataClassification.INTERNAL,
    classified_by: str = "classification_gate",
) -> ClassificationResult:
    """Classify a governed input and create a lineage record.

    Raw input is hashed to produce input_ref — raw value is never stored.
    """
    input_ref = _hash_input(raw_input)
    ci = make_classified_input(
        input_ref=input_ref,
        classification=classification,
        source=source,
        classified_by=classified_by,
    )
    lineage = DataLineageRecord(
        input_ref=input_ref,
        source=source,
        usage_context="intake",
        classification=classification,
    )
    return ClassificationResult(classified_input=ci, lineage=lineage)


def ensure_classified(
    raw_input: str,
    source: str = "user_submission",
    classified_by: str = "classification_gate",
) -> ClassificationResult:
    """Default classification gate — INTERNAL by default."""
    return classify_governed_input(
        raw_input=raw_input,
        source=source,
        classification=DataClassification.INTERNAL,
        classified_by=classified_by,
    )
