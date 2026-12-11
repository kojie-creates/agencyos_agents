"""WQ-298: Data Lineage Tracking.

Captures source, transformations applied, and usage context for each
classified input as it flows through governed workflows.

Lineage records are additive — they extend the trace without altering
decision logic. They carry the classification forward from the ClassifiedInput
so downstream enforcement can validate usage at any point.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional
import uuid

from src.protocols.runtime.governance.data_classification import DataClassification


@dataclass
class DataLineageRecord:
    """Tracks the full lifecycle of a classified input through the system.

    - input_ref: References ClassifiedInput.input_ref (never the raw value)
    - source: Original data source label
    - transformations: Ordered list of transformation labels applied
    - usage_context: The workflow or step consuming this input
    - consumed_at: When this input was consumed in the workflow
    - classification: Carried forward from the originating ClassifiedInput
    """

    input_ref: str
    source: str
    usage_context: str
    classification: DataClassification

    # Optional fields (all default-safe)
    lineage_id: str = field(default_factory=lambda: f"lin_{uuid.uuid4().hex[:16]}")
    transformations: List[str] = field(default_factory=list)
    consumed_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    workflow_id: Optional[str] = None
    trace_id: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "lineage_id": self.lineage_id,
            "input_ref": self.input_ref,
            "source": self.source,
            "transformations": list(self.transformations),
            "usage_context": self.usage_context,
            "consumed_at": self.consumed_at,
            "classification": self.classification.value,
            "workflow_id": self.workflow_id,
            "trace_id": self.trace_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "DataLineageRecord":
        return cls(
            lineage_id=data["lineage_id"],
            input_ref=data["input_ref"],
            source=data["source"],
            transformations=list(data.get("transformations", [])),
            usage_context=data["usage_context"],
            consumed_at=data["consumed_at"],
            classification=DataClassification(data["classification"]),
            workflow_id=data.get("workflow_id"),
            trace_id=data.get("trace_id"),
        )
