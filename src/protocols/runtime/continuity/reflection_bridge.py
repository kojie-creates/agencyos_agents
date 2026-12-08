"""continuity.reflection_bridge — Sovereignty Stack node 7 ↔ node 6 seam.

REQ-3412-009 / REQ-3426-002. Documentation-only seam declaration per
WQ-UNI-3412 architect design §5.2. This module is intentionally an
interface declaration — executable behavior continues to live in the
existing source modules referenced below. Future executable bridge
behavior, if needed, must come through a separately approved ticket.

Interface name
--------------
``continuity.reflection_bridge``

Talks to
--------
- ``runtime/reflect/api.py`` (agent registry facade)
- ``runtime/governance/reflection_gate.py`` (the reflection gate).

WQ-UNI-3410 added the ``ReflectionVerdict.DRIFTED_UNRELIABLE`` verdict.
This seam must accept BOTH ``ReflectionVerdict.DRIFTED`` and
``ReflectionVerdict.DRIFTED_UNRELIABLE`` as triggers.

Data flow direction
-------------------
- Reflection → Continuity (write only):
  - On ``DRIFTED``: ``submit_observation()`` is invoked to bootstrap a
    learning-lifecycle proposal. The call returns
    ``tuple[LearningProposal, LearningReceipt]``.
  - On ``DRIFTED_UNRELIABLE``: a ``PatternSignature`` is recorded with
    an annotation ``note="monitor_status={status}"`` so downstream
    consumers can distinguish drift-with-trustworthy-monitor from
    drift-with-untrustworthy-monitor.

Payload shape (high level)
--------------------------
- ``LearningProposal`` carries proposal state; ``LearningReceipt``
  records the per-transition audit row.
- ``PatternSignature`` carries the DRIFTED_UNRELIABLE annotation note.

Failure semantics
-----------------
- Writes are fire-and-forget from the reflection gate's perspective. The
  gate must NOT block on continuity-layer persistence failure.
- Errors are logged + surfaced via existing reflection observability
  hooks. The gate verdict is NOT retroactively changed.

Existing modules to call
------------------------
- ``runtime/governance/resilience/learning_lifecycle.py`` (re-exported
  through ``continuity.learning``).
- ``runtime/governance/infrastructure/action_memory.py`` (re-exported
  through ``continuity.action_memory``).

The reflection-gate-to-continuity arrow is the canonical Memory →
Governance return path identified in sovereignty-stack framework
Appendix C.
"""
from __future__ import annotations

# Seam declaration only — no implementation in this module.
