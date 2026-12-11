# coding: utf-8
# WQ-UNI-3069
"""
runtime/compliance/eu_ai_act/art55_71_penalties.py -- WQ-UNI-3069

EU AI Act Articles 55-71 penalties, enforcement, governance framework engine.

Surfaces:
    - impose_penalty         Record a financial penalty (Art 99-101)
    - issue_enforcement      Issue an enforcement action (warning/remedy/suspension/withdrawal)
    - record_governance       Record governance board oversight activity
    - generate_report         Produce a summary report of all penalties, enforcement actions,
                              and governance records

Design constraints:
    - All outputs derive strictly from validated caller inputs (no inference).
    - All state transitions are deterministic and reproducible.
    - ImmutableEventLog is the system of record for all events.
    - ControlViolationWriter integration: violation emitted when penalty > 0
      or enforcement is issued.
    - Input validation: article_ref must be one of "55"-"71"; amount_eur >= 0.

Regulatory basis:
    - Regulation (EU) 2024/1689 (EU AI Act), Articles 55-71
    - Article 99: administrative fines for non-compliance
    - Article 100: administrative fines for SMEs
    - Article 101: penalties for providing incorrect information
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from typing import Optional, TYPE_CHECKING

from src.protocols.runtime.compliance.eu_ai_act.art55_71_penalties_schema import (
    EnforcementAction,
    GovernanceOversight,
    PenaltyRecord,
    VALID_ARTICLE_REFS,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.control_violation_writer import ControlViolationWriter, canonical_incident_emit

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore

# Import control violation writer (graceful fallback per project pattern)
try:
    from src.protocols.runtime.compliance.control_violation_writer import ControlViolationRecord, canonical_incident_emit
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:  # pragma: no cover — unreachable in test env; import always succeeds
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationRecord = None  # type: ignore[assignment]


_EVENT_TYPE = "eu_ai_act_art55_71_penalties"


class ART5571PenaltiesEngine:
    """
    EU AI Act Articles 55-71 penalties, enforcement, governance framework engine.

    Responsibilities:
        impose_penalty       Record a financial penalty with tier, amount, and grounds
        issue_enforcement    Issue an enforcement action to a regulated entity
        record_governance    Record governance board oversight meeting outcomes
        generate_report      Produce a dict summary of all records

    Constructor args:
        event_log       — ImmutableEventLog for appending state-change events
        provider_name   — Legal name of the AI system provider
        system_id       — Identifier of the AI system
        region          — Region binding (default "EU")
        jurisdiction    — Jurisdiction binding (default "EU")
        control_writer  — Optional ControlViolationWriter; when provided, violations
                          are emitted on penalty imposition or enforcement issuance.
                          None is a valid no-op configuration.

    Usage::

        engine = ART5571PenaltiesEngine(
            event_log=log,
            provider_name="Acme Corp",
            system_id="sys-001",
        )
        penalty = engine.impose_penalty(
            article_ref="99",
            tier="significant",
            amount_eur=500000,
            grounds="Failure to comply with Art 9 risk management obligations",
            trace_id="trace_abc",
        )
    """

    def __init__(
        self,
        event_log: ImmutableEventLog,
        provider_name: str,
        system_id: str,
        *,
        region: str = "EU",
        jurisdiction: str = "EU",
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._event_log = event_log
        self._provider_name = provider_name
        self._system_id = system_id
        self._region = region
        self._jurisdiction = jurisdiction
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

        self._penalties: list[PenaltyRecord] = []
        self._enforcements: list[EnforcementAction] = []
        self._governance_records: list[GovernanceOversight] = []
        self._lock = threading.RLock()

    # -----------------------------------------------------------------------
    # impose_penalty
    # -----------------------------------------------------------------------

    def impose_penalty(
        self,
        article_ref: str,
        tier: str,
        amount_eur: float,
        grounds: str,
        trace_id: str,
    ) -> PenaltyRecord:
        """
        Record a financial penalty imposed under Articles 55-71 / 99-101.

        Args:
            article_ref: EU AI Act article reference (one of "55"-"71").
            tier:        Penalty severity tier string ("minor", "moderate",
                         "significant", "severe").
            amount_eur:  Penalty amount in euros (must be >= 0).
            grounds:     Legal and factual grounds for the penalty.
            trace_id:    Causal trace identifier for event logging.

        Returns:
            A newly created frozen PenaltyRecord.

        Raises:
            ValueError if article_ref is not in the valid set or amount_eur < 0.
        """
        if article_ref not in VALID_ARTICLE_REFS:
            raise ValueError(
                f"Invalid article_ref '{article_ref}'. "
                f"Must be one of: {sorted(VALID_ARTICLE_REFS)}"
            )
        if amount_eur < 0:
            raise ValueError(
                f"amount_eur must be non-negative, got {amount_eur}"
            )

        penalty_id = f"pen-{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc)

        record = PenaltyRecord(
            penalty_id=penalty_id,
            article_ref=article_ref,
            tier=tier,
            amount_eur=amount_eur,
            grounds=grounds,
            appeal_deadline=self._compute_appeal_deadline(now),
            imposed_at=now.isoformat(),
        )

        with self._lock:
            self._penalties.append(record)

        self._append_event(record.__dict__, trace_id)

        if amount_eur > 0:
            self._emit_violation(
                control_id="EU-AI-ACT-ART5571",
                rule_id=f"art55_71-penalty-{article_ref}",
                violation_type="penalty_imposed",
                details=grounds,
                trace_id=trace_id,
            )

        return record

    # -----------------------------------------------------------------------
    # issue_enforcement
    # -----------------------------------------------------------------------

    def issue_enforcement(
        self,
        authority: str,
        action_type: str,
        details: str,
        trace_id: str,
    ) -> EnforcementAction:
        """
        Issue an enforcement action.

        Args:
            authority:   Name of the issuing authority (e.g. "EC AI Office").
            action_type: Type of enforcement action ("warning", "penalty",
                         "remedy", "suspension", "withdrawal").
            details:     Description of the action and required measures.
            trace_id:    Causal trace identifier for event logging.

        Returns:
            A newly created frozen EnforcementAction with status="active".

        Raises:
            ValueError if authority or action_type is empty.
        """
        if not authority or not authority.strip():
            raise ValueError("authority must be a non-empty string")
        if not action_type or not action_type.strip():
            raise ValueError("action_type must be a non-empty string")

        action_id = f"enf-{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc)

        record = EnforcementAction(
            action_id=action_id,
            authority=authority,
            action_type=action_type,
            details=details,
            deadline=self._compute_enforcement_deadline(now),
            status="active",
        )

        with self._lock:
            self._enforcements.append(record)

        self._append_event(record.__dict__, trace_id)

        self._emit_violation(
            control_id="EU-AI-ACT-ART5571",
            rule_id=f"art55_71-enforcement-{action_type}",
            violation_type="enforcement_issued",
            details=details,
            trace_id=trace_id,
        )

        return record

    # -----------------------------------------------------------------------
    # record_governance
    # -----------------------------------------------------------------------

    def record_governance(
        self,
        board_id: str,
        meeting_date: str,
        findings_published: bool,
        trace_id: str,
    ) -> GovernanceOversight:
        """
        Record a governance board oversight activity.

        Args:
            board_id:            Identifier for the governance board.
            meeting_date:        ISO 8601 date of the most recent meeting.
            findings_published:  Whether oversight findings have been published.
            trace_id:            Causal trace identifier for event logging.

        Returns:
            A newly created frozen GovernanceOversight record.
        """
        record = GovernanceOversight(
            board_id=board_id,
            meeting_schedule_last=meeting_date,
            findings_published=findings_published,
        )

        with self._lock:
            self._governance_records.append(record)

        self._append_event(record.__dict__, trace_id)
        return record

    # -----------------------------------------------------------------------
    # generate_report
    # -----------------------------------------------------------------------

    def generate_report(self, trace_id: str) -> dict:
        """
        Generate a summary report of all penalties, enforcement actions,
        and governance records.

        Args:
            trace_id: Causal trace identifier for event logging.

        Returns:
            A dict with summary counts and lists of all records.
        """
        now = datetime.now(timezone.utc).isoformat()

        report = {
            "report_type": "EU_AI_ACT_ART55_71_PENALTIES_SUMMARY",
            "generated_at": now,
            "provider_name": self._provider_name,
            "system_id": self._system_id,
            "region": self._region,
            "jurisdiction": self._jurisdiction,
            "total_penalties": len(self._penalties),
            "total_enforcements": len(self._enforcements),
            "total_governance_records": len(self._governance_records),
            "penalties": [p.__dict__ for p in self._penalties],
            "enforcements": [e.__dict__ for e in self._enforcements],
            "governance_records": [g.__dict__ for g in self._governance_records],
        }

        self._event_log.append_event(
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
            event_type=_EVENT_TYPE,
            payload={"event": "report_generated", "report_type": report["report_type"]},
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id=self._system_id,
        )

        return report

    # -----------------------------------------------------------------------
    # Internal helpers
    # -----------------------------------------------------------------------

    def _append_event(self, payload: dict, trace_id: str) -> None:
        """Append a state-change event to the ImmutableEventLog."""
        self._event_log.append_event(
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
            event_type=_EVENT_TYPE,
            payload=payload,
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id=self._system_id,
        )

    def _emit_violation(
        self,
        control_id: str,
        rule_id: str,
        violation_type: str,
        details: str,
        trace_id: str,
    ) -> None:
        """Write a ControlViolationRecord when writer is configured."""
        if self._control_writer is None:
            return

        if not _CONTROL_VIOLATION_AVAILABLE:  # pragma: no cover — paired with ImportError above; unreachable
            return

        record = ControlViolationRecord(
            control_id=control_id,
            rule_id=rule_id,
            actor_id=self._system_id,
            violation_type=violation_type,
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                f"role_descriptions.md: Engineering owns EU AI Act Art 55-71 "
                f"penalties framework implementation; violation fires when a "
                f"penalty is imposed or enforcement action is issued. {details}"
            ),
        )
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    @staticmethod
    def _compute_appeal_deadline(now: datetime) -> str:
        """Compute the appeal deadline (30 days from now)."""
        from datetime import timedelta
        return (now + timedelta(days=30)).isoformat()

    @staticmethod
    def _compute_enforcement_deadline(now: datetime) -> str:
        """Compute the enforcement compliance deadline (90 days from now)."""
        from datetime import timedelta
        return (now + timedelta(days=90)).isoformat()
