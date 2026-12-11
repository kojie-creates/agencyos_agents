# WQ-UNI-434
"""
SOC 2 Privacy CC Engine — WQ-UNI-434.

Implements SOC 2 Privacy criteria (P1–P8) compliance tracking:
  P1 — Notice/Communication: notice of privacy practices before collection
  P2 — Choice/Consent: choice and consent for data collection/use
  P3 — Collection: data collected only as necessary for stated purposes
  P4 — Use/Retention/Disposal: data used, retained, disposed per stated policy
  P5 — Access/Disclosure: access to personal data; disclosure only with consent
  P6 — Quality/Integrity: accurate, complete data; integrity maintained
  P7 — Monitoring/Enforcement: privacy practices monitored, enforced, remedied
  P8 — Risk Assessment/mitigation: ongoing risk assessment and mitigation

Design constraints:
  - Constructor injection only. No module-level singletons.
  - All timestamps are ISO8601 UTC.
  - All dataclasses are frozen.

Usage:
    engine = PrivacyCCEngine(
        control_writer=ControlViolationWriter(event_log),
    )
    engine.set_notice(p1_record)
    engine.set_consent(p2_record)
    # ... other P-criteria
    report = engine.generate_privacy_report(system_id)
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional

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


# ---------------------------------------------------------------------------
# Privacy Criteria Enumeration
# ---------------------------------------------------------------------------

class PrivacyCriterion(str, enum.Enum):
    """
    SOC 2 Privacy criteria (P1–P8).

    P1 — Notice/Communication
    P2 — Choice/Consent
    P3 — Collection
    P4 — Use/Retention/Disposal
    P5 — Access/Disclosure
    P6 — Quality/Integrity
    P7 — Monitoring/Enforcement
    P8 — Risk Assessment/Mitigation
    """
    P1_NOTICE = "p1_notice"
    P2_CHOICE = "p2_choice"
    P3_COLLECTION = "p3_collection"
    P4_USE_RETENTION = "p4_use_retention"
    P5_ACCESS_DISCLOSURE = "p5_access_disclosure"
    P6_QUALITY_INTEGRITY = "p6_quality_integrity"
    P7_MONITORING_ENFORCEMENT = "p7_monitoring_enforcement"
    P8_RISK_ASSESSMENT = "p8_risk_assessment"


_ALL_CRITERIA: frozenset[PrivacyCriterion] = frozenset(PrivacyCriterion)


# ---------------------------------------------------------------------------
# Core types
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PrivacyCriterionRecord:
    """
    A single SOC 2 Privacy criterion record.

    Fields:
        criterion:       The PrivacyCriterion this record satisfies.
        satisfied:       True if the criterion is currently satisfied.
        evidence_ref:    Reference to evidence supporting the assessment.
        notes:           Optional notes on the criterion status.
        assessed_at:      ISO8601 UTC timestamp of assessment.
    """
    criterion: PrivacyCriterion
    satisfied: bool
    evidence_ref: str
    notes: str
    assessed_at: str


@dataclass(frozen=True)
class PrivacyComplianceReport:
    """
    SOC 2 Privacy compliance report for a system.

    Fields:
        system_id:            AI system identifier.
        criteria:             Tuple of PrivacyCriterionRecord per criterion.
        overall_compliant:   True only when all P1–P8 criteria are satisfied.
        generated_at:        ISO8601 UTC timestamp of report generation.
    """
    system_id: str
    criteria: tuple[PrivacyCriterionRecord, ...]
    overall_compliant: bool
    generated_at: str


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class PrivacyCCEngine:
    """
    Engine for tracking SOC 2 Privacy CC criteria compliance.

    Tracks P1–P8 criteria and generates compliance reports.

    Methods:
        set_criterion():     Set or update a privacy criterion record.
        generate_report():   Generate a compliance report for a system.
        is_compliant():       Return True if all criteria are currently satisfied.
    """

    FRAMEWORK_ID = "SOC2-PRIVACY-CC"

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine=None,
    ) -> None:
        self._lock = threading.Lock()
        self._criteria: Dict[PrivacyCriterion, PrivacyCriterionRecord] = {}
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def set_criterion(
        self,
        criterion: PrivacyCriterion,
        satisfied: bool,
        evidence_ref: str,
        notes: str = "",
    ) -> PrivacyCriterionRecord:
        """
        Set or update a privacy criterion record.

        Args:
            criterion:    The PrivacyCriterion to set.
            satisfied:    True if the criterion is currently satisfied.
            evidence_ref: Reference to supporting evidence.
            notes:        Optional notes.

        Returns:
            The stored PrivacyCriterionRecord.
        """
        record = PrivacyCriterionRecord(
            criterion=criterion,
            satisfied=satisfied,
            evidence_ref=evidence_ref,
            notes=notes,
            assessed_at=datetime.now(timezone.utc).isoformat(),
        )
        with self._lock:
            self._criteria[criterion] = record
        return record

    def generate_report(self, system_id: str) -> PrivacyComplianceReport:
        """
        Generate a SOC 2 Privacy compliance report for a system.

        Args:
            system_id: AI system identifier.

        Returns:
            PrivacyComplianceReport with all criteria and overall_compliant flag.
        """
        with self._lock:
            criteria_list = list(self._criteria.values())

        overall_compliant = all(c.satisfied for c in criteria_list)
        generated_at = datetime.now(timezone.utc).isoformat()

        report = PrivacyComplianceReport(
            system_id=system_id,
            criteria=tuple(criteria_list),
            overall_compliant=overall_compliant,
            generated_at=generated_at,
        )

        # Emit violation when not all criteria satisfied
        if not overall_compliant and self._control_writer:
            self._emit_violation(system_id, criteria_list, generated_at)

        return report

    def is_compliant(self) -> bool:
        """
        Return True if all privacy criteria are currently satisfied.
        """
        with self._lock:
            if not self._criteria:
                return False
            return all(c.satisfied for c in self._criteria.values())

    def _emit_violation(
        self,
        system_id: str,
        criteria: List[PrivacyCriterionRecord],
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for SOC 2 Privacy CC violations (WQ-UNI-434)."""
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return

        failed = [c.criterion.value for c in criteria if not c.satisfied]

        record = ControlViolationRecord(
            control_id="UCL-044",
            rule_id="soc2-privacy-cc-gap",
            actor_id=system_id,
            violation_type="soc2_privacy_cc_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis="role_descriptions.md: Engineering owns SOC 2 Privacy CC implementation; UCL-044 fires when P1–P8 privacy criteria are not fully satisfied",
        )
        trace_id = f"soc2-privacy-cc-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)


__all__ = [
    "PrivacyCriterion",
    "PrivacyCriterionRecord",
    "PrivacyComplianceReport",
    "PrivacyCCEngine",
]
