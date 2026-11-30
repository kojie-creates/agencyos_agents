"""Pre-closure validator for Notion ticket transitions to status=closed.

Authority: context/agents/execution_flow.md — closure is the final stage of
Product Steward → Architect → Engineering → QA Tester → Runtime Truth Keeper
→ Product Steward. Only Product Steward records closure, and only after a
Runtime Truth Keeper verdict has been produced.

This module is advisory. It does not perform Notion writes. Callers obtain a
ClosureDecision and decide whether to proceed.

The Runtime Truth Keeper verdict arrives in the DB in two patterns — either
embedded in the page body or stored in the `notes` property. The gate accepts
whichever source the caller passes in as `truth_keeper_verdict`; source
selection is the caller's responsibility.

Deployment mode is controlled by the ORIN_NOTION_CLOSURE_GATE environment
variable:

    enforce  — decision.allowed reflects the rule; violations block (default)
    report   — decision.allowed is always True; violations are surfaced in
               decision.reasons for logging
    off      — decision.allowed is always True; no reasons recorded

Default flipped from "report" to "enforce" on 2026-04-16 after Instance C
announced backfill / normalization pass 1 complete. "report" remains
available for ad-hoc telemetry runs.

# Mirror team/notion_full_governance.json is drift-prone (CSV-export
# corruption confirmed 2026-04-16). Route via live Notion. See
# knowledge/docs/reports/notion-mirror-corruption-2026-04-16.md.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Literal

Mode = Literal["enforce", "report", "off"]

ENV_VAR = "ORIN_NOTION_CLOSURE_GATE"
DEFAULT_MODE: Mode = "enforce"
_VALID_MODES: tuple[Mode, ...] = ("enforce", "report", "off")


@dataclass(frozen=True)
class ClosureDecision:
    allowed: bool
    mode: Mode
    reasons: tuple[str, ...] = field(default_factory=tuple)


def _resolve_mode() -> Mode:
    raw = os.environ.get(ENV_VAR, DEFAULT_MODE).strip().lower()
    if raw in _VALID_MODES:
        return raw  # type: ignore[return-value]
    return DEFAULT_MODE


def validate_closure(
    ticket: dict,
    truth_keeper_verdict: str | None,
    *,
    mode: Mode | None = None,
) -> ClosureDecision:
    """Evaluate whether a ticket may transition to status=closed.

    Rule: closure is permitted only when both
      (a) ticket.primary_owner == "Product Steward"
      (b) truth_keeper_verdict is a non-empty, non-whitespace string
    """

    resolved_mode: Mode = mode if mode in _VALID_MODES else _resolve_mode()

    reasons: list[str] = []

    owner = (ticket.get("primary_owner") or "").strip()
    if owner != "Product Steward":
        reasons.append(
            f"primary_owner is {owner!r}; closure requires 'Product Steward'"
        )

    verdict = (truth_keeper_verdict or "").strip()
    if not verdict:
        reasons.append("Runtime Truth Keeper verdict is missing or empty")

    rule_passed = not reasons

    if resolved_mode == "off":
        return ClosureDecision(allowed=True, mode=resolved_mode, reasons=())
    if resolved_mode == "report":
        return ClosureDecision(
            allowed=True, mode=resolved_mode, reasons=tuple(reasons)
        )
    return ClosureDecision(
        allowed=rule_passed, mode=resolved_mode, reasons=tuple(reasons)
    )
