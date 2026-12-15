"""
Model Reasoning schema - WQ-277.

Frozen dataclass representing auditable reasoning signals captured
during a governance decision. No raw chain-of-thought is stored.
"""
from __future__ import annotations
import uuid
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ModelReasoning:
    reasoning_id: str
    decision_id: str | None
    reasoning_summary: str
    confidence_score: float | None
    # Each dict entry SHOULD include a "rule_id" key when the call corresponds
    # to a rule evaluation, e.g.:
    #   {"name": "evaluate_rule", "rule_id": "R-001", "result": "PASS"}
    tool_calls: tuple[dict, ...]
    intermediate_outputs: tuple[dict, ...]
    model_metadata: dict
    redacted: bool
    captured_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "reasoning_id": self.reasoning_id,
            "decision_id": self.decision_id,
            "reasoning_summary": self.reasoning_summary,
            "confidence_score": self.confidence_score,
            "tool_calls": list(self.tool_calls),
            "intermediate_outputs": list(self.intermediate_outputs),
            "model_metadata": dict(self.model_metadata),
            "redacted": self.redacted,
            "captured_at": self.captured_at,
        }
