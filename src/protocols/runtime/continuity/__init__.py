"""runtime.continuity — Sovereignty Stack node 6 (Memory / Continuity Layer).

This package is the institutional-continuity facade that binds the scattered
Memory-node fragments (action memory, learning lifecycle, cross-layer
precedent, executed-against-policy incidents) into a single named surface.

Name disambiguation
-------------------
``runtime/memory/`` already exists and is the **InnerLight working-memory
event store** (memory_event append-only log; WQ-UNI-189/190/203 era). It is
an operational AI working-memory store, not the sovereignty-stack node-6
concept. Co-locating this package under ``runtime/memory/`` would silently
shadow that module and conflate two unrelated concepts under one import
path. The chosen name ``runtime/continuity/`` matches the Appendix B
vocabulary ("continuity layer") and is consistent with sibling single-word
concept packages (``governance/``, ``reflect/``, ``witness/``,
``boundary/``).

See
---
- team/handoffs/WQ-UNI-3412_architect_design.md (package name decision §1)
- knowledge/wiki/wiki/concepts/sovereignty_stack_framework.md (Appendix B)
- docs/sovereignty_stack_maturity.md (§3.6, §5.1, §6)

MVP scope (WQ-UNI-3412 skeleton)
--------------------------------
Re-exports of already-shipped Memory-node code only:
- ``continuity.action_memory``  — re-export of governance/infrastructure/action_memory.py (WQ-UNI-3290)
- ``continuity.learning``       — re-export of governance/resilience/learning_lifecycle.py (WQ-UNI-3295)
- ``continuity.precedent``      — re-export of cross_layer/envelope.py (WQ-UNI-3274)
- ``continuity.consequence``    — re-export of compliance/incidents/ (WQ-UNI-3277)
- ``continuity.audit``          — re-export of monitor/ + system_integrity_assurance (WQ-UNI-3423)

Three docstring-only seam declarations:
- ``continuity.governance_bridge``  — node 1 seam
- ``continuity.reflection_bridge``  — node 7 seam (DRIFTED + DRIFTED_UNRELIABLE)
- ``continuity.liability_bridge``   — node 4 seam (placeholder; gap documented)

Deferred sub-packages (drift, correction, expiry, provenance, audit,
uncertainty, replay, risk) are intentionally NOT emitted in this skeleton
per the engineering-dispatch ``no placeholders`` default; they land with
their per-family engineering tickets (WQ-UNI-3418..3425).
"""
from __future__ import annotations

from src.protocols.runtime.continuity import (  # noqa: F401  (subpackage re-export surface)
    action_memory,
    audit,
    consequence,
    correction,
    drift,
    expiry,
    governance_bridge,
    learning,
    liability_bridge,
    precedent,
    provenance,
    reflection_bridge,
    risk,
    uncertainty,
)

__all__ = [
    "action_memory",
    "audit",
    "consequence",
    "correction",
    "drift",
    "expiry",
    "governance_bridge",
    "learning",
    "liability_bridge",
    "precedent",
    "provenance",
    "reflection_bridge",
    "risk",
    "uncertainty",
]
