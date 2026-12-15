"""continuity.governance_bridge — Sovereignty Stack node 1 ↔ node 6 seam.

REQ-3412-008 / REQ-3426-001. Documentation-only seam declaration per
WQ-UNI-3412 architect design §5.1. This module is intentionally an
interface declaration — executable behavior continues to live in the
existing source modules referenced below. Future executable bridge
behavior, if needed, must come through a separately approved ticket.

Interface name
--------------
``continuity.governance_bridge``

Talks to
--------
- ``runtime/governance/infrastructure/action_memory.py`` (WQ-UNI-3290),
  re-exported here through ``continuity.action_memory``.
- Any governance-rule emitter that produces ``PatternSignature``-eligible
  events.

Data flow direction
-------------------
- Governance → Continuity (write): governed-action outcomes are recorded
  as ``PatternSignature`` observations into action memory via
  ``observe``.
- Continuity → Governance (read): rule-evaluation lookups that need
  historical precedent call ``evaluate_thresholds`` or ``export_memory``
  and receive a ``Sequence[MemoryEntry]`` with ``count`` and
  ``confidence`` fields.

Payload shape (high level)
--------------------------
- Write: ``PatternSignature`` (hashed ``dimension_key``,
  ``rule_pair_key``, ``decision_id``, ``timestamp``).
- Read: ``Sequence[MemoryEntry]`` with ``count`` and ``confidence``
  fields, surfaced via ``evaluate_thresholds`` / ``export_memory``.

Failure semantics
-----------------
- Writes are best-effort append-only — loss tolerated, logged.
- Reads return an empty sequence on lookup miss; never raise.
"""
from __future__ import annotations

# Seam declaration only — no implementation in this module.
