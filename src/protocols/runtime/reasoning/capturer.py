"""
ReasoningCapturer - WQ-277.

Non-blocking: all capture failures return None.
"""
from __future__ import annotations
import uuid
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.reasoning.schema import ModelReasoning
from src.protocols.runtime.reasoning.config import ReasoningConfig


class ReasoningCapturer:
    def __init__(self, config: ReasoningConfig | None = None):
        self._config = config or ReasoningConfig()

    def capture(
        self,
        decision_id: str | None = None,
        tool_calls: list[dict] | None = None,
        intermediate_outputs: list[dict] | None = None,
        model_metadata: dict | None = None,
        reasoning_summary: str | None = None,
        confidence_score: float | None = None,
    ) -> ModelReasoning | None:
        if not self._config.enabled:
            return None
        try:
            calls = tuple(tool_calls or [])
            outputs = tuple(intermediate_outputs or [])
            metadata = dict(model_metadata or {})
            summary = reasoning_summary or self.fallback_summarize(
                list(calls), decision_outcome=None
            )
            return ModelReasoning(
                reasoning_id=str(uuid.uuid4()),
                decision_id=decision_id,
                reasoning_summary=summary,
                confidence_score=confidence_score,
                tool_calls=calls,
                intermediate_outputs=outputs,
                model_metadata=metadata,
                redacted=False,
                captured_at=datetime.now(timezone.utc).isoformat(),
            )
        except Exception:
            return None

    def fallback_summarize(
        self, tool_calls: list[dict], decision_outcome: str | None
    ) -> str:
        parts = []
        if tool_calls:
            names = [tc.get("name", "unknown") for tc in tool_calls]
            parts.append("Tools invoked: " + ", ".join(names))
        if decision_outcome:
            parts.append("Outcome: " + decision_outcome)
        return "; ".join(parts) if parts else "No reasoning signals captured."
