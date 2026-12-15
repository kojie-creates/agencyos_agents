"""
Dispatch-stratum Testimony helpers (WQ-UNI-295.3 §6).

Codifies the per-invocation ``dispatch_admission_check`` emission shape
established by WQ-UNI-295.2 §6.2 as a reusable Testimony primitive.

Tetrad mapping (design §6.3):
    Deed      = the Brief being evaluated
    Witness   = the gate evaluator
    Testimony = the payload built by :func:`build_dispatch_admission_testimony`
                and emitted by :func:`emit_dispatch_admission_testimony`
    Arbiter   = :class:`runtime.dispatch.gate.ledger_reader.LedgerReader`
                plus QA / Truth Keeper review

Byte compatibility (design §6.2): the bytes-on-disk shape of
``dispatch_admission_check`` events MUST NOT change. ``schema_version`` is
additive — it joins the payload but does not displace any prior field.

This module does NOT import ``runtime/compliance/invariant/``.
"""

from __future__ import annotations

from typing import Any, Dict, Literal, Sequence

from src.protocols.runtime.dispatch.gate.brief import Brief
from src.protocols.runtime.dispatch.gate.rejection import GateReject, GateVerdict, Violation


# Frozen schema marker. Any shape change requires a new version string and
# a separate ticket. See design §6.1.
SCHEMA_VERSION: str = "dispatch_admission_testimony.v1"


def build_dispatch_admission_testimony(
    *,
    brief_id: str,
    ticket_id: str,
    decision: Literal["pass", "reject"],
    evaluated_invariants: Sequence[str],
    violations: Sequence[Violation],
    evaluated_at: str,  # noqa: ARG001 — reserved by frozen schema; see §6.1
) -> Dict[str, Any]:
    """Return the canonical ``dispatch_admission_check`` payload dict.

    The shape matches WQ-UNI-295.2 §6.2 verbatim. ``schema_version`` is
    additive — consumers that ignore unknown keys remain byte-compatible.
    """
    return {
        "gate_source": "pre_dispatch_evf_gate",
        "brief_id": brief_id,
        "ticket_id": ticket_id,
        "decision": decision,
        "violations": [v.to_dict() for v in violations],
        "evaluated_invariants": list(evaluated_invariants),
        "schema_version": SCHEMA_VERSION,
    }


def emit_dispatch_admission_testimony(
    audit_log,
    *,
    brief: Brief,
    verdict: GateVerdict,
    region: str,
    jurisdiction: str,
    ai_system_id: str,
) -> str:
    """Emit the Testimony for ``verdict`` through ``audit_log``.

    Returns the audit event id. Byte-compatible with the prior inline
    emission in :func:`runtime.dispatch.gate.gate.evaluate_brief`.
    """
    decision: Literal["pass", "reject"] = (
        "reject" if isinstance(verdict, GateReject) else "pass"
    )
    payload = build_dispatch_admission_testimony(
        brief_id=brief.brief_id,
        ticket_id=brief.ticket_id,
        decision=decision,
        evaluated_invariants=verdict.evaluated_invariants,
        violations=verdict.violations,
        evaluated_at=verdict.evaluated_at,
    )
    return audit_log.append_event(
        trace_id=brief.brief_id,
        turn_number=0,
        sequence=0,
        event_type="dispatch_admission_check",
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id=ai_system_id,
        stratum="dispatch",
    )
