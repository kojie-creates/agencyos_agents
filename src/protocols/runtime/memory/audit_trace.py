"""
WQ-094 — Audit Trace Store (write path)
WQ-099 — VerifierAgent output write path

context authority: context/schemas/memory_separation_contract.md
                     context/schemas/verification_engine_interface.md

Append-only write path for audit_event records.
- Separate from context_memory (memory_events.jsonl) — no shared structures.
- Write-once on all turns (admitted and rejected).
- Read-only after write — no mutation, no deletion.
- non_influential is a literal true constant — not configurable.
- Must not be read by memory_access.py or any retrieval path.

Schema (audit_event):
  what:             string        — observable event
  when:             ISO8601       — timestamp
  why:              string        — significance
  who:              string[]      — agents present
  where:            string        — system area
  how:              string        — execution path
  admissible:       bool          — true if turn passed admissibility gate
  non_influential:  true          — always literal true; structural guarantee
  rejection_reason: string | null — gate failure reason if admissible=false; null otherwise
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Audit trace file — separate from memory_events.jsonl (WQ-094 §5)
_AUDIT_FILE: Path = (
    Path(os.environ["INNERLIGHT_ROOT"])
    / "runtime_state"
    / "memory"
    / "audit_trace.jsonl"
    if "INNERLIGHT_ROOT" in os.environ
    else Path(__file__).resolve().parents[2]
    / "runtime_state"
    / "memory"
    / "audit_trace.jsonl"
)

# Required audit_event fields (WQ-094 §2)
_REQUIRED_FIELDS: tuple[str, ...] = (
    "what",
    "when",
    "why",
    "who",
    "where",
    "how",
    "admissible",
    "non_influential",
    "rejection_reason",
)

# In-memory append-only sequence — never mutated after append
_audit_store: list[dict[str, Any]] = []


class AuditTraceError(RuntimeError):
    """Raised when audit_trace write path is violated."""


def _validate_audit_event(event: dict[str, Any]) -> None:
    """Validate audit_event schema. Hard-fails on violation."""
    missing = [f for f in _REQUIRED_FIELDS if f not in event]
    if missing:
        raise AuditTraceError(f"audit_event missing required fields: {missing}")
    if event.get("non_influential") is not True:
        raise AuditTraceError(
            "audit_event.non_influential must be literal true — "
            "not configurable, not derived (WQ-094 §2)"
        )
    if not isinstance(event.get("admissible"), bool):
        raise AuditTraceError(
            f"audit_event.admissible must be bool, got {type(event.get('admissible'))}"
        )
    if event["admissible"] is False and event.get("rejection_reason") is None:
        raise AuditTraceError(
            "audit_event.rejection_reason must be non-null when admissible=false"
        )
    if event["admissible"] is True and event.get("rejection_reason") is not None:
        raise AuditTraceError(
            "audit_event.rejection_reason must be null when admissible=true"
        )


def append_audit_event(
    *,
    what: str,
    when: str | None = None,
    why: str,
    who: list[str],
    where: str,
    how: str,
    admissible: bool,
    rejection_reason: str | None,
) -> dict[str, Any]:
    """
    Append an audit_event to the audit_trace store.

    Write-once — no overwrite path exists.
    non_influential is always set to literal True.
    Returns the written event dict.

    Raises AuditTraceError on schema violation.
    """
    event: dict[str, Any] = {
        "what": what,
        "when": when or datetime.now(timezone.utc).isoformat(),
        "why": why,
        "who": who,
        "where": where,
        "how": how,
        "admissible": admissible,
        "non_influential": True,  # literal constant — WQ-094 §2
        "rejection_reason": rejection_reason,
    }

    _validate_audit_event(event)

    # In-memory append — no mutation path
    _audit_store.append(event)

    # Persistent append — open in "a" mode; no seek, no truncate, no overwrite
    _AUDIT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with _AUDIT_FILE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, ensure_ascii=False) + "\n")

    return event


def append_verifier_output(
    *,
    session_id: str,
    turn_id: str,
    verdict_ok: bool,
    verdict_status: str,
    verdict_reason: str,
    verdict_checks: dict[str, Any],
    blocked_stage: str,
    admissible: bool,
    rejection_reason: str | None = None,
) -> dict[str, Any]:
    """
    Write VerifierAgent output to audit_trace (WQ-099 observability requirement).

    Wraps append_audit_event with verifier-specific field mapping.
    Append-only — no overwrite path.
    """
    return append_audit_event(
        what=f"verifier_verdict:{verdict_status}",
        why=f"verification {'passed' if verdict_ok else 'blocked'}: {verdict_reason or 'ok'}",
        who=["VerifierAgent"],
        where="verifier_layer",
        how=f"VerifierAgent.verify() → status={verdict_status} checks={list(verdict_checks.keys())}",
        admissible=admissible,
        rejection_reason=rejection_reason,
    )


def count() -> int:
    """Return the number of audit events written this session."""
    return len(_audit_store)


def session_events() -> list[dict[str, Any]]:
    """
    Return a copy of this session's audit events.
    Read-only — callers must not mutate the returned list or its contents.
    Must not be used in any retrieval path that influences system behavior.
    """
    return list(_audit_store)
