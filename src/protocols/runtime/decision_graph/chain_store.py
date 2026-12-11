"""
Decision Continuity Graph — InMemoryChainStore — WQ-264.

Simple in-memory dict-backed chain store.

Implements the chain_store interface required by DecisionGraphQuery and
used as a decision_registry by DecisionGraphBuilder.

Interface:
    get(decision_id: str) -> DecisionChain | None
    put_chain(chain: DecisionChain) -> None
    list_ids() -> list[str]
    find_by_trace_id(trace_id: str) -> DecisionChain | None
    get(trace_id: str) -> str | None          — registry-compat alias
    put(trace_id: str, decision_id: str) -> None  — registry-compat alias
    get_chain(decision_id: str) -> DecisionChain | None
"""

from __future__ import annotations

from typing import Optional

from src.protocols.runtime.decision_graph.schema import DecisionChain, NodeKind


class InMemoryChainStore:
    """Thread-unsafe in-memory store. Sufficient for single-worker FastAPI."""

    def __init__(self) -> None:
        self._chains: dict[str, DecisionChain] = {}          # decision_id -> chain
        self._trace_to_decision: dict[str, str] = {}         # trace_id -> decision_id
        self._decision_to_trace: dict[str, str] = {}         # decision_id -> trace_id

    # ------------------------------------------------------------------
    # chain_store interface
    # ------------------------------------------------------------------

    def get(self, decision_id: str) -> Optional[DecisionChain]:
        """Return chain by decision_id, or None."""
        return self._chains.get(decision_id)

    def put_chain(self, chain: DecisionChain) -> None:
        """Persist or overwrite a chain."""
        self._chains[chain.decision_id] = chain
        # Index trace event nodes for fast trace lookup
        for node in chain.nodes.values():
            if getattr(node, "kind", None) == NodeKind.TRACE_EVENT:
                # Index via trace_id attribute
                tid = getattr(node, "trace_id", None)
                if tid:
                    self._trace_to_decision[tid] = chain.decision_id
                    self._decision_to_trace[chain.decision_id] = tid
                # Also extract from node_id format: trace:{trace_id}:{sequence}
                node_id = getattr(node, "node_id", "") or ""
                if node_id.startswith("trace:"):
                    parts = node_id.split(":", 2)
                    if len(parts) >= 2 and parts[1]:
                        extracted_tid = parts[1]
                        self._trace_to_decision[extracted_tid] = chain.decision_id
                        self._decision_to_trace[chain.decision_id] = extracted_tid

    def list_ids(self) -> list[str]:
        """Return all decision_ids."""
        return list(self._chains.keys())

    def find_by_trace_id(self, trace_id: str) -> Optional[DecisionChain]:
        """Return chain whose trace events include trace_id, or None."""
        did = self._trace_to_decision.get(trace_id)
        if did is None:
            return None
        return self._chains.get(did)

    def get_trace_id(self, decision_id: str) -> Optional[str]:
        """Return the trace_id for a given decision_id, or None if not found."""
        return self._decision_to_trace.get(decision_id)

    def get_chain(self, decision_id: str) -> Optional[DecisionChain]:
        """Alias of get() for decision_registry compat."""
        return self.get(decision_id)

    # ------------------------------------------------------------------
    # decision_registry interface (used by DecisionGraphBuilder)
    # get_decision_id(trace_id) -> str | None
    # put(trace_id, decision_id)
    # ------------------------------------------------------------------

    def get_decision_id(self, trace_id: str) -> Optional[str]:
        """Return the decision_id previously stored for trace_id, or None."""
        return self._trace_to_decision.get(trace_id)

    def put(self, trace_id: str, decision_id: str) -> None:
        """Record trace_id -> decision_id mapping (without a full chain)."""
        self._trace_to_decision[trace_id] = decision_id
