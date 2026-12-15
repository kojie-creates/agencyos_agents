"""
Decision Continuity Graph — DecisionGraphQuery — WQ-264.

Provides the read-only query surface for the decision chain.

Design constraints
------------------
- Constructor injection only. No internal construction of heavy dependencies.
- Read-only. Does not write to any store or log.
- Returns DecisionChain (schema.py) as the single unified response type.
- The query layer does NOT call DecisionGraphBuilder directly; it operates
  against a chain_store that persists pre-built chains.

chain_store dependency
----------------------
Object with:
    .get(decision_id: str) -> DecisionChain | None
    .list_ids() -> list[str]
    .find_by_trace_id(trace_id: str) -> DecisionChain | None  (optional)
"""

from __future__ import annotations

from typing import Any

from src.protocols.runtime.decision_graph.schema import DecisionChain, NodeKind


class DecisionGraphQuery:
    """
    Read-only query interface for decision chains.
    """

    def __init__(self, chain_store: Any) -> None:
        self._chain_store = chain_store

    def full_chain(self, decision_id: str) -> DecisionChain:
        """
        Return the complete DecisionChain for decision_id.

        Raises
        ------
        KeyError:
            decision_id not found.
        """
        chain = self._chain_store.get(decision_id)
        if chain is None:
            raise KeyError(f"decision_id={decision_id!r} not found in chain_store")
        return chain

    def full_chain_by_trace(self, trace_id: str) -> DecisionChain:
        """
        Return the DecisionChain whose TraceEventNode(s) carry the given trace_id.

        Raises
        ------
        KeyError:
            No chain found for trace_id.
        """
        # Prefer delegating to chain_store if it supports find_by_trace_id
        if hasattr(self._chain_store, "find_by_trace_id"):
            chain = self._chain_store.find_by_trace_id(trace_id)
            if chain is not None:
                return chain
            raise KeyError(f"trace_id={trace_id!r} not found in chain_store")

        # Fallback: scan all chains
        for did in self._chain_store.list_ids():
            chain = self._chain_store.get(did)
            if chain is None:
                continue
            for node in chain.nodes.values():
                if getattr(node, "kind", None) == NodeKind.TRACE_EVENT:
                    if getattr(node, "trace_id", None) == trace_id:
                        return chain

        raise KeyError(f"trace_id={trace_id!r} not found in any chain")

    def list_decision_ids(self) -> list[str]:
        """
        Return all known decision_ids in the chain_store, sorted.
        """
        return sorted(self._chain_store.list_ids())
