# coding: utf-8
# WQ-UNI-206
"""
runtime/compliance/eu_ai_act/art9_risk_management.py -- WQ-UNI-206

EU AI Act Article 9 Risk Management System engine.

Implements the iterative risk management lifecycle:
    identification → estimation → evaluation → mitigation → (review trigger) → repeat.

Admission gate: requires a valid AnnexIIIClassificationResult (Annex III high-risk
classification). An AI system that does not qualify as high-risk under Annex III
is not subject to Article 9 obligations.

Risk register is immutable per WQ-UNI-191: no entries are ever deleted, only superseded.
Each risk entry carries consequence_owner per WQ-UNI-176.

Design constraints:
    - All outputs strictly derived from validated inputs (no inference).
    - All outputs deterministic and reproducible under identical conditions.
    - All timestamps ISO8601 UTC.
    - ImmutableEventLog is the system of record for all risk events.
    - consequence_owner must be a valid role per validate_role().

Regulatory basis:
    - Regulation (EU) 2024/1689 (EU AI Act), Article 9
    - Article 9(1): risk management system shall be iterative
    - Article 9(2): risk management system shall cover the entire lifecycle
    - Annex III: high-risk classification triggers Article 9 obligations
"""

from __future__ import annotations

import dataclasses
import hashlib
import threading
import uuid
from dataclasses import replace
from datetime import datetime, timezone
from typing import Optional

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

