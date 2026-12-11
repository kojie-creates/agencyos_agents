"""
WQ-UNI-335 — Article 12 Transparency Engine.

Provides the operator-facing query surface for Art. 12 transparency obligations:
  - create_transparency_record(): given a trace_id, produce a DecisionTransparencyRecord.
  - verify_audit_trail_completeness(): scan governance decisions, produce AuditTrailCompletenessReport.
  - get_transparency_record(): retrieve by trace_id or decision_id.

Integration:
  - Reads GovernanceDecisionRecord from event_log (event_type="governance_decision").
  - Reads causal trace events from event_log (filtered by trace_id).
  - Reuses PRISM ExplanationGenerator for explanation surface.
  - Stores produced DecisionTransparencyRecord in DecisionTransparencyStore.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

# Import control violation writer from WQ-UNI-169
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore

from .art12_transparency_schema import (
    AuditTrailCompletenessReport,
    AuditTrailGapRecord,
    DecisionTransparencyRecord,
)
from .art12_transparency_store import DecisionTransparencyStore


class Art12TransparencyEngine:
    """
    Engine for EU AI Act Article 12 transparency obligations.

    Responsibilities:
      - create_transparency_record(): Given a trace_id, fetch the GovernanceDecisionRecord,
        causal trace events, authoritative artifact URI, and PRISM explanation, then
        produce a DecisionTransparencyRecord stored in the transparency store.
      - verify_audit_trail_completeness(): Scan governance decision events in the event log,
        verify corresponding trace exists, verify PRISM explanation exists, report gaps.
      - get_transparency_record(): Retrieve a DecisionTransparencyRecord by trace_id or decision_id.

    Thread-safe. All state held in instance; transparency store is in-memory.
    GovernanceDecisionRecord schema is NOT redefined — read from event_log as dict.
    """

    def __init__(
        self,
        event_log,  # ImmutableEventLog — type deferred to avoid circular import
        transparency_store: Optional[DecisionTransparencyStore] = None,
        explanation_generator=None,  # ExplanationGenerator — type deferred
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        """
        Initialize the Art12TransparencyEngine.

        Args:
            event_log: ImmutableEventLog instance for reading governance decisions
                       and causal trace events.
            transparency_store: Optional DecisionTransparencyStore. If not provided,
                                a new one is created.
            explanation_generator: Optional ExplanationGenerator instance for PRISM
                                   explanation surface. If not provided, explanation
                                   lookups will return None.
            control_writer: Optional ControlViolationWriter for emitting violations.
            incident_engine: Optional IncidentResponseEngine for canonical V110
                             incident promotion.
        """
        self._event_log = event_log
        self._store = transparency_store or DecisionTransparencyStore()
        self._expl_generator = explanation_generator
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

    def _emit_violation(
        self,
        gap_count: int,
        gap_types: list[str],
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for Art. 12 audit trail gaps."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-027",
            rule_id="art12-audit-trail-gap",
            actor_id="art12-engine",
            violation_type="art12_logging_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; ART-12 engine emission",
        )
        trace_id = f"art12-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    # -------------------------------------------------------------------------
    # Transparency record creation
    # -------------------------------------------------------------------------

    def create_transparency_record(
        self,
        trace_id: str,
        system_behavior_description: str,
        *,
        decision_id: Optional[str] = None,
    ) -> DecisionTransparencyRecord:
        """
        Create a DecisionTransparencyRecord for a governance decision.

        Fetches the GovernanceDecisionRecord from the event log (by trace_id or
        explicit decision_id), fetches the causal trace events, retrieves the
        PRISM explanation, and assembles a consolidated DecisionTransparencyRecord.

        Args:
            trace_id: The trace identifier to look up.
            system_behavior_description: Human-readable description of AI system behavior
                                        for this decision.
            decision_id: Optional explicit decision_id. If not provided, the
                         GovernanceDecisionRecord is resolved from the trace_id.

        Returns:
            DecisionTransparencyRecord instance (also stored in the transparency store).

        Raises:
            ValueError: If no governance decision is found for the given trace_id/decision_id.
        """
        # Resolve the governance decision
        gov_decision = self._resolve_governance_decision(trace_id, decision_id)
        if gov_decision is None:
            raise ValueError(
                f"No governance decision found for trace_id={trace_id!r}, decision_id={decision_id!r}"
            )

        # Fetch causal trace events
        trace_events = self._event_log.get_events(trace_id=trace_id)

        # Fetch PRISM explanation
        explanation_ref = self._get_explanation_ref(trace_id, gov_decision.get("decision_id"))

        # Build the transparency record
        record_id = f"dtr-{uuid.uuid4().hex[:12]}"
        created_at = datetime.now(timezone.utc).isoformat()

        record = DecisionTransparencyRecord(
            record_id=record_id,
            trace_id=gov_decision.get("trace_id", trace_id),
            decision_id=gov_decision.get("decision_id", ""),
            governance_action=gov_decision.get("governance_action", ""),
            authoritative_artifact_uri=gov_decision.get("authoritative_artifact", ""),
            system_behavior_description=system_behavior_description,
            prism_explanation_ref=explanation_ref or "",
            created_at=created_at,
        )

        self._store.store(record)
        return record

    # -------------------------------------------------------------------------
    # Audit trail completeness verification
    # -------------------------------------------------------------------------

    def verify_audit_trail_completeness(
        self,
        period_start: Optional[str] = None,
        period_end: Optional[str] = None,
    ) -> AuditTrailCompletenessReport:
        """
        Verify audit trail completeness for governance decisions in the event log.

        Scans governance decision events from the event log, checks for corresponding
        causal trace events and PRISM explanations, and produces a gap report.

        Args:
            period_start: Optional ISO8601 UTC start of review period.
                         If None, scans all decisions.
            period_end: Optional ISO8601 UTC end of review period.
                       If None, uses current time.

        Returns:
            AuditTrailCompletenessReport with gap list.
        """
        period_end = period_end or datetime.now(timezone.utc).isoformat()

        # Fetch governance decision events from event log
        all_events = self._event_log.get_events()
        gov_dec_events = [
            e for e in all_events
            if e.event_type == "governance_decision"
        ]

        # Filter by period if specified
        if period_start:
            gov_dec_events = [
                e for e in gov_dec_events
                if e.timestamp >= period_start
            ]
        if period_end:
            gov_dec_events = [
                e for e in gov_dec_events
                if e.timestamp <= period_end
            ]

        total_decisions = len(gov_dec_events)
        decisions_with_trace = 0
        decisions_with_explanation = 0
        decisions_complete = 0
        gaps: List[AuditTrailGapRecord] = []

        for event in gov_dec_events:
            payload = event.payload
            decision_id = payload.get("decision_id", "")
            trace_id = payload.get("trace_id", "")

            # Check for causal trace
            has_trace = self._has_trace_events(trace_id)

            # Check for PRISM explanation
            has_explanation = self._has_explanation(trace_id, decision_id)

            if has_trace:
                decisions_with_trace += 1
            if has_explanation:
                decisions_with_explanation += 1
            if has_trace and has_explanation:
                decisions_complete += 1
            else:
                # Determine gap type
                if not has_trace and not has_explanation:
                    gap_type = "both_missing"
                elif not has_trace:
                    gap_type = "trace_only"
                else:
                    gap_type = "explanation_only"

                gaps.append(
                    AuditTrailGapRecord(
                        decision_id=decision_id,
                        trace_id=trace_id,
                        missing_trace=not has_trace,
                        missing_explanation=not has_explanation,
                        gap_type=gap_type,
                    )
                )

        report_id = f"atcr-{uuid.uuid4().hex[:12]}"
        generated_at = datetime.now(timezone.utc).isoformat()

        report = AuditTrailCompletenessReport(
            report_id=report_id,
            period_start=period_start or "",
            period_end=period_end,
            total_decisions=total_decisions,
            decisions_with_trace=decisions_with_trace,
            decisions_with_explanation=decisions_with_explanation,
            decisions_complete=decisions_complete,
            gaps=tuple(gaps),
            generated_at=generated_at,
        )

        # Emit violation when audit trail gaps are found
        if gaps and self._control_writer:
            gap_types = [g.gap_type for g in gaps]
            self._emit_violation(len(gaps), gap_types, generated_at)

        return report

    # -------------------------------------------------------------------------
    # Transparency record retrieval
    # -------------------------------------------------------------------------

    def get_transparency_record(
        self,
        *,
        trace_id: Optional[str] = None,
        decision_id: Optional[str] = None,
    ) -> Optional[DecisionTransparencyRecord]:
        """
        Retrieve a DecisionTransparencyRecord by trace_id or decision_id.

        Args:
            trace_id: The trace identifier to look up.
            decision_id: The governance decision identifier to look up.

        Returns:
            DecisionTransparencyRecord if found, else None.
            If both trace_id and decision_id are provided, trace_id takes precedence.
        """
        if trace_id:
            records = self._store.get_by_trace_id(trace_id)
            return records[0] if records else None
        if decision_id:
            records = self._store.get_by_decision_id(decision_id)
            return records[0] if records else None
        return None

    def get_transparency_store(self) -> DecisionTransparencyStore:
        """Return the underlying transparency store."""
        return self._store

    # -------------------------------------------------------------------------
    # Internal helpers
    # -------------------------------------------------------------------------

    def _resolve_governance_decision(
        self, trace_id: str, decision_id: Optional[str] = None
    ) -> Optional[dict]:
        """
        Resolve a GovernanceDecisionRecord dict from the event log.

        GovernanceDecisionRecord is stored as the payload of a governance_decision
        event in the ImmutableEventLog. This method searches for it.

        Args:
            trace_id: The trace identifier.
            decision_id: Optional explicit decision_id.

        Returns:
            The GovernanceDecisionRecord dict if found, else None.
        """
        events = self._event_log.get_events(trace_id=trace_id)
        gov_dec_events = [e for e in events if e.event_type == "governance_decision"]

        if decision_id:
            for event in gov_dec_events:
                if event.payload.get("decision_id") == decision_id:
                    return event.payload
            return None

        # Return the first governance decision for this trace
        if gov_dec_events:
            return gov_dec_events[0].payload
        return None

    def _has_trace_events(self, trace_id: str) -> bool:
        """Return True if there are trace events (non-governance_decision) for this trace_id."""
        if not trace_id:
            return False
        events = self._event_log.get_events(trace_id=trace_id)
        # governance_decision events are not trace events; sequence=0 placeholder
        trace_events = [
            e for e in events
            if e.event_type != "governance_decision"
        ]
        return len(trace_events) > 0

    def _has_explanation(self, trace_id: str, decision_id: str) -> bool:
        """Return True if a PRISM explanation exists for this trace_id or decision_id."""
        if not self._expl_generator:
            return False
        # Try by trace_id first (primary lookup)
        if trace_id:
            exp = self._expl_generator.get_explanation_by_trace(trace_id)
            if exp is not None:
                return True
        # Fall back to decision_id lookup
        if decision_id:
            # ExplanationGenerator stores by explanation_id; we look up by decision_id
            # The explanation_id embeds decision_id per explanation_generator.py
            for exp in self._expl_generator._explanations.values():  # type: ignore
                if exp.decision_id == decision_id:
                    return True
        return False

    def _get_explanation_ref(
        self, trace_id: str, decision_id: Optional[str]
    ) -> Optional[str]:
        """
        Get the PRISM explanation reference (explanation_id) for a decision.

        Returns the explanation_id string if found, else None.
        """
        if not self._expl_generator:
            return None

        # Try by trace_id first
        if trace_id:
            exp = self._expl_generator.get_explanation_by_trace(trace_id)
            if exp is not None:
                return exp.explanation_id

        # Fall back to decision_id
        if decision_id:
            for exp in self._expl_generator._explanations.values():  # type: ignore
                if exp.decision_id == decision_id:
                    return exp.explanation_id

        return None
