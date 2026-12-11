"""
ReasoningAPI - WQ-277.
"""
from __future__ import annotations
from typing import Any

from src.protocols.runtime.reasoning.store import ReasoningStore
from src.protocols.runtime.reasoning.config import ReasoningConfig
from src.protocols.runtime.reasoning.redactor import ReasoningRedactor


class ReasoningAPI:
    def __init__(self, store: ReasoningStore, config: ReasoningConfig | None = None):
        self._store = store
        self._config = config or ReasoningConfig()
        self._redactor = ReasoningRedactor()

    def get_reasoning_by_decision(self, decision_id: str) -> dict[str, Any] | None:
        reasoning = self._store.get_by_decision(decision_id)
        if reasoning is None:
            return None
        if self._config.redact_raw_output:
            reasoning = self._redactor.redact(reasoning, self._config)
        return reasoning.to_dict()
