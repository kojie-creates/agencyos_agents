"""
WQ-UNI-335 — EU AI Act Article 12 Transparency Obligations.

Implements consolidated decision transparency record and audit trail completeness
verification for EU AI Act Article 12.

Article 12 requires that high-risk AI systems maintain logs enabling deployment
entities to understand AI system behavior. This module provides:
  1. DecisionTransparencyRecord — consolidates governance decision with its
     causal trace, authoritative artifact URI, and PRISM explanation.
  2. AuditTrailCompletenessReport — verifies every governance decision has
     a corresponding trace and explanation, and flags gaps.

Integration:
  - Reuses GovernanceDecisionRecord schema from governance_decision_binding_contract.md
    (do not redefine — protocol is dict-in-event-log).
  - Reuses PRISM explanation_generator for explanation surface.
  - Reads governance decisions from ImmutableEventLog (event_type="governance_decision").
  - Reads causal traces from ImmutableEventLog (filtered by trace_id).

Admissibility rules enforced:
  1. All dataclasses frozen — no mutation after construction.
  2. All timestamps ISO8601 UTC.
  3. All outputs deterministic and reproducible.
  4. No schema duplication of GovernanceDecisionRecord.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional, Tuple

# ---------------------------------------------------------------------------
# Decision Transparency Record
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DecisionTransparencyRecord:
    """
    Consolidated transparency record for a governance decision.

    Aggregates the governance decision (from event log), its causal trace,
    authoritative artifact URI, system behavior description, and PRISM
    explanation reference into a single audit-ready record.

    Fields:
        record_id:             Unique identifier for this transparency record.
        trace_id:              Links to the parent causal trace.
        decision_id:           GovernanceDecisionRecord decision_id (gdec_{turn}_{seq}).
        governance_action:      The governance action taken (allow/block/override/etc).
        authoritative_artifact_uri: URI to the source authority for this decision.
        system_behavior_description: Human-readable description of AI system behavior.
        prism_explanation_ref:  Reference to the PRISM explanation (explanation_id).
        created_at:            ISO8601 UTC timestamp of record creation.
    """

    record_id: str
    trace_id: str
    decision_id: str
    governance_action: str
    authoritative_artifact_uri: str
    system_behavior_description: str
    prism_explanation_ref: str
    created_at: str

    def to_dict(self) -> dict:
        return {
            "record_id": self.record_id,
            "trace_id": self.trace_id,
            "decision_id": self.decision_id,
            "governance_action": self.governance_action,
            "authoritative_artifact_uri": self.authoritative_artifact_uri,
            "system_behavior_description": self.system_behavior_description,
            "prism_explanation_ref": self.prism_explanation_ref,
            "created_at": self.created_at,
        }


# ---------------------------------------------------------------------------
# Audit Trail Completeness Gap Record
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AuditTrailGapRecord:
    """
    A single gap in the audit trail for a governance decision.

    Fields:
        decision_id:    The governance decision with incomplete audit trail.
        trace_id:       The trace_id of the decision.
        missing_trace:  True if the causal trace is missing.
        missing_explanation: True if the PRISM explanation is missing.
        gap_type:       Categorical label for the gap types present.
    """

    decision_id: str
    trace_id: str
    missing_trace: bool
    missing_explanation: bool
    gap_type: str  # e.g. "trace_only", "explanation_only", "both_missing"


# ---------------------------------------------------------------------------
# Audit Trail Completeness Report
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AuditTrailCompletenessReport:
    """
    Report on audit trail completeness for governance decisions.

    Verifies that every governance decision in the event log has a corresponding
    causal trace and PRISM explanation, and reports gaps.

    Fields:
        report_id:          Unique identifier for this report.
        period_start:       ISO8601 UTC start of the review period.
        period_end:         ISO8601 UTC end of the review period.
        total_decisions:    Total governance decisions in the period.
        decisions_with_trace: Decisions that have a corresponding causal trace.
        decisions_with_explanation: Decisions that have a PRISM explanation.
        decisions_complete: Decisions that have both trace and explanation.
        gaps:               List of gap records for incomplete decisions.
        generated_at:       ISO8601 UTC timestamp of report generation.
    """

    report_id: str
    period_start: str
    period_end: str
    total_decisions: int
    decisions_with_trace: int
    decisions_with_explanation: int
    decisions_complete: int
    gaps: Tuple[AuditTrailGapRecord, ...]
    generated_at: str

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "period_start": self.period_start,
            "period_end": self.period_end,
            "total_decisions": self.total_decisions,
            "decisions_with_trace": self.decisions_with_trace,
            "decisions_with_explanation": self.decisions_with_explanation,
            "decisions_complete": self.decisions_complete,
            "gaps": [
                {
                    "decision_id": g.decision_id,
                    "trace_id": g.trace_id,
                    "missing_trace": g.missing_trace,
                    "missing_explanation": g.missing_explanation,
                    "gap_type": g.gap_type,
                }
                for g in self.gaps
            ],
            "generated_at": self.generated_at,
        }

    @property
    def completeness_rate(self) -> float:
        """Return the fraction of decisions that are complete (0.0–1.0)."""
        if self.total_decisions == 0:
            return 1.0
        return self.decisions_complete / self.total_decisions
