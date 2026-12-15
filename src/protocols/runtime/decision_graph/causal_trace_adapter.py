"""
Decision Continuity Graph — CausalTraceLogAdapter — WQ-264.

Thin adapter wrapping the module-level get_trace_events() function from
runtime.state.causal_trace_log so that DecisionGraphBuilder can consume it
via the standard event_log interface:

    event_log.get_trace_events(trace_id: str) -> list[CausalTraceRecord]
"""

from __future__ import annotations

from typing import Any


class CausalTraceLogAdapter:
    """
    Wraps runtime.state.causal_trace_log.get_trace_events for injection
    into DecisionGraphBuilder.
    """

    def get_trace_events(self, trace_id: str) -> list[Any]:
        from src.protocols.runtime.state.causal_trace_log import get_trace_events
        return get_trace_events(trace_id=trace_id)
