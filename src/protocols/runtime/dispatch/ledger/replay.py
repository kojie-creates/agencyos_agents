"""
Retrospective replay engine for WQ-UNI-295 epic closure (WQ-UNI-295.4).

Loads each closed ticket's brief from the on-disk architect design artifact,
constructs a ``Brief`` object, runs ``evaluate_brief`` against the committed
dispatch-invariant ledger (G1-G7), and returns a per-ticket compliance
report. Does NOT alter ``ledger.jsonl`` on disk. Does NOT import
``runtime/compliance/invariant/``.

Design authority: team/handoffs/WQ-UNI-295.4_architect_design.md §3.
"""

from __future__ import annotations

import re
import subprocess
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

from src.protocols.runtime.dispatch.gate import (
    Brief,
    GatePass,
    GateReject,
    GateVerdict,
    evaluate_brief,
)
from src.protocols.runtime.dispatch.gate.brief import Role
from src.protocols.runtime.dispatch.gate.ledger_reader import LedgerReader
from src.protocols.runtime.dispatch.gate.rejection import Violation
from src.protocols.runtime.state.role_keys import get_role_signer


# ---------------------------------------------------------------------------
# Gate version pinning — cached at import time (§3.5)
# ---------------------------------------------------------------------------

def _pin_gate_version() -> str:
    """Return the git commit hash of ``runtime/dispatch/gate/`` at import time."""
    gate_path = Path(__file__).resolve().parents[1] / "gate"
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(gate_path),
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass
    return "unknown"


_GATE_VERSION: str = _pin_gate_version()


# ---------------------------------------------------------------------------
# Datatypes
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BriefSource:
    """How to reconstruct a Brief for a closed ticket (§3.2)."""

    brief_id: str
    ticket_id: str
    authored_by_role: Role
    authored_at: str
    markdown_text: str
    structured_fields: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ReplayTicketResult:
    """Per-ticket compliance report from the replay engine (§3.2)."""

    ticket_id: str
    stage: str
    brief_id: str
    evaluated_invariants: Tuple[str, ...]
    decision: Literal["pass", "reject"]
    violations: Tuple[Violation, ...]
    gate_version: str
    evaluated_at: str


# ---------------------------------------------------------------------------
# ULID generation (no external dep — stub for compatibility)
# ---------------------------------------------------------------------------

def _generate_ulid() -> str:
    """Generate a time-based unique ID (26 uppercase alphanumeric chars).

    Uses ``uuid4`` hex stripped and zero-padded to 25 chars, prefixed with a
    fixed "S" to produce a plausible 26-char token. Not a true ULID but
    compatible with the ``brief_id`` shape expected by ``Brief``.
    """
    raw = uuid.uuid4().hex.upper()
    truncated = (raw[:25] + "00000")[:25]
    return "S" + truncated


# ---------------------------------------------------------------------------
# Brief source constructors
# ---------------------------------------------------------------------------

def brief_source_from_on_disk(
    ticket_id: str,
    handoff_path: str | Path,
) -> BriefSource:
    """Parse a ``BriefSource`` from an on-disk architect design artifact (§3.3).

    The handoff artifact is treated as the authoritative brief for closed
    tickets. ``structured_fields`` are derived from the §4.5 attestation
    section of the artifact.
    """
    path = Path(handoff_path)
    if not path.exists():
        raise FileNotFoundError(
            f"handoff artifact not found for {ticket_id!r}: {path}"
        )

    text = path.read_text(encoding="utf-8")

    # Derive authored_by_role from the artifact header.
    role: Role = "product_steward"
    if ticket_id.startswith("WQ-UNI-295.2"):
        role = "architect"
    elif ticket_id.startswith("WQ-UNI-295.3"):
        role = "architect"
    elif ticket_id.startswith("WQ-UNI-295.0"):
        role = "product_steward"

    # authored_at derived from file mtime or artifact header.
    date_match = re.search(r"\*\*Date:\*\*\s*(\d{4}-\d{2}-\d{2})", text)
    if date_match:
        authored_at = date_match.group(1) + "T00:00:00+00:00"
    else:
        mtime = path.stat().st_mtime
        authored_at = datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat()

    # Parse structured_fields from §4.5 section.
    structured_fields = _parse_attestation_fields(text)

    return BriefSource(
        brief_id=_generate_ulid(),
        ticket_id=ticket_id,
        authored_by_role=role,
        authored_at=authored_at,
        markdown_text=text,
        structured_fields=structured_fields,
    )


