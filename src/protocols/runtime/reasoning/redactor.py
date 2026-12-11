"""
ReasoningRedactor - WQ-277.
"""
from __future__ import annotations
from src.protocols.runtime.reasoning.schema import ModelReasoning
from src.protocols.runtime.reasoning.config import ReasoningConfig


class ReasoningRedactor:
    def redact(self, reasoning: ModelReasoning, config: ReasoningConfig) -> ModelReasoning:
        intermediate = reasoning.intermediate_outputs if not config.redact_raw_output else ()
        safe_metadata = {
            k: v for k, v in reasoning.model_metadata.items()
            if k in config.allowed_metadata_keys
        }
        return ModelReasoning(
            reasoning_id=reasoning.reasoning_id,
            decision_id=reasoning.decision_id,
            reasoning_summary=reasoning.reasoning_summary,
            confidence_score=reasoning.confidence_score,
            tool_calls=reasoning.tool_calls,
            intermediate_outputs=intermediate,
            model_metadata=safe_metadata,
            redacted=True,
            captured_at=reasoning.captured_at,
        )
