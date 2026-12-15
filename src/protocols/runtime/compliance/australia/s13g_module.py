# coding: utf-8
"""
runtime/compliance/australia/s13g_module.py -- WQ-UNI-3078

Australia Privacy Act 1988 (Cth) s13G Civil Penalties Assessment Engine.

Implements s13G of the Privacy Act 1988 (Cth), which provides for civil
penalties in cases of serious or repeated interference with privacy:

  - s13G(1): A court may order a person to pay a civil penalty if the court
    is satisfied that the person has:
      (a) committed an act or practice that constitutes a serious interference
          with the privacy of an individual; or
      (b) repeatedly committed an act or practice that constitutes an
          interference with the privacy of one or more individuals.

  - Maximum penalty: The greater of AUD 50,000,000, 30% of adjusted turnover
    during the breach turnover period (if body corporate), or 2x the value of
    any benefit obtained from the contravention (Privacy Amendment (Enforcement
    and Other Measures) Act 2022, effective 2022-12-13).

  - Enforcement: The OAIC may apply to the Federal Court or Federal Circuit
    and Family Court of Australia for a civil penalty order.

This module provides:
  - s13G violation detection (serious/repeated interference with privacy)
  - OAIC enforcement action triggers
  - Penalty quantum tracking (up to AUD 50M)
  - ControlViolationWriter integration

This module EMITs:
  - au_s13g_penalty_assessed
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

# ControlViolationWriter integration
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

from src.protocols.runtime.compliance.australia.schema import AUSTRALIA_FAILURE_TYPES


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

#: Maximum civil penalty under s13G (Privacy Amendment Act 2022).
S13G_MAX_PENALTY_AUD: int = 50_000_000

#: Minimum penalty threshold for "serious interference" assessment.
S13G_SERIOUS_INTERFERENCE_THRESHOLD_AUD: int = 10_000

#: Valid severity levels for s13G assessment.
VALID_SEVERITY_LEVELS = frozenset({"low", "medium", "high", "critical"})


# ---------------------------------------------------------------------------
# S13G Violation Detection Record
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class S13GViolationRecord:
    """
    Record of a detected s13G civil penalty violation.

    Fields:
        violation_id:        Unique violation identifier
        entity_id:           Entity that committed the interference
        interference_type:   Type of privacy interference ("serious" or "repeated")
        severity:            Severity level ("low", "medium", "high", "critical")
        description:         Description of the interference
        estimated_penalty_aud: Estimated penalty amount in AUD
        detected_at:         ISO8601 UTC timestamp of detection
        oaic_notified:       Whether the OAIC has been notified
        enforcement_action:  Current enforcement action status
    """
    violation_id: str
    entity_id: str
    interference_type: str
    severity: str
    description: str
    estimated_penalty_aud: int
    detected_at: str
    oaic_notified: bool = False
    enforcement_action: str = "none"

    def __post_init__(self) -> None:
        """Validate field invariants."""
        if self.interference_type not in ("serious", "repeated"):
            raise ValueError(
                f"interference_type must be 'serious' or 'repeated', "
                f"got '{self.interference_type}'"
            )
        if self.severity not in VALID_SEVERITY_LEVELS:
            raise ValueError(
                f"severity must be one of {VALID_SEVERITY_LEVELS}, "
                f"got '{self.severity}'"
            )
        if self.estimated_penalty_aud < 0:
            raise ValueError(
                f"estimated_penalty_aud must be >= 0, "
                f"got {self.estimated_penalty_aud}"
            )
        if self.enforcement_action not in (
            "none", "oaic_investigation", "oaic_warning",
            "federal_court_application", "penalty_ordered",
        ):
            raise ValueError(
                f"enforcement_action must be one of "
                f"'none', 'oaic_investigation', 'oaic_warning', "
                f"'federal_court_application', 'penalty_ordered', "
                f"got '{self.enforcement_action}'"
            )


# ---------------------------------------------------------------------------
# S13G Penalty Assessment Record
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class S13GAssessmentRecord:
    """
    Record of a completed s13G civil penalty assessment.

    Fields:
        entity_id:              Entity under assessment
        total_violations:       Total number of detected violations
        total_estimated_penalty_aud: Total estimated penalty amount in AUD
        highest_severity:       Highest severity level across all violations
        oaic_notified:          Whether the OAIC has been notified
        assessed_at:            ISO8601 UTC timestamp of assessment
    """
    entity_id: str
    total_violations: int
    total_estimated_penalty_aud: int
    highest_severity: str
    oaic_notified: bool
    assessed_at: str


# ---------------------------------------------------------------------------
# ControlViolationWriter Integration
# ---------------------------------------------------------------------------

_s13g_control_writer: Optional["ControlViolationWriter"] = None
_incident_engine = None


def _get_incident_engine():
    global _incident_engine
    if _incident_engine is None:
        from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
        _incident_engine = IncidentResponseEngine()
    return _incident_engine


def _emit_s13g_violation(
    entity_id: str,
    violation_type: str,
    detected_at: str,
) -> None:
    """Emit ControlViolationRecord for s13G civil penalty violations."""
    if not _s13g_control_writer or not _CONTROL_VIOLATION_AVAILABLE:
        return

    record = ControlViolationRecord(
        control_id="UCL-040f",
        rule_id="au-s13g-civil-penalty-violation",
        actor_id=entity_id,
        violation_type=violation_type,
        detected_at=detected_at,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Engineering",
        ownership_basis=(
            "role_descriptions.md: Engineering owns AU Privacy Act s13G civil "
            "penalty compliance; UCL-040f fires when serious or repeated "
            "interference with privacy is detected"
        ),
    )
    trace_id = f"au-s13g-violation-{uuid.uuid4().hex[:8]}"
    _s13g_control_writer.write(
        violation=record,
        trace_id=trace_id,
        turn_number=1,
        sequence=1,
    )
    canonical_incident_emit(record, engine=_get_incident_engine())


def configure_s13g_control_writer(control_writer: "ControlViolationWriter") -> None:
    """Configure the module-level ControlViolationWriter for s13G violations."""
    global _s13g_control_writer
    _s13g_control_writer = control_writer


# ---------------------------------------------------------------------------
# In-Memory Violation and Assessment Stores
# ---------------------------------------------------------------------------

_violations: Dict[str, S13GViolationRecord] = {}
_assessments: Dict[str, S13GAssessmentRecord] = {}


# ---------------------------------------------------------------------------
# S13G Civil Penalty Assessment Engine
# ---------------------------------------------------------------------------


class S13GAssessmentEngine:
    """
    Engine for assessing s13G civil penalty exposure.

    Detects serious and repeated interference with privacy, tracks penalty
    quantum (up to AUD 50M), and emits ControlViolationRecords via the
    configured writer.

    Args:
        event_log:       ImmutableEventLog instance (optional, for event emission)
        control_writer:  ControlViolationWriter instance (optional, for violation recording)
        region:          Region code (default "AU")
        jurisdiction:    Jurisdiction code (default "AU")
    """

    def __init__(
        self,
        event_log=None,
        *,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
        region: str = "AU",
        jurisdiction: str = "AU",
    ) -> None:
        self._event_log = event_log
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()
        self._region = region
        self._jurisdiction = jurisdiction

        # Wire global control writer if provided
        if control_writer is not None:
            configure_s13g_control_writer(control_writer)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def detect_violation(
        self,
        entity_id: str,
        interference_type: str,
        severity: str,
        description: str,
        estimated_penalty_aud: int,
        *,
        trace_id: str = "",
    ) -> S13GViolationRecord:
        """
        Detect and record a s13G civil penalty violation.

        Args:
            entity_id:              Entity that committed the interference
            interference_type:      "serious" or "repeated"
            severity:               Severity ("low", "medium", "high", "critical")
            description:            Description of the interference
            estimated_penalty_aud:  Estimated penalty amount in AUD
            trace_id:               Optional trace identifier

        Returns:
            S13GViolationRecord for this detected violation.

        Raises:
            ValueError: If parameters fail validation.
        """
        self._validate_detection_params(
            interference_type=interference_type,
            severity=severity,
            estimated_penalty_aud=estimated_penalty_aud,
        )

        detected_at = datetime.now(timezone.utc).isoformat()
        violation_id = f"s13g-{uuid.uuid4().hex[:8]}"

        record = S13GViolationRecord(
            violation_id=violation_id,
            entity_id=entity_id,
            interference_type=interference_type,
            severity=severity,
            description=description,
            estimated_penalty_aud=min(estimated_penalty_aud, S13G_MAX_PENALTY_AUD),
            detected_at=detected_at,
        )

        _violations[violation_id] = record

        # Emit ControlViolationRecord for mapped violations
        _emit_s13g_violation(
            entity_id=entity_id,
            violation_type="au_s13g_civil_penalty_violation",
            detected_at=detected_at,
        )

        # Emit event log entry
        self._emit_violation_detected_event(
            violation_id=violation_id,
            entity_id=entity_id,
            interference_type=interference_type,
            severity=severity,
            estimated_penalty_aud=record.estimated_penalty_aud,
            detected_at=detected_at,
            trace_id=trace_id,
        )

        return record

    def assess_entity(
        self,
        entity_id: str,
        *,
        trace_id: str = "",
    ) -> S13GAssessmentRecord:
        """
        Assess total s13G civil penalty exposure for an entity.

        Aggregates all detected violations for the entity and produces a
        summary assessment.

        Args:
            entity_id:  Entity to assess
            trace_id:   Optional trace identifier

        Returns:
            S13GAssessmentRecord with aggregated penalty exposure.
        """
        entity_violations = [
            v for v in _violations.values()
            if v.entity_id == entity_id
        ]

        total_violations = len(entity_violations)
        total_penalty = sum(v.estimated_penalty_aud for v in entity_violations)

        # Determine highest severity
        severity_rank = {"low": 0, "medium": 1, "high": 2, "critical": 3}
        highest_severity = "low"
        if entity_violations:
            highest_severity = max(
                entity_violations,
                key=lambda v: severity_rank.get(v.severity, 0),
            ).severity

        # Determine if OAIC notification is triggered
        oaic_notified = self._should_notify_oaic(entity_violations)

        assessed_at = datetime.now(timezone.utc).isoformat()

        assessment = S13GAssessmentRecord(
            entity_id=entity_id,
            total_violations=total_violations,
            total_estimated_penalty_aud=min(total_penalty, S13G_MAX_PENALTY_AUD),
            highest_severity=highest_severity,
            oaic_notified=oaic_notified,
            assessed_at=assessed_at,
        )

        _assessments[entity_id] = assessment

        # Emit assessment event
        self._emit_assessment_event(
            entity_id=entity_id,
            total_violations=total_violations,
            total_penalty=assessment.total_estimated_penalty_aud,
            highest_severity=highest_severity,
            oaic_notified=oaic_notified,
            assessed_at=assessed_at,
            trace_id=trace_id,
        )

        return assessment

    def get_violations(
        self,
        entity_id: Optional[str] = None,
    ) -> List[S13GViolationRecord]:
        """
        Get detected violations, optionally filtered by entity.

        Args:
            entity_id:  Optional entity to filter by

        Returns:
            List of S13GViolationRecord.
        """
        if entity_id is not None:
            return [
                v for v in _violations.values()
                if v.entity_id == entity_id
            ]
        return list(_violations.values())

    def get_assessment(
        self,
        entity_id: str,
    ) -> Optional[S13GAssessmentRecord]:
        """
        Get the latest assessment for an entity.

        Args:
            entity_id:  Entity to query

        Returns:
            S13GAssessmentRecord if found, None otherwise.
        """
        return _assessments.get(entity_id)

    def notify_oaic(
        self,
        violation_id: str,
    ) -> bool:
        """
        Mark a violation as notified to the OAIC.

        Args:
            violation_id:  Violation identifier

        Returns:
            True if successfully updated, False if violation not found.
        """
        record = _violations.get(violation_id)
        if record is None:
            return False

        updated = S13GViolationRecord(
            violation_id=record.violation_id,
            entity_id=record.entity_id,
            interference_type=record.interference_type,
            severity=record.severity,
            description=record.description,
            estimated_penalty_aud=record.estimated_penalty_aud,
            detected_at=record.detected_at,
            oaic_notified=True,
            enforcement_action="oaic_investigation",
        )
        _violations[violation_id] = updated
        return True

    def escalate_to_federal_court(
        self,
        violation_id: str,
    ) -> bool:
        """
        Escalate a violation to Federal Court application status.

        Args:
            violation_id:  Violation identifier

        Returns:
            True if successfully updated, False if violation not found.
        """
        record = _violations.get(violation_id)
        if record is None:
            return False

        updated = S13GViolationRecord(
            violation_id=record.violation_id,
            entity_id=record.entity_id,
            interference_type=record.interference_type,
            severity=record.severity,
            description=record.description,
            estimated_penalty_aud=record.estimated_penalty_aud,
            detected_at=record.detected_at,
            oaic_notified=record.oaic_notified,
            enforcement_action="federal_court_application",
        )
        _violations[violation_id] = updated
        return True

    # ------------------------------------------------------------------
    # Internal Helpers
    # ------------------------------------------------------------------

    def _validate_detection_params(
        self,
        interference_type: str,
        severity: str,
        estimated_penalty_aud: int,
    ) -> None:
        """Validate detection input parameters."""
        if interference_type not in ("serious", "repeated"):
            raise ValueError(
                f"interference_type must be 'serious' or 'repeated', "
                f"got '{interference_type}'"
            )
        if severity not in VALID_SEVERITY_LEVELS:
            raise ValueError(
                f"severity must be one of {VALID_SEVERITY_LEVELS}, "
                f"got '{severity}'"
            )
        if estimated_penalty_aud < 0:
            raise ValueError(
                f"estimated_penalty_aud must be >= 0, "
                f"got {estimated_penalty_aud}"
            )

    def _should_notify_oaic(
        self,
        violations: List[S13GViolationRecord],
    ) -> bool:
        """Determine whether OAIC notification is warranted."""
        if not violations:
            return False

        # Notify if any violation is high or critical severity
        for v in violations:
            if v.severity in ("high", "critical"):
                return True

        # Notify if total estimated penalty exceeds threshold
        total_penalty = sum(v.estimated_penalty_aud for v in violations)
        if total_penalty >= S13G_SERIOUS_INTERFERENCE_THRESHOLD_AUD:
            return True

        # Notify if there are 3+ violations (pattern of repeated interference)
        if len(violations) >= 3:
            return True

        return False

    # ------------------------------------------------------------------
    # Internal Event Emission
    # ------------------------------------------------------------------

    def _emit_violation_detected_event(
        self,
        violation_id: str,
        entity_id: str,
        interference_type: str,
        severity: str,
        estimated_penalty_aud: int,
        detected_at: str,
        trace_id: str,
    ) -> str:
        """Emit au_s13g_violation_detected to ImmutableEventLog."""
        if self._event_log is None:
            return ""

        event_type = "au_s13g_violation_detected"
        payload = {
            "violation_id": violation_id,
            "entity_id": entity_id,
            "interference_type": interference_type,
            "severity": severity,
            "estimated_penalty_aud": estimated_penalty_aud,
            "detected_at": detected_at,
        }

        return self._event_log.append_event(
            trace_id=trace_id,
            turn_number=0,
            sequence=0,
            event_type=event_type,
            payload=payload,
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id="obexgate",
        )

    def _emit_assessment_event(
        self,
        entity_id: str,
        total_violations: int,
        total_penalty: int,
        highest_severity: str,
        oaic_notified: bool,
        assessed_at: str,
        trace_id: str,
    ) -> str:
        """Emit au_s13g_penalty_assessed to ImmutableEventLog."""
        if self._event_log is None:
            return ""

        event_type = "au_s13g_penalty_assessed"
        payload = {
            "entity_id": entity_id,
            "total_violations": total_violations,
            "total_estimated_penalty_aud": total_penalty,
            "highest_severity": highest_severity,
            "oaic_notified": oaic_notified,
            "assessed_at": assessed_at,
        }

        return self._event_log.append_event(
            trace_id="",
            turn_number=0,
            sequence=0,
            event_type=event_type,
            payload=payload,
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id="obexgate",
        )


# ---------------------------------------------------------------------------
# Module-Level Convenience Functions
# ---------------------------------------------------------------------------

_engine_instance: Optional[S13GAssessmentEngine] = None


def _get_engine(
    control_writer: Optional["ControlViolationWriter"] = None,
) -> S13GAssessmentEngine:
    """Get or create the module-level S13GAssessmentEngine singleton."""
    global _engine_instance
    if _engine_instance is None:
        _engine_instance = S13GAssessmentEngine(
            event_log=_get_event_log(),
            control_writer=control_writer,
        )
    return _engine_instance


def detect_s13g_violation(
    entity_id: str,
    interference_type: str,
    severity: str,
    description: str,
    estimated_penalty_aud: int,
    *,
    trace_id: str = "",
    control_writer: Optional["ControlViolationWriter"] = None,
) -> S13GViolationRecord:
    """
    Convenience function: detect and record a s13G civil penalty violation.

    Uses a module-level engine singleton.  See S13GAssessmentEngine.detect_violation
    for parameter documentation.
    """
    engine = _get_engine(control_writer=control_writer)
    return engine.detect_violation(
        entity_id=entity_id,
        interference_type=interference_type,
        severity=severity,
        description=description,
        estimated_penalty_aud=estimated_penalty_aud,
        trace_id=trace_id,
    )


def assess_s13g_entity(
    entity_id: str,
    *,
    trace_id: str = "",
    control_writer: Optional["ControlViolationWriter"] = None,
) -> S13GAssessmentRecord:
    """
    Convenience function: assess total s13G civil penalty exposure for an entity.

    Uses a module-level engine singleton.  See S13GAssessmentEngine.assess_entity
    for parameter documentation.
    """
    engine = _get_engine(control_writer=control_writer)
    return engine.assess_entity(
        entity_id=entity_id,
        trace_id=trace_id,
    )


def get_s13g_violations(
    entity_id: Optional[str] = None,
) -> List[S13GViolationRecord]:
    """
    Convenience function: retrieve s13G violations.

    Uses a module-level engine singleton.  See S13GAssessmentEngine.get_violations
    for parameter documentation.
    """
    engine = _get_engine()
    return engine.get_violations(entity_id=entity_id)


def get_s13g_assessment(
    entity_id: str,
) -> Optional[S13GAssessmentRecord]:
    """
    Convenience function: retrieve s13G assessment for an entity.

    Uses a module-level engine singleton.  See S13GAssessmentEngine.get_assessment
    for parameter documentation.
    """
    engine = _get_engine()
    return engine.get_assessment(entity_id=entity_id)


# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------


def _get_event_log():
    """Get the ImmutableEventLog instance if available."""
    try:
        from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

        from pathlib import Path
        import os

        root = os.environ.get("INNERLIGHT_ROOT", "")
        if root:
            log_path = Path(root) / "runtime_state" / "event_log.jsonl"
        else:
            log_path = Path(__file__).resolve().parents[3] / "runtime_state" / "event_log.jsonl"

        if log_path.parent.exists():
            return ImmutableEventLog(log_path, enable_crypto=False)
    except Exception:  # pragma: no cover
        pass  # pragma: no cover
    return None
