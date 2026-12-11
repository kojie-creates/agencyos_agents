"""
ReasoningStore - WQ-277.
"""
from __future__ import annotations
import threading
from src.protocols.runtime.reasoning.schema import ModelReasoning


class ReasoningStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._by_id: dict[str, ModelReasoning] = {}
        self._by_decision: dict[str, str] = {}

    def append(self, reasoning: ModelReasoning) -> None:
        with self._lock:
            self._by_id[reasoning.reasoning_id] = reasoning
            if reasoning.decision_id:
                self._by_decision[reasoning.decision_id] = reasoning.reasoning_id

    def save(self, reasoning: ModelReasoning) -> None:
        self.append(reasoning)

    def get_by_decision(self, decision_id: str) -> ModelReasoning | None:
        with self._lock:
            rid = self._by_decision.get(decision_id)
            return self._by_id.get(rid) if rid else None

    def get_by_rule(self, rule_id: str) -> list[ModelReasoning]:
        with self._lock:
            return [
                r for r in self._by_id.values()
                if any(entry.get("rule_id") == rule_id for entry in r.tool_calls)
            ]