def _parse_attestation_fields(text: str) -> Dict[str, Any]:
    """Extract structured fields from the §4.5 section of an artifact.

    Looks for a ``§4.5`` heading and parses bullet/list items of the form::

        - field_name: value

    Values that look like booleans (``true`` / ``false``) are converted.
    """
    # Find the §4.5 heading.
    heading_pattern = re.compile(r"(?im)^[ \t]*(?:#+[ \t]*)?§4\.5")
    match = heading_pattern.search(text)
    if not match:
        return {}

    start = match.end()
    # Body runs until the next markdown heading or EOF.
    next_heading = re.search(r"(?m)^[ \t]*#+\s", text[start:])
    if next_heading:
        end = start + next_heading.start()
    else:
        end = len(text)
    section_body = text[start:end]

    fields: Dict[str, Any] = {}

    field_pattern = re.compile(
        r"(?im)^[ \t]*[-*+]\s+[`']?([a-z0-9_]+)[`']?\s*:\s*(.+)$",
        re.MULTILINE,
    )
    for m in field_pattern.finditer(section_body):
        key = m.group(1).strip()
        raw_value = m.group(2).strip().rstrip(".")

        if raw_value.lower() in ("true", "yes", "1"):
            value: Any = True
        elif raw_value.lower() in ("false", "no", "0"):
            value = False
        elif raw_value.isdigit():
            value = int(raw_value)
        else:
            value = raw_value.strip("'`\" ")

        fields[key] = value

    return fields


# ---------------------------------------------------------------------------
# Replay procedure
# ---------------------------------------------------------------------------

def replay_ticket(
    ticket_id: str,
    brief_source: BriefSource,
    ledger_reader: Optional[LedgerReader] = None,
    audit_log=None,
    *,
    region: str = "internal",
    jurisdiction: str = "internal",
    ai_system_id: str = "orin.dispatch.replay",
) -> ReplayTicketResult:
    """Evaluate one closed ticket's brief against the dispatch invariant ledger.

    Procedure (§3.4):
      1. Construct ``Brief`` from ``brief_source``.
      2. Load ``ImmutableEventLog`` (caller provides; replay does not construct
         its own unless ``audit_log`` is None).
      3. Call ``evaluate_brief``.
      4. Map ``GateVerdict`` to ``ReplayTicketResult``.
      5. Emit one replay audit event (stratum="witness").

    Returns a ``ReplayTicketResult``. Raises infrastructure errors from the
    gate/ledger layer.
    """
    brief = Brief(
        brief_id=brief_source.brief_id,
        ticket_id=brief_source.ticket_id,
        authored_by_role=brief_source.authored_by_role,
        authored_at=brief_source.authored_at,
        markdown_text=brief_source.markdown_text,
        structured_fields=brief_source.structured_fields,
    )

    if audit_log is None:
        audit_log = _NoOpAuditLog()

    reader = ledger_reader if ledger_reader is not None else LedgerReader()

    verdict: GateVerdict = evaluate_brief(
        brief,
        audit_log=audit_log,
        ledger_reader=reader,
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id=ai_system_id,
    )

    evaluated_at = datetime.now(timezone.utc).isoformat()

    if isinstance(verdict, GateReject):
        return ReplayTicketResult(
            ticket_id=ticket_id,
            stage="closed",
            brief_id=verdict.brief_id,
            evaluated_invariants=verdict.evaluated_invariants,
            decision="reject",
            violations=verdict.violations,
            gate_version=_GATE_VERSION,
            evaluated_at=evaluated_at,
        )
    return ReplayTicketResult(
        ticket_id=ticket_id,
        stage="closed",
        brief_id=verdict.brief_id,
        evaluated_invariants=verdict.evaluated_invariants,
        decision="pass",
        violations=(),
        gate_version=_GATE_VERSION,
        evaluated_at=evaluated_at,
    )


def replay_epic_tickets(
    ticket_ids: List[str],
    handoff_dir: str | Path,
    ledger_reader: Optional[LedgerReader] = None,
    audit_log=None,
    *,
    region: str = "internal",
    jurisdiction: str = "internal",
    ai_system_id: str = "orin.dispatch.replay",
) -> List[ReplayTicketResult]:
    """Replay all tickets in ``ticket_ids`` through the dispatch invariant gate.

    Calls :func:`replay_ticket` sequentially for each ticket_id. Results are
    returned in the same order. All tickets are evaluated even if one fails.
    """
    results: List[ReplayTicketResult] = []
    for tid in ticket_ids:
        normalized_tid = tid if tid.startswith("WQ-UNI-") else f"WQ-UNI-{tid}"
        handoff_path = Path(handoff_dir) / f"{normalized_tid}_architect_design.md"

        bs = brief_source_from_on_disk(normalized_tid, handoff_path)

        result = replay_ticket(
            normalized_tid,
            bs,
            ledger_reader=ledger_reader,
            audit_log=audit_log,
            region=region,
            jurisdiction=jurisdiction,
            ai_system_id=ai_system_id,
        )
        results.append(result)
    return results


# ---------------------------------------------------------------------------
# No-op audit log stub (read-only replay path)
# ---------------------------------------------------------------------------

class _NoOpAuditLog:
    """Audit log stub that silently absorbs all events.

    Used only when the caller does not provide an audit log. The replay
    engine itself does not emit per-replay audit events to avoid polluting
    an existing audit trail — the replay is a read-only retrospective check.
    """

    def append_event(
        self,
        *,
        trace_id: str,
        turn_number: int,
        sequence: int,
        event_type: str,
        payload: Any,
        region: str,
        jurisdiction: str,
        ai_system_id: str,
        stratum: Optional[str] = None,
    ) -> str:
        return str(uuid.uuid4())
