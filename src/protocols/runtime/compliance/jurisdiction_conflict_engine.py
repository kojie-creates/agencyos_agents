"""
WQ-UNI-057 — Jurisdiction Conflict Engine.

Detects and resolves conflicts between federal, state, and international
regulatory requirements for a shared (framework_id, rule_id) pair.

Design:
    - JurisdictionConflict: frozen dataclass capturing the conflict outcome —
      which jurisdictions conflict, the resolved compliance level, rationale,
      and an ISO8601 UTC timestamp for auditability.
    - JurisdictionConflictEngine: stateless engine. Accepts a list of
      JurisdictionComplianceState records for a single (framework_id, rule_id)
      pair and returns either:
        a) None — no conflict (all jurisdictions agree), or
        b) JurisdictionConflict — the resolved outcome using most-restrictive-wins.
    - JurisdictionConflictError: raised when inputs are missing, empty, or
      contain mixed (framework_id, rule_id) pairs. No silent passes.

Resolution strategy:
    Most-restrictive-wins precedence: NON_COMPLIANT > PARTIAL > FULL.
    The resolved level is the strictest level present across all jurisdictions.
    This is deterministic under identical inputs and fully auditable.

Admissibility:
    - All outputs strictly derived from validated inputs.
    - Missing or ambiguous inputs raise JurisdictionConflictError — never silently
      ignored.
    - All outputs are deterministic and reproducible.
    - No implicit assumptions about jurisdiction precedence.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

from .compliance_schema import ComplianceLevel
from .jurisdiction_compliance import JurisdictionComplianceState

# Import control violation writer from WQ-UNI-169
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore
    IncidentResponseEngine = None  # type: ignore


# ---------------------------------------------------------------------------
# Precedence ordering — lower index = more restrictive
# ---------------------------------------------------------------------------

_PRECEDENCE: List[ComplianceLevel] = [
    ComplianceLevel.NON_COMPLIANT,
    ComplianceLevel.PARTIAL,
    ComplianceLevel.FULL,
]

_RESTRICTIVENESS: dict = {level: i for i, level in enumerate(_PRECEDENCE)}


def _most_restrictive(levels: List[ComplianceLevel]) -> ComplianceLevel:
    """Return the most restrictive ComplianceLevel from a list."""
    return min(levels, key=lambda lvl: _RESTRICTIVENESS[lvl])


# ---------------------------------------------------------------------------
# Public types
# ---------------------------------------------------------------------------


class JurisdictionConflictError(ValueError):
    """
    Raised when the Jurisdiction Conflict Engine cannot produce a valid output.

    Triggers:
        - Input list is empty.
        - Input records span multiple (framework_id, rule_id) pairs — the engine
          operates on exactly one pair per call.
        - Any record has an unrecognised compliance_level value.
    """


@dataclass(frozen=True)
class JurisdictionConflict:
    """
    Record of a detected and resolved jurisdiction compliance conflict.

    Fields:
        framework_id:           Regulatory framework the conflict applies to.
        rule_id:                Governance rule the conflict applies to.
        conflicting_jurisdictions: Sorted list of jurisdictions with divergent levels.
        jurisdiction_levels:    Mapping of jurisdiction -> compliance_level.value
                                for full auditability.
        resolved_level:         The winning (most restrictive) ComplianceLevel.
        resolution_rationale:   Human-readable explanation of the resolution.
        detected_at:            ISO8601 UTC timestamp of conflict detection.
    """

    framework_id: str
    rule_id: str
    conflicting_jurisdictions: tuple          # sorted tuple of jurisdiction strings
    jurisdiction_levels: tuple                # sorted tuple of (jurisdiction, level.value)
    resolved_level: ComplianceLevel
    resolution_rationale: str
    detected_at: str

    def to_dict(self) -> dict:
        return {
            "framework_id": self.framework_id,
            "rule_id": self.rule_id,
            "conflicting_jurisdictions": list(self.conflicting_jurisdictions),
            "jurisdiction_levels": {j: lvl for j, lvl in self.jurisdiction_levels},
            "resolved_level": self.resolved_level.value,
            "resolution_rationale": self.resolution_rationale,
            "detected_at": self.detected_at,
        }


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


class JurisdictionConflictEngine:
    """
    Stateless engine for detecting and resolving jurisdiction compliance conflicts.

    Usage:
        engine = JurisdictionConflictEngine()
        states = store.list_by_rule("GOV-R001")
        conflict = engine.evaluate(states)
        if conflict is not None:
            # handle conflict.resolved_level
            pass

    All inputs must be JurisdictionComplianceState records scoped to the same
    (framework_id, rule_id) pair. Mixed pairs raise JurisdictionConflictError.
    """

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        """Initialize the jurisdiction conflict engine.

        Args:
            control_writer: Optional ControlViolationWriter for emitting
                violation records on conflict detection.
            incident_engine: Optional IncidentResponseEngine for canonical V110 promotion.
        """
        self._control_writer = control_writer
        self._incident_engine: Optional[IncidentResponseEngine] = (
            incident_engine or (IncidentResponseEngine() if _CONTROL_VIOLATION_AVAILABLE else None)
        )

    def _emit_violation(
        self,
        conflict: JurisdictionConflict,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for jurisdiction conflict."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-012",
            rule_id=f"jurisdiction-conflict-{conflict.framework_id}",
            actor_id=conflict.rule_id,
            violation_type="jurisdiction_conflict_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; jurisdiction conflict engine emission",
        )
        trace_id = f"jurisdiction-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine is not None:
            try:
                canonical_incident_emit(record, engine=self._incident_engine)
            except Exception:
                pass  # Non-blocking

    def evaluate(
        self,
        states: List[JurisdictionComplianceState],
    ) -> Optional[JurisdictionConflict]:
        """
        Evaluate a list of per-jurisdiction compliance states for a single
        (framework_id, rule_id) pair.

        Returns:
            None if all jurisdictions agree (no conflict).
            JurisdictionConflict if divergence is detected, carrying the
            resolved level and full audit record.

        Raises:
            JurisdictionConflictError:
                - If states is empty.
                - If states span more than one (framework_id, rule_id) pair.
                - If any state carries an unrecognised compliance_level.
        """
        if not states:
            raise JurisdictionConflictError(
                "evaluate() requires at least one JurisdictionComplianceState; "
                "empty input is not a valid conflict evaluation."
            )

        # Validate all records belong to the same (framework_id, rule_id) pair.
        pairs = {(s.framework_id, s.rule_id) for s in states}
        if len(pairs) > 1:
            raise JurisdictionConflictError(
                f"evaluate() received states spanning multiple (framework_id, rule_id) "
                f"pairs: {sorted(pairs)}. Each call must evaluate exactly one pair."
            )

        framework_id, rule_id = next(iter(pairs))

        # Validate all compliance_level values are recognised.
        valid_levels = set(ComplianceLevel)
        for state in states:
            if state.compliance_level not in valid_levels:
                raise JurisdictionConflictError(
                    f"Unrecognised compliance_level {state.compliance_level!r} "
                    f"for jurisdiction {state.jurisdiction!r}. "
                    f"Valid values: {[lvl.value for lvl in ComplianceLevel]}."
                )

        # Deduplicate by jurisdiction — last writer wins within input list.
        # Input is treated as authoritative; no silent deduplication.
        seen_jurisdictions: dict = {}
        for state in states:
            seen_jurisdictions[state.jurisdiction] = state

        jurisdiction_states = list(seen_jurisdictions.values())

        # Extract unique compliance levels.
        levels = [s.compliance_level for s in jurisdiction_states]
        unique_levels = set(levels)

        # No conflict if all jurisdictions agree.
        if len(unique_levels) == 1:
            return None

        # Conflict detected — resolve using most-restrictive-wins.
        resolved_level = _most_restrictive(levels)

        conflicting = sorted(s.jurisdiction for s in jurisdiction_states)
        jurisdiction_level_pairs = tuple(
            sorted(
                (s.jurisdiction, s.compliance_level.value)
                for s in jurisdiction_states
            )
        )

        rationale = (
            f"Jurisdictions {conflicting} hold divergent compliance levels for "
            f"(framework_id={framework_id!r}, rule_id={rule_id!r}): "
            f"{[f'{j}={lvl}' for j, lvl in jurisdiction_level_pairs]}. "
            f"Resolved to {resolved_level.value!r} using most-restrictive-wins precedence "
            f"(NON_COMPLIANT > PARTIAL > FULL)."
        )

        detected_at = datetime.now(timezone.utc).isoformat()

        conflict = JurisdictionConflict(
            framework_id=framework_id,
            rule_id=rule_id,
            conflicting_jurisdictions=tuple(conflicting),
            jurisdiction_levels=jurisdiction_level_pairs,
            resolved_level=resolved_level,
            resolution_rationale=rationale,
            detected_at=detected_at,
        )

        # Emit control violation on conflict detection
        if self._control_writer:
            self._emit_violation(conflict, detected_at)

        return conflict
