"""
CI Gates — WQ-UNI-239 (GAP-207-2 CI gate foundation).

Directory for governance admission CI gates. ActorIdGate is the first gate.

Architect design: team/handoffs/WQ-UNI-239_architect_design.md
"""

from __future__ import annotations

from src.protocols.runtime.compliance.invariant.ci_gates.actor_id_gate import ActorIdGate

__all__ = ["ActorIdGate"]