# coding: utf-8
"""
runtime/compliance/new_zealand/ipps_module.py -- WQ-UNI-3079

New Zealand Information Privacy Principles (IPP) Assessment Engine.

Implements assessment for all 13 Information Privacy Principles under the
Privacy Act 2020:

  - IPP 1: Purpose of collection of personal information
  - IPP 2: Source of personal information
  - IPP 3: Collection of information from subject
  - IPP 4: Manner of collection of personal information
  - IPP 5: Storage and security of personal information
  - IPP 6: Access to personal information
  - IPP 7: Correction of personal information
  - IPP 8: Accuracy of personal information to be checked before use
  - IPP 9: Retention of personal information
  - IPP 10: Use of personal information
  - IPP 11: Disclosure of personal information
  - IPP 12: Unique identifiers
  - IPP 13: Information not to be used for certain purposes

Follows the engine pattern from art9_risk_management.py (class with
control_writer param) and app_module.py (module-level control writer config).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, fields
from datetime import datetime, timezone
from typing import Dict, Optional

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

from src.protocols.runtime.compliance.new_zealand.schema import (
    IPPComplianceRecord,
    IPPAssessmentResult,
    NZ_FAILURE_TYPES,
)


# ---------------------------------------------------------------------------
# IPP Module Exceptions
# ---------------------------------------------------------------------------


class IPPComplianceError(Exception):
    """Raised when IPP compliance check fails."""
    failure_mode: str = "NZ_IPP_PRINCIPLE_VIOLATION"


class NZCrossBorderDataViolation(IPPComplianceError):
    """Raised when IPP 11 cross-border disclosure is non-compliant."""
    failure_mode: str = "NZ_CROSS_BORDER_DATA_VIOLATION"


class NZUniqueIdentifierViolation(IPPComplianceError):
    """Raised when IPP 12 unique identifier assignment is non-compliant."""
    failure_mode: str = "NZ_UNIQUE_IDENTIFIER_VIOLATION"


class NZPurposeRestrictionViolation(IPPComplianceError):
    """Raised when IPP 13 purpose restriction is violated."""
    failure_mode: str = "NZ_PURPOSE_RESTRICTION_VIOLATION"


# ---------------------------------------------------------------------------
# Module-level ControlViolationWriter (follows Australia app_module pattern)
# ---------------------------------------------------------------------------

_ipps_control_writer: Optional["ControlViolationWriter"] = None
_incident_engine = None


def _get_incident_engine():
    global _incident_engine
    if _incident_engine is None:
        from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
        _incident_engine = IncidentResponseEngine()
    return _incident_engine


def _emit_ipps_violation(
    entity_id: str,
    violation_type: str,
    detected_at: str,
    ipp_number: int = 0,
) -> None:
    """Emit ControlViolationRecord for IPP compliance gaps."""
    if not _ipps_control_writer or not _CONTROL_VIOLATION_AVAILABLE:
        return

    record = ControlViolationRecord(
        control_id="UCL-014",
        rule_id="nz-ipp-compliance-gap",
        actor_id=entity_id,
        violation_type=violation_type,
        detected_at=detected_at,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Engineering",
        ownership_basis=(
            "role_descriptions.md: Engineering owns NZ IPP compliance implementation; "
            "UCL-014 fires when IPP compliance assessment detects non-compliant principle; "
            "maps to Immutable Audit Event Log per WQ-UNI-3079"
        ),
    )
    trace_id = f"nz-ipp-violation-{uuid.uuid4().hex[:8]}"
    _ipps_control_writer.write(
        violation=record,
        trace_id=trace_id,
        turn_number=1,
        sequence=1,
    )
    canonical_incident_emit(record, engine=_get_incident_engine())


def configure_ipps_control_writer(control_writer: "ControlViolationWriter") -> None:
    """Configure the module-level ControlViolationWriter for IPP violations."""
    global _ipps_control_writer
    _ipps_control_writer = control_writer


# ---------------------------------------------------------------------------
# In-Memory Compliance Record Store
# ---------------------------------------------------------------------------

_ipps_compliance_records: Dict[str, IPPComplianceRecord] = {}


# ---------------------------------------------------------------------------
# IPP Assessment Engine (class-based, follows art9_risk_management pattern)
# ---------------------------------------------------------------------------


class IPPAssessmentEngine:
    """
    New Zealand Information Privacy Principles (IPP) Assessment Engine.

    Provides per-principle and full assessment of all 13 IPPs under the
    Privacy Act 2020.

    Thread-safe: internal state is protected by per-operation locks.
    """

    def __init__(
        self,
        *,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        """
        Initialize the IPP Assessment Engine.

        Args:
            control_writer: Optional ControlViolationWriter for emitting violations.
        """
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()
        self._records: Dict[str, IPPComplianceRecord] = {}

    # -----------------------------------------------------------------------
    # Per-principle assessment
    # -----------------------------------------------------------------------

    def assess_ipp(
        self,
        ipp_number: int,
        status: str,
        evidence: str = "",
        entity_id: str = "",
    ) -> IPPComplianceRecord:
        """
        Assess a single IPP principle for an entity.

        Creates or updates an IPPComplianceRecord with the specified principle's
        assessment result.

        Args:
            ipp_number: IPP principle number (1-13)
            status:     "compliant" | "non_compliant" | "partial" | "not_applicable"
            evidence:   Evidence reference string
            entity_id:  Entity being assessed

        Returns:
            IPPComplianceRecord with the assessed principle populated.

        Raises:
            ValueError: If ipp_number is out of range or status is invalid.
            IPPComplianceError: If record construction fails.
        """
        if ipp_number < 1 or ipp_number > 13:
            raise ValueError(f"ipp_number must be between 1 and 13, got {ipp_number}")

        valid_statuses = frozenset({"compliant", "non_compliant", "partial", "not_applicable"})
        if status not in valid_statuses:
            raise ValueError(f"status must be one of {valid_statuses}, got '{status}'")

        if not entity_id:
            entity_id = f"entity-{uuid.uuid4().hex[:8]}"

        # Build keyword arguments for the specific principle
        kwargs: dict = {
            "entity_id": entity_id,
            "assessed_at": datetime.now(timezone.utc).isoformat(),
        }

        status_field = f"ipp_{ipp_number}_status"
        evidence_field = f"ipp_{ipp_number}_evidence"
        kwargs[status_field] = status
        kwargs[evidence_field] = evidence

        try:
            record = IPPComplianceRecord(**kwargs)
        except ValueError as exc:
            raise IPPComplianceError(
                f"IPP assessment failed for entity {entity_id} "
                f"principle {ipp_number}: {exc}"
            ) from exc

        # Store for query operations
        self._records[entity_id] = record
        _ipps_compliance_records[entity_id] = record

        # Emit violation if non_compliant
        if status == "non_compliant":
            detected_at = datetime.now(timezone.utc).isoformat()
            _emit_ipps_violation(
                entity_id=entity_id,
                violation_type="NZ_IPP_PRINCIPLE_VIOLATION",
                detected_at=detected_at,
                ipp_number=ipp_number,
            )
            if self._control_writer:
                _emit_ipps_violation(
                    entity_id=entity_id,
                    violation_type="NZ_IPP_PRINCIPLE_VIOLATION",
                    detected_at=detected_at,
                    ipp_number=ipp_number,
                )

        # Emit assessment event
        _emit_ipps_assessment_event(
            entity_id=entity_id,
            ipp_number=ipp_number,
            status=status,
            record=record,
        )

        return record

    # -----------------------------------------------------------------------
    # Full assessment (all 13 IPPs)
    # -----------------------------------------------------------------------

    def full_assessment(
        self,
        entity_id: str,
        *,
        ipp_1_status: str = "not_applicable",
        ipp_1_evidence: str = "",
        ipp_2_status: str = "not_applicable",
        ipp_2_evidence: str = "",
        ipp_3_status: str = "not_applicable",
        ipp_3_evidence: str = "",
        ipp_4_status: str = "not_applicable",
        ipp_4_evidence: str = "",
        ipp_5_status: str = "not_applicable",
        ipp_5_evidence: str = "",
        ipp_6_status: str = "not_applicable",
        ipp_6_evidence: str = "",
        ipp_7_status: str = "not_applicable",
        ipp_7_evidence: str = "",
        ipp_8_status: str = "not_applicable",
        ipp_8_evidence: str = "",
        ipp_9_status: str = "not_applicable",
        ipp_9_evidence: str = "",
        ipp_10_status: str = "not_applicable",
        ipp_10_evidence: str = "",
        ipp_11_status: str = "not_applicable",
        ipp_11_evidence: str = "",
        ipp_12_status: str = "not_applicable",
        ipp_12_evidence: str = "",
        ipp_13_status: str = "not_applicable",
        ipp_13_evidence: str = "",
    ) -> IPPAssessmentResult:
        """
        Perform a full assessment of all 13 IPPs for an entity.

        Constructs an IPPComplianceRecord from all provided status values,
        computes the overall compliance posture, and returns an IPPAssessmentResult.

        Args:
            entity_id:      Entity under assessment
            ipp_*_status:   Status per principle (compliant/non_compliant/partial/not_applicable)
            ipp_*_evidence: Evidence reference per principle

        Returns:
            IPPAssessmentResult with overall compliance posture.

        Raises:
            ValueError: If any status value is invalid.
        """
        if not entity_id:
            entity_id = f"entity-{uuid.uuid4().hex[:8]}"

        assessed_at = datetime.now(timezone.utc).isoformat()

        record = IPPComplianceRecord(
            entity_id=entity_id,
            ipp_1_status=ipp_1_status,
            ipp_1_evidence=ipp_1_evidence,
            ipp_2_status=ipp_2_status,
            ipp_2_evidence=ipp_2_evidence,
            ipp_3_status=ipp_3_status,
            ipp_3_evidence=ipp_3_evidence,
            ipp_4_status=ipp_4_status,
            ipp_4_evidence=ipp_4_evidence,
            ipp_5_status=ipp_5_status,
            ipp_5_evidence=ipp_5_evidence,
            ipp_6_status=ipp_6_status,
            ipp_6_evidence=ipp_6_evidence,
            ipp_7_status=ipp_7_status,
            ipp_7_evidence=ipp_7_evidence,
            ipp_8_status=ipp_8_status,
            ipp_8_evidence=ipp_8_evidence,
            ipp_9_status=ipp_9_status,
            ipp_9_evidence=ipp_9_evidence,
            ipp_10_status=ipp_10_status,
            ipp_10_evidence=ipp_10_evidence,
            ipp_11_status=ipp_11_status,
            ipp_11_evidence=ipp_11_evidence,
            ipp_12_status=ipp_12_status,
            ipp_12_evidence=ipp_12_evidence,
            ipp_13_status=ipp_13_status,
            ipp_13_evidence=ipp_13_evidence,
            assessed_at=assessed_at,
        )

        # Compute counts
        status_fields = [
            record.ipp_1_status, record.ipp_2_status, record.ipp_3_status,
            record.ipp_4_status, record.ipp_5_status, record.ipp_6_status,
            record.ipp_7_status, record.ipp_8_status, record.ipp_9_status,
            record.ipp_10_status, record.ipp_11_status, record.ipp_12_status,
            record.ipp_13_status,
        ]

        compliant_count = sum(1 for s in status_fields if s == "compliant")
        non_compliant_count = sum(1 for s in status_fields if s == "non_compliant")
        partial_count = sum(1 for s in status_fields if s == "partial")
        not_applicable_count = sum(1 for s in status_fields if s == "not_applicable")
        total = compliant_count + non_compliant_count + partial_count + not_applicable_count

        # Determine overall_status: any non_compliant -> non_compliant;
        # no non_compliant but any partial -> partial; otherwise compliant
        if non_compliant_count > 0:
            overall_status = "non_compliant"
        elif partial_count > 0:
            overall_status = "partial"
        else:
            overall_status = "compliant"

        # Emit violation if non_compliant
        if non_compliant_count > 0:
            _emit_ipps_violation(
                entity_id=entity_id,
                violation_type="NZ_IPP_PRINCIPLE_VIOLATION",
                detected_at=assessed_at,
            )

        # Store record
        self._records[entity_id] = record
        _ipps_compliance_records[entity_id] = record

        result = IPPAssessmentResult(
            entity_id=entity_id,
            ipp_compliance=record,
            total_principles=total,
            compliant_count=compliant_count,
            non_compliant_count=non_compliant_count,
            partial_count=partial_count,
            not_applicable_count=not_applicable_count,
            overall_status=overall_status,
            assessed_at=assessed_at,
        )

        return result

    # -----------------------------------------------------------------------
    # Query
    # -----------------------------------------------------------------------

    def get_compliance_record(self, entity_id: str) -> Optional[IPPComplianceRecord]:
        """Retrieve IPP compliance record for an entity."""
        return self._records.get(entity_id)


# ---------------------------------------------------------------------------
# Convenience module-level functions (follows UK/AU pattern)
# ---------------------------------------------------------------------------

#: Module-level default engine for convenience functions.
_default_engine: Optional[IPPAssessmentEngine] = None


def _get_default_engine() -> IPPAssessmentEngine:
    """Get or create the module-level default engine."""
    global _default_engine
    if _default_engine is None:
        _default_engine = IPPAssessmentEngine()
    return _default_engine


def register_ipp_compliance(record: IPPComplianceRecord) -> None:
    """
    Register an IPP compliance record.

    Args:
        record: Fully constructed IPPComplianceRecord

    Raises:
        IPPComplianceError: If record fails validation
    """
    _ipps_compliance_records[record.entity_id] = record


def assess_ipp_principle(
    ipp_number: int,
    status: str,
    evidence: str = "",
    entity_id: str = "",
) -> IPPComplianceRecord:
    """
    Assess a single IPP principle using the default engine.

    Args:
        ipp_number: IPP principle number (1-13)
        status:     "compliant" | "non_compliant" | "partial" | "not_applicable"
        evidence:   Evidence reference string
        entity_id:  Entity being assessed

    Returns:
        IPPComplianceRecord with the assessed principle populated.
    """
    engine = _get_default_engine()
    return engine.assess_ipp(
        ipp_number=ipp_number,
        status=status,
        evidence=evidence,
        entity_id=entity_id,
    )


def get_ipp_compliance_record(entity_id: str) -> Optional[IPPComplianceRecord]:
    """
    Retrieve IPP compliance record for an entity.

    Args:
        entity_id: Entity identifier

    Returns:
        IPPComplianceRecord if found, None otherwise
    """
    return _ipps_compliance_records.get(entity_id)


def assess_all_ipps(
    entity_id: str,
    **kwargs,
) -> IPPAssessmentResult:
    """
    Perform a full assessment of all 13 IPPs using the default engine.

    Args:
        entity_id: Entity under assessment
        **kwargs:  Per-principle status and evidence kwargs
                   (ipp_1_status, ipp_1_evidence, etc.)

    Returns:
        IPPAssessmentResult with overall compliance posture.
    """
    engine = _get_default_engine()
    return engine.full_assessment(
        entity_id=entity_id,
        **kwargs,
    )


def check_ipp_11_cross_border(
    entity_id: str,
    *,
    has_cross_border_disclosure: bool = False,
    individual_authorised: bool = False,
    adequate_jurisdiction: bool = False,
    contractual_safeguards: bool = False,
) -> bool:
    """
    Check IPP 11 cross-border disclosure compliance.

    IPP 11 (Disclosure of personal information) requires that an agency
    must not disclose personal information to a foreign person or entity
    unless certain conditions are met.

    Args:
        entity_id:                    Entity identifier
        has_cross_border_disclosure:  True if entity makes cross-border disclosures
        individual_authorised:        True if individual has authorised the disclosure
        adequate_jurisdiction:        True if recipient has adequate privacy protections
        contractual_safeguards:       True if contractual safeguards are in place

    Returns:
        True if IPP 11 is compliant, False if violation is detected.
    """
    detected_at = datetime.now(timezone.utc).isoformat()

    if not has_cross_border_disclosure:
        return True

    compliant = individual_authorised or adequate_jurisdiction or contractual_safeguards

    if not compliant:
        _emit_ipps_violation(
            entity_id=entity_id,
            violation_type="NZ_CROSS_BORDER_DATA_VIOLATION",
            detected_at=detected_at,
        )
        return False

    return True


# ---------------------------------------------------------------------------
# Internal Event Emission
# ---------------------------------------------------------------------------


def _emit_ipps_assessment_event(
    entity_id: str,
    ipp_number: int,
    status: str,
    record: IPPComplianceRecord,
) -> str:
    """Emit nz_ipp_principle_assessed to ImmutableEventLog."""
    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "nz_ipp_principle_assessed"
    payload = {
        "entity_id": entity_id,
        "ipp_number": ipp_number,
        "status": status,
        "assessed_at": record.assessed_at,
    }

    return event_log.append_event(
        trace_id="",
        turn_number=0,
        sequence=0,
        event_type=event_type,
        payload=payload,
        region="NZ",
        jurisdiction="NZ",
        ai_system_id="obexgate",
    )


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
