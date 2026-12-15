"""
ControlViolationWriter — append-only UCL control violation event writer (WQ-UNI-073).

Responsibilities:
  - Accept a ControlViolationRecord and write it as a ``ucl_control_violation``
    event to the ImmutableEventLog.
  - Carry no enforcement logic; this module is purely a persistence adapter.

Design decisions:
- ImmutableEventLog is constructor-injected.  The writer holds no log path and
  creates no log file itself.  This preserves testability and allows the same
  log instance to receive events from multiple subsystems.
- The event_type constant UCL_CONTROL_VIOLATION is imported from
  runtime.diagnostics.causal_trace (registered by WQ-UNI-072).  The string is
  never hardcoded here so that the single registration remains authoritative.
- trace_id, turn_number, and sequence are required by ImmutableEventLog's
  append_event() API.  Callers must supply a causal trace context; the writer
  does not fabricate trace identity.
- Write failure propagates as an exception — no silent failure paths are
  permitted per the WQ-UNI-073 success criteria.
- The payload mirrors ControlViolationRecord fields verbatim plus the source
  module for downstream filtering.

Pattern reference: runtime/sod/violation_log.py (SoDViolationWriter).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from src.protocols.runtime.admissibility.construction_gates import UNCONSTRUCTABLE_UNOWNED_VIOLATION
from src.protocols.runtime.admissibility.speculative_language import SPECULATIVE_PATTERNS as _SPECULATIVE_PATTERNS
from src.protocols.runtime.compliance.audit_markers import AuditedWriter
from src.protocols.runtime.diagnostics.causal_trace import UCL_CONTROL_VIOLATION

if TYPE_CHECKING:
    # Imported for type hints only to avoid circular imports at runtime.
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


def _is_speculative(value: str) -> bool:
    """Return True if value contains speculative language patterns."""
    if not value:
        return True
    lower = value.lower()
    return any(pattern in lower for pattern in _SPECULATIVE_PATTERNS)


def _resolve_role(role_name: str) -> bool:
    """
    Return True iff role_name is one of the roles defined in
    role_descriptions.md. Case-insensitive match on the role header.
    Loads the file once at module import.
    """
    if not _ROLE_CACHE:
        _load_role_descriptions()
    return role_name.lower().strip() in _ROLE_CACHE


_ROLE_CACHE: set[str] = set()


def _load_role_descriptions() -> None:
    """Load role names from role_descriptions.md into _ROLE_CACHE."""
    global _ROLE_CACHE
    from pathlib import Path
    path = Path(__file__).resolve().parents[2] / "knowledge" / "wiki" / "raw" / "role_descriptions.md"
    try:
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        # Extract role headers: "## Role Name" format
        import re
        headers = re.findall(r"^##\s+(.+)$", content, re.MULTILINE)
        for header in headers:
            # Normalize: lowercase, strip, replace underscores with spaces
            normalized = header.strip().lower().replace("_", " ")
            _ROLE_CACHE.add(normalized)
    except FileNotFoundError:
        # If file not found, cache remains empty — all roles will fail resolution
        pass


@dataclass(frozen=True)
class ControlViolationRecord:
    """
    Immutable record of a detected UCL control violation.

    Fields:
      control_id         — identifier of the UCL control that was violated
                           (e.g. "ucl_ctrl_004")
      rule_id            — identifier of the rule that triggered detection
      actor_id           — unique identifier of the actor who triggered the
                           violation
      violation_type     — short label describing the category of violation
                           (e.g. "prohibited_action", "threshold_breach")
      detected_at        — ISO 8601 UTC timestamp of detection
      blocked            — True if the action was denied; False if the violation
                           was recorded for audit only (observation mode)
      consequence_owner  — role that owns the downstream effect of this violation
                           (remediation, containment, disclosure, rollback decisions)
      accountable_role   — role that holds policy authority over the violated control
      ownership_basis    — non-speculative grounding string for ownership assignment
    """

    control_id: str
    rule_id: str
    actor_id: str
    violation_type: str
    detected_at: str
    blocked: bool
    consequence_owner: str
    accountable_role: str
    ownership_basis: str

    def __post_init__(self) -> None:
        """
        Validate consequence ownership invariant at construction time.

        Per consequence_ownership_contract.md §4:
        - Empty/null/unresolvable consequence_owner → UNCONSTRUCTABLE_UNOWNED_VIOLATION
        - Empty/null/unresolvable accountable_role → UNCONSTRUCTABLE_UNOWNED_VIOLATION
        - Empty/speculative ownership_basis → UNCONSTRUCTABLE_UNOWNED_VIOLATION
        """
        errors: list[str] = []
        missing_fields: list[str] = []

        # Validate consequence_owner
        if not self.consequence_owner or not self.consequence_owner.strip():
            missing_fields.append("consequence_owner")
        elif not _resolve_role(self.consequence_owner):
            errors.append(f"consequence_owner '{self.consequence_owner}' is not a resolvable role")

        # Validate accountable_role
        if not self.accountable_role or not self.accountable_role.strip():
            missing_fields.append("accountable_role")
        elif not _resolve_role(self.accountable_role):
            errors.append(f"accountable_role '{self.accountable_role}' is not a resolvable role")

        # Validate ownership_basis
        if not self.ownership_basis or not self.ownership_basis.strip():
            missing_fields.append("ownership_basis")
        elif _is_speculative(self.ownership_basis):
            errors.append(f"ownership_basis contains speculative language: '{self.ownership_basis}'")

        # Raise construction failure
        if missing_fields or errors:
            detail = "; ".join(errors) if errors else "null/empty fields"
            raise ValueError(
                f"{UNCONSTRUCTABLE_UNOWNED_VIOLATION}: "
                f"control_id={self.control_id}, rule_id={self.rule_id}, "
                f"missing_fields={missing_fields}, detail={detail}"
            )


class ControlViolationWriter(AuditedWriter):
    """
    Writes UCL control violation events to an ImmutableEventLog.

    Constructor args:
      event_log — a fully constructed ImmutableEventLog instance.  The writer
                  holds a reference but does not own the log lifecycle.

    Usage::

        writer = ControlViolationWriter(event_log=log)
        event_id = writer.write(
            violation=record,
            trace_id="trace_abc123",
            turn_number=4,
            sequence=1,
        )

    The resulting EventRecord written to the log will have::

        event_type = "ucl_control_violation"
        payload    = {
            "control_id":     ...,
            "rule_id":        ...,
            "actor_id":       ...,
            "violation_type": ...,
            "detected_at":    ...,
            "blocked":        ...,
            "source":         "runtime.compliance",
        }

    Write failure propagates as an exception (ImmutableLogError or OSError).
    No silent failure paths exist.
    """

    EVENT_TYPE = UCL_CONTROL_VIOLATION
    REQUIRED_EVENT_TYPE = UCL_CONTROL_VIOLATION

    def __init__(self, event_log: "ImmutableEventLog") -> None:
        super().__init__(event_log)

    def write(
        self,
        violation: ControlViolationRecord,
        trace_id: str,
        turn_number: int,
        sequence: int,
    ) -> str:
        """
        Append a ucl_control_violation event to the ImmutableEventLog.

        Args:
          violation    — the ControlViolationRecord produced by the detection layer
          trace_id     — causal trace identifier from the enclosing operation
          turn_number  — turn number from the enclosing causal trace context
          sequence     — sequence number within the trace for this event

        Returns:
          The event_id assigned by ImmutableEventLog.

        Raises:
          ImmutableLogError — if the event_id is a duplicate or write fails.
          OSError           — if the underlying file write fails and no fallback
                              is configured.
        """
        payload = {
            "control_id": violation.control_id,
            "rule_id": violation.rule_id,
            "actor_id": violation.actor_id,
            "violation_type": violation.violation_type,
            "detected_at": violation.detected_at,
            "blocked": violation.blocked,
            "consequence_owner": violation.consequence_owner,
            "accountable_role": violation.accountable_role,
            "ownership_basis": violation.ownership_basis,
            "source": "runtime.compliance",
        }
        return self._emit(
            payload=payload,
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
        )


# ---------------------------------------------------------------------------
# WQ-UNI-3154 — Canonical V110 incident promotion (one-way map)
# ---------------------------------------------------------------------------

def canonical_incident_emit(
    violation: ControlViolationRecord,
    *,
    engine,
):
    """
    Promote a ControlViolationRecord into a canonical WQ-UNI-110 IncidentRecord.

    Authoritative architecture:
      knowledge/docs/architecture/incident_pipeline_canonical_2026-05-02.md

    Per WQ-UNI-3154, every ControlViolationRecord creation MUST also produce a
    canonical V110 IncidentRecord so downstream HITRUST/NIS2 phase, evidence,
    and ucl_014_binding tracking is preserved. This helper is the one-way
    promote path.

    Args:
        violation: a constructed ControlViolationRecord.
        engine:    an IncidentResponseEngine instance (injected; the writer
                   does not own engine lifecycle).

    Returns:
        The canonical IncidentRecord (V110) returned by engine.detect().
    """
    if engine is None:
        return None

    # Local imports to avoid heavy load at module import time and prevent
    # circular imports between compliance.control_violation_writer and
    # compliance.incident_response.engine.
    from src.protocols.runtime.compliance.incident_response.schema import (
        DetectionInput,
        IncidentSource,
    )

    detection_input = DetectionInput(
        input_id=f"cv-promote-{violation.control_id}-{violation.detected_at}",
        source=IncidentSource.WQ_UNI_007_UCL,
        source_alert_id=violation.rule_id,
        detected_at=violation.detected_at,
        surface_id=None,
        control_id=violation.control_id,
        description=(
            f"{violation.violation_type} on {violation.control_id} "
            f"by {violation.actor_id}"
        ),
        raw_payload={
            "control_id": violation.control_id,
            "rule_id": violation.rule_id,
            "actor_id": violation.actor_id,
            "violation_type": violation.violation_type,
            "blocked": violation.blocked,
            "consequence_owner": violation.consequence_owner,
            "accountable_role": violation.accountable_role,
            "ownership_basis": violation.ownership_basis,
        },
    )

    return engine.detect(
        title=f"Control violation: {violation.control_id}",
        description=(
            f"{violation.violation_type} on {violation.control_id} "
            f"by {violation.actor_id}"
        ),
        detection_inputs=[detection_input],
        assigned_responder=violation.accountable_role,
        sec_reg_sci_flag=False,
        escalation_level=1 if violation.blocked else 0,
    )
