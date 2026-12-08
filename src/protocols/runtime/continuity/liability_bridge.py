"""continuity.liability_bridge — Sovereignty Stack node 4 ↔ node 6 seam (placeholder).

REQ-3412-010 / REQ-3426-003. Documentation-only seam declaration per
WQ-UNI-3412 architect design §5.3. This module is intentionally an
interface declaration — executable behavior continues to live in the
existing source modules referenced below. Future executable bridge
behavior, if needed, must come through a separately approved ticket.

Interface name
--------------
``continuity.liability_bridge`` (placeholder)

Gap statement
-------------
**There is no ``runtime/liability/`` package today** (confirmed by
``Glob runtime/*`` at the time of this design — WQ-UNI-3412 §5.3).
Liability concerns currently live in ``runtime/compliance/incidents/``
(WQ-UNI-3277), with related work across WQ-UNI-3363 / 3366 / 3367 / 3370
still in architect stage per ``docs/sovereignty_stack_maturity.md`` §3.4.

For purposes of this seam, the Liability bridge target is
**``runtime/compliance/incidents/``** with a documented placeholder for
a future ``runtime/liability/`` consolidation package (out of scope here;
maturity doc §6 Tier 2.3 — "Liability package consolidation").

Forward-compat hook
-------------------
When ``runtime/liability/`` is later consolidated, the bridge target
migrates from ``runtime/compliance/incidents/`` to ``runtime/liability/``.
**The bridge interface name (``liability_bridge``) does NOT change.**

Talks to
--------
- ``runtime/compliance/incidents/`` (current target; WQ-UNI-3277).
- Future: ``runtime/liability/`` (when consolidated).

Data flow direction
-------------------
- Liability → Continuity (write): incident records become consequence-side
  precedent.
- Continuity → Liability (read): the replay / counterfactual surface
  (WQ-UNI-3363) queries incident records for causation chains.

Payload shape (high level)
--------------------------
- Write: ``ExecutedAgainstPolicyIncident`` (the 20 R-field record per the
  WQ-UNI-3277 design). Construction is via the dataclass constructor;
  state transitions go through ``transition`` / ``can_transition``.
- Read: ``Sequence[ExecutedAgainstPolicyIncident]``.

Failure semantics
-----------------
- Writes are **persistence-critical** — incident records are evidence and
  MUST NOT silently drop. Raise on persistence failure.
- Reads return an empty sequence on miss.
"""
from __future__ import annotations

# Seam declaration only — no implementation in this module.