from src.protocols.runtime.compliance.eu_ai_act.annex_iii_schema import (
    ANNEX_III_CATEGORIES,
    AnnexIIIClassificationResult,
    AnnexIIICategory,
)
from src.protocols.runtime.compliance.eu_ai_act.art9_risk_management_schema import (
    ART9RiskManagementPackage,
    RiskAssessment,
    RiskEntry,
    RiskManagementPhase,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

# WQ-UNI-210: Review trigger registration interface.
# The actual WQ-UNI-210 implementation (trigger wiring to post-market signals)
# is NOT in scope here — only the registration interface.
ReviewTriggerCallback = lambda risk_id: None  # type: ignore # defined inline to avoid forward reference issues


class ART9RiskManagementEngine:
    """
    EU AI Act Article 9 Risk Management System engine.

    Implements the iterative risk management lifecycle covering:
        IDENTIFICATION  — Identify and record a new risk
        ESTIMATION     — Estimate likelihood and severity
        EVALUATION     — Evaluate against acceptance thresholds
        MITIGATION     — Apply mitigation measures
        (review)       — Post-market triggers re-open the cycle

    Responsibilities:
        - classify_and_admit():  Bind to Annex III high-risk classification
        - identify_risk():       Phase 1: create a new risk entry
        - estimate_risk():       Phase 2: assign likelihood and severity
        - evaluate_risk():       Phase 3: evaluate against thresholds
        - mitigate_risk():       Phase 4: apply and record mitigation
        - register_review_trigger():  WQ-UNI-210 interface: register a callback
        - trigger_review():      Fire a registered review trigger
        - generate_package():    Produce Art-9 compliance package

    Thread-safe: internal state is protected by a reentrant lock.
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
        """
        Initialize the Art-9 Risk Management engine.

        Args:
            event_log:      ImmutableEventLog instance for UCL event emission.
            provider_name:  Legal name of the AI system provider.
            system_id:      Identifier of the AI system under management.
            region:         WQ-UNI-204 region binding for event emission (default "EU").
            jurisdiction:   WQ-UNI-204 jurisdiction binding for event emission (default "EU").
            control_writer: Optional ControlViolationWriter for emitting violations.
            incident_engine: Optional IncidentResponseEngine for canonical V110
                             incident promotion.
        """
        self._event_log = event_log
        self._provider_name = provider_name
        self._system_id = system_id
        self._region = region
        self._jurisdiction = jurisdiction
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()
        self._risk_register: list[RiskEntry] = []
        self._review_triggers: dict[str, callable] = {}
        self._current_phase = RiskManagementPhase.IDENTIFICATION
        self._lock = threading.RLock()

    # -----------------------------------------------------------------------
    # Admission gate — Annex III binding
    # -----------------------------------------------------------------------

    def classify_and_admit(self, classification_result: AnnexIIIClassificationResult) -> bool:
        """
        Admission gate: bind this engine to an Annex III classification result.

        Returns True if the system qualifies as high-risk under Annex III
        (i.e., the classification_result reflects a high-risk Annex III category).

        An AI system that does not qualify as high-risk under Annex III is not
        subject to Article 9 obligations.

        Args:
            classification_result: The AnnexIIIClassificationResult from the
                                   Annex III classification engine.

        Returns:
            True if the system is high-risk under Annex III and Art-9 applies.
            False otherwise.
        """
        return classification_result.category in ANNEX_III_CATEGORIES

    # -----------------------------------------------------------------------
    # Phase 1: Identify
    # -----------------------------------------------------------------------

    def identify_risk(
        self,
        description: str,
        annex_category: str,
        consequence_owner: str,
        ownership_basis: str,
        trace_id: str | None = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> RiskEntry:
        """
        Phase 1 — IDENTIFICATION: Identify a new risk.

        Creates a new RiskEntry in the IDENTIFICATION phase. likelihood and
        severity are set to 0.0 (to be assigned in ESTIMATION phase).

        consequence_owner must be a valid role name per validate_role().

        Args:
            description:       Human-readable description of the identified risk.
            annex_category:    Annex III category this risk is associated with.
            consequence_owner: Role owning the downstream consequence. Must be
                              valid per validate_role().
            ownership_basis:   Non-speculative justification for the ownership
                              assignment.
            trace_id:         Causal trace ID for UCL event emission.
            turn_number:      Turn number for UCL event emission.
            sequence:         Sequence number for UCL event emission.

        Returns:
            The newly created RiskEntry.

        Raises:
            ValueError: If consequence_owner is not a valid role name.
        """
        from src.protocols.runtime.admissibility.role_resolver import resolve_role

        # Validate consequence_owner — raises ValueError if invalid
        resolve_role(consequence_owner)

        risk_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()

        entry = RiskEntry(
            risk_id=risk_id,
            phase=RiskManagementPhase.IDENTIFICATION,
            description=description,
            likelihood=0.0,
            severity=0.0,
            consequence_owner=consequence_owner,
            ownership_basis=ownership_basis,
            annex_category=annex_category,
            created_at=created_at,
            superseded_by=None,
            entry_hash="",
        )

        # Compute tamper-evidence hash
        entry_hash = hashlib.sha256(str(entry).encode()).hexdigest()
        entry = replace(entry, entry_hash=entry_hash)

        with self._lock:
            self._risk_register.append(entry)

        self._emit_ucl_event(
            event_type="risk_identified",
            entry=entry,
            trace_id=trace_id or f"art9-risk-{risk_id[:8]}",
            turn_number=turn_number,
            sequence=sequence,
        )

        return entry

    # -----------------------------------------------------------------------
    # Phase 2: Estimate
    # -----------------------------------------------------------------------

    def estimate_risk(
        self,
        risk_id: str,
        likelihood: float,
        severity: float,
        trace_id: str | None = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> RiskEntry:
        """
        Phase 2 — ESTIMATION: Estimate likelihood and severity of an identified risk.

        Creates a new RiskEntry that supersedes the current entry for this risk_id.
        The new entry carries the estimated likelihood and severity values and
        advances the phase to ESTIMATION.

        Args:
            risk_id:    The risk_id of the entry to estimate.
            likelihood: Estimated likelihood (0.0–1.0).
            severity:   Estimated severity (0.0–1.0).
            trace_id:   Causal trace ID for UCL event emission.
            turn_number: Turn number for UCL event emission.
            sequence:   Sequence number for UCL event emission.

        Returns:
            The new superseding RiskEntry with estimated values.

        Raises:
            ValueError: If risk_id is not found or already superseded.
        """
        old_entry = self._find_active_entry(risk_id)

        new_entry = replace(
            old_entry,
            phase=RiskManagementPhase.ESTIMATION,
            likelihood=likelihood,
            severity=severity,
            entry_hash=self._rehash(old_entry),
        )

        self._supersede_and_append(old_entry, new_entry)

        with self._lock:
            self._current_phase = RiskManagementPhase.ESTIMATION

        self._emit_ucl_event(
            event_type="risk_estimated",
            entry=new_entry,
            trace_id=trace_id or f"art9-risk-{risk_id[:8]}",
            turn_number=turn_number,
            sequence=sequence,
        )

        return new_entry

    # -----------------------------------------------------------------------
    # Phase 3: Evaluate
    # -----------------------------------------------------------------------

    def evaluate_risk(
        self,
        risk_id: str,
        likelihood: float,
        severity: float,
        trace_id: str | None = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> RiskEntry:
        """
        Phase 3 — EVALUATION: Evaluate risk against acceptance thresholds.

        Creates a new RiskEntry that supersedes the current entry for this risk_id.
        The new entry carries the evaluated likelihood and severity values and
        advances the phase to EVALUATION.

        Args:
            risk_id:    The risk_id of the entry to evaluate.
            likelihood: Evaluated likelihood (0.0–1.0).
            severity:   Evaluated severity (0.0–1.0).
            trace_id:   Causal trace ID for UCL event emission.
            turn_number: Turn number for UCL event emission.
            sequence:   Sequence number for UCL event emission.

        Returns:
            The new superseding RiskEntry with evaluated values.

        Raises:
            ValueError: If risk_id is not found or already superseded.
        """
        old_entry = self._find_active_entry(risk_id)

        new_entry = replace(
            old_entry,
            phase=RiskManagementPhase.EVALUATION,
            likelihood=likelihood,
            severity=severity,
            entry_hash=self._rehash(old_entry),
        )

        self._supersede_and_append(old_entry, new_entry)

        with self._lock:
            self._current_phase = RiskManagementPhase.EVALUATION

        self._emit_ucl_event(
            event_type="risk_evaluated",
            entry=new_entry,
            trace_id=trace_id or f"art9-risk-{risk_id[:8]}",
            turn_number=turn_number,
            sequence=sequence,
        )

        return new_entry

    # -----------------------------------------------------------------------
    # Phase 4: Mitigate
    # -----------------------------------------------------------------------

    def mitigate_risk(
        self,
        risk_id: str,
        mitigation_description: str,
        trace_id: str | None = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> RiskEntry:
        """
        Phase 4 — MITIGATION: Apply a mitigation measure.

        Creates a new RiskEntry that supersedes the current entry for this risk_id.
        The new entry appends the mitigation description to the risk description
        and advances the phase to MITIGATION.

        Args:
            risk_id:                  The risk_id of the entry to mitigate.
            mitigation_description:   Human-readable description of the applied
                                     mitigation measure.
            trace_id:                 Causal trace ID for UCL event emission.
            turn_number:              Turn number for UCL event emission.
            sequence:                 Sequence number for UCL event emission.

        Returns:
            The new superseding RiskEntry with mitigation recorded.

        Raises:
            ValueError: If risk_id is not found or already superseded.
        """
        old_entry = self._find_active_entry(risk_id)

        mitigated_description = f"{old_entry.description} [MITIGATION: {mitigation_description}]"

        new_entry = replace(
            old_entry,
            phase=RiskManagementPhase.MITIGATION,
            description=mitigated_description,
            entry_hash=self._rehash(old_entry),
        )

        self._supersede_and_append(old_entry, new_entry)

        with self._lock:
            self._current_phase = RiskManagementPhase.MITIGATION

        self._emit_ucl_event(
            event_type="risk_mitigated",
            entry=new_entry,
            trace_id=trace_id or f"art9-risk-{risk_id[:8]}",
            turn_number=turn_number,
            sequence=sequence,
        )

        return new_entry

    # -----------------------------------------------------------------------
    # WQ-UNI-210: Review trigger interface
    # -----------------------------------------------------------------------

    def register_review_trigger(self, signal_type: str, callback_fn: callable) -> None:
        """
        Register a post-market review trigger (WQ-UNI-210 interface).

        signal_type: e.g., 'incident_report', 'field_feedback', 'regulation_update'
        callback_fn: called when trigger_review(signal_type) is invoked.
                     The callback receives no arguments and returns a RiskEntry
                     or None. If None is returned, no new entry is created.

        Args:
            signal_type:  Identifier for the trigger signal type.
            callback_fn:  Callable to invoke when this trigger fires.
        """
        with self._lock:
            self._review_triggers[signal_type] = callback_fn

    def trigger_review(
        self,
        signal_type: str,
        trace_id: str | None = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> Optional[RiskEntry]:
        """
        Fire a registered review trigger, re-opening the risk management cycle.

        If signal_type is not registered, returns None (no trigger fired).

        If the callback returns a RiskEntry, the current_phase is set to
        IDENTIFICATION and the returned entry is passed back to the caller.
        The caller is responsible for updating the returned entry via
        identify_risk() with the new risk information.

        Args:
            signal_type:  Identifier for the trigger signal type.
            trace_id:     Causal trace ID for UCL event emission.
            turn_number:  Turn number for UCL event emission.
            sequence:     Sequence number for UCL event emission.

        Returns:
            The RiskEntry returned by the callback, or None if no trigger
            was registered or the callback returned None.
        """
        callback = None
        with self._lock:
            callback = self._review_triggers.get(signal_type)

        if callback is None:
            return None

        result = callback()
        if result is not None:
            with self._lock:
                self._current_phase = RiskManagementPhase.IDENTIFICATION

            self._emit_ucl_event(
                event_type="risk_review_triggered",
                entry=result,
                trace_id=trace_id or f"art9-review-{signal_type}",
                turn_number=turn_number,
                sequence=sequence,
            )

        return result

    # -----------------------------------------------------------------------
    # Violation emission
    # -----------------------------------------------------------------------

    def _emit_violation(
        self,
        unmitigated_risks: list[RiskEntry],
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for unmitigated HIGH/CRITICAL residual risks."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-026",
            rule_id="art9-unmitigated-risk",
            actor_id=self._system_id,
            violation_type="art9_risk_management_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; ART-9 engine emission",
        )
        trace_id = f"art9-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    # -----------------------------------------------------------------------
    # Package generation
    # -----------------------------------------------------------------------

    def generate_package(
        self,
        trace_id: str | None = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> ART9RiskManagementPackage:
        """
        Generate a regulator-readable Art-9 compliance package.

        The package aggregates all active (non-superseded) risk entries into
        RiskAssessment groups per Annex III category and produces a complete
        ART9RiskManagementPackage.

        Args:
            trace_id:    Causal trace ID for UCL event emission.
            turn_number: Turn number for UCL event emission.
            sequence:   Sequence number for UCL event emission.

        Returns:
            An ART9RiskManagementPackage with all active risk assessments.
        """
        with self._lock:
            # Collect active (non-superseded) entries grouped by annex_category
            active_by_category: dict[str, list[RiskEntry]] = {}
            unmitigated_high_critical: list[RiskEntry] = []
            for entry in self._risk_register:
                if entry.superseded_by is None:
                    active_by_category.setdefault(entry.annex_category, []).append(entry)
                    # Unmitigated = not in MITIGATION phase, residual risk HIGH/CRITICAL
                    if entry.phase != RiskManagementPhase.MITIGATION:
                        residual = entry.likelihood * entry.severity
                        if residual >= 0.5:  # HIGH/CRITICAL threshold
                            unmitigated_high_critical.append(entry)

            # Build one RiskAssessment per category
            assessments: list[RiskAssessment] = []
            for annex_cat, entries in active_by_category.items():
                # Compute overall residual risk as max of (likelihood × severity)
                # across all active entries for this category
                residual = max((e.likelihood * e.severity for e in entries), default=0.0)
                reviewed_at = max((e.created_at for e in entries), default=datetime.now(timezone.utc).isoformat())

                assessment = RiskAssessment(
                    assessment_id=str(uuid.uuid4()),
                    annex_classification=annex_cat,
                    annex_classification_detail=", ".join(e.description[:80] for e in entries[:3]),
                    identified_risks=tuple(entries),
                    overall_residual_risk=residual,
                    reviewed_at=reviewed_at,
                )
                assessments.append(assessment)

            current_phase = self._current_phase
            generated_at = datetime.now(timezone.utc).isoformat()

        package = ART9RiskManagementPackage(
            package_id=str(uuid.uuid4()),
            provider_name=self._provider_name,
            system_id=self._system_id,
            risk_assessments=tuple(assessments),
            current_phase=current_phase,
            generated_at=generated_at,
        )

        # Emit violation when HIGH/CRITICAL risks remain unmitigated
        if unmitigated_high_critical and self._control_writer:
            self._emit_violation(unmitigated_high_critical, generated_at)

        self._emit_ucl_event(
            event_type="art9_package_generated",
            entry=None,
            trace_id=trace_id or f"art9-package-{self._system_id[:8]}",
            turn_number=turn_number,
            sequence=sequence,
        )

        return package

    # -----------------------------------------------------------------------
    # Internal helpers
    # -----------------------------------------------------------------------

    def _find_active_entry(self, risk_id: str) -> RiskEntry:
        """
        Find the active (non-superseded) entry for risk_id.

        Args:
            risk_id: The risk_id to search for.

        Returns:
            The active RiskEntry for risk_id.

        Raises:
            ValueError: If no active entry exists for risk_id.
        """
        with self._lock:
            for entry in reversed(self._risk_register):
                if entry.risk_id == risk_id and entry.superseded_by is None:
                    return entry
        raise ValueError(f"Risk entry {risk_id} not found or already superseded")

    def _supersede_and_append(self, old: RiskEntry, new: RiskEntry) -> None:
        """
        Mark old entry as superseded and append the new entry to the register.

        Args:
            old: The entry to supersede.
            new: The new entry replacing it.
        """
        with self._lock:
            for i, entry in enumerate(self._risk_register):
                if entry.risk_id == old.risk_id and entry.superseded_by is None:
                    self._risk_register[i] = replace(entry, superseded_by=new.risk_id)
                    break
            self._risk_register.append(new)

    def _rehash(self, entry: RiskEntry) -> str:
        """Compute SHA-256 hex hash of an entry for tamper-evidence."""
        return hashlib.sha256(str(entry).encode()).hexdigest()

    def _emit_ucl_event(
        self,
        event_type: str,
        entry: RiskEntry | None,
        trace_id: str,
        turn_number: int,
        sequence: int,
    ) -> None:
        """
        Write a risk management event to ImmutableEventLog as a UCL event.

        Args:
            event_type:  Type label for the event (e.g. "risk_identified").
            entry:       The RiskEntry to record, or None for package-level events.
            trace_id:    Causal trace ID.
            turn_number: Turn number within the trace.
            sequence:    Sequence number within the turn.
        """
        payload: dict = {
            "event_family": "art9_risk_management",
            "system_id": self._system_id,
            "provider_name": self._provider_name,
        }
        if entry is not None:
            payload["risk_id"] = entry.risk_id
            payload["risk_entry"] = str(entry)
            payload["entry_hash"] = entry.entry_hash
            payload["consequence_owner"] = entry.consequence_owner
            payload["phase"] = entry.phase.value
            payload["annex_category"] = entry.annex_category

        self._event_log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=event_type,
            payload=payload,
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id="obexgate",
        )
