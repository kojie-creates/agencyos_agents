"""
NIS2 Supply Chain Enforcement Engine — WQ-UNI-428.

Enforces supply chain security obligations under NIS2 Directive (EU) 2022/2555,
Article 21 requirements for security measures and incident reporting across
the supply chain.

Required element coverage per Article 21:
  - SUPPLIER_RISK_ASSESSMENT: Risk assessment of suppliers
  - CONTRACTUAL_SECURITY_REQUIREMENTS: Binding security terms in contracts
  - INCIDENT_NOTIFICATION: Supplier incident notification obligations
  - AUDIT_RIGHTS: Right to audit supplier security practices
  - SUBCONTRACTOR_APPROVAL: Approval process for subcontractors

UCL control: UCL-038 (nis2_supply_chain_violation)

Usage::

    engine = NIS2SupplyChainEngine()

    report = engine.generate_report(
        system_id="sys-001",
        supplier_assessments={
            SupplyChainElement.SUPPLIER_RISK_ASSESSMENT: True,
            SupplyChainElement.CONTRACTUAL_SECURITY_REQUIREMENTS: True,
            SupplyChainElement.INCIDENT_NOTIFICATION: True,
            SupplyChainElement.AUDIT_RIGHTS: False,
            SupplyChainElement.SUBCONTRACTOR_APPROVAL: True,
        },
    )
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Optional

from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine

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


class SupplyChainElement(str, enum.Enum):
    """
    Enumeration of required supply chain security elements under NIS2 Article 21.

    Every NIS2SupplyChainReport must have all elements marked present=True
    to be considered compliant.
    """
    SUPPLIER_RISK_ASSESSMENT = "supplier_risk_assessment"
    CONTRACTUAL_SECURITY_REQUIREMENTS = "contractual_security_requirements"
    INCIDENT_NOTIFICATION = "incident_notification"
    AUDIT_RIGHTS = "audit_rights"
    SUBCONTRACTOR_APPROVAL = "subcontractor_approval"


_ALL_ELEMENTS: frozenset[SupplyChainElement] = frozenset(SupplyChainElement)


class NIS2SupplyChainError(ValueError):
    """Raised when supply chain report has one or more missing elements."""


@dataclass(frozen=True)
class NIS2SupplyChainReport:
    """
    Supply chain compliance report for a system under NIS2 Article 21.

    Fields:
        system_id: Unique identifier for the system under assessment.
        elements: Dict mapping each SupplyChainElement to its compliance status.
        complete: True only when all elements are present (True).
        generated_at: ISO8601 UTC timestamp of report generation.
    """
    system_id: str
    elements: Dict[SupplyChainElement, bool]
    complete: bool
    generated_at: str


class NIS2SupplyChainEngine:
    """
    Assembles and validates NIS2 supply chain compliance reports.

    Thread-safe. All state is held in the instance; no external persistence.

    UCL control traceability:
      control_id = "UCL-038"
      violation_type = "nis2_supply_chain_violation"
    """

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
    ) -> None:
        self._lock = threading.Lock()
        self._control_writer = control_writer
        self._incident_engine = IncidentResponseEngine()

    def _emit_violation(
        self,
        system_id: str,
        missing_elements: list[SupplyChainElement],
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for NIS2 supply chain gaps."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-038",
            rule_id="nis2-supply-chain-gap",
            actor_id=system_id,
            violation_type="nis2_supply_chain_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; NIS2 supply chain engine emission",
        )
        trace_id = f"nis2-supply-chain-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        canonical_incident_emit(record, engine=self._incident_engine)

    def generate_report(
        self,
        system_id: str,
        supplier_assessments: Dict[SupplyChainElement, bool],
    ) -> NIS2SupplyChainReport:
        """
        Generate a supply chain compliance report for the given system.

        Args:
            system_id: Unique identifier for the system.
            supplier_assessments: Dict mapping each SupplyChainElement to
                                  whether it is present (True) or missing (False).

        Returns:
            NIS2SupplyChainReport (may be incomplete).
        """
        with self._lock:
            generated_at = datetime.now(timezone.utc).isoformat()

            complete = _evaluate_completeness(supplier_assessments)

            report = NIS2SupplyChainReport(
                system_id=system_id,
                elements=dict(supplier_assessments),
                complete=complete,
                generated_at=generated_at,
            )

            if not complete and self._control_writer:
                missing = _find_missing(supplier_assessments)
                self._emit_violation(system_id, missing, generated_at)

            return report

    def check_completeness(self, supplier_assessments: Dict[SupplyChainElement, bool]) -> bool:
        """
        Return True if all SupplyChainElement values are present (True).
        """
        with self._lock:
            return _evaluate_completeness(supplier_assessments)

    def missing_elements(self, supplier_assessments: Dict[SupplyChainElement, bool]) -> list[SupplyChainElement]:
        """
        Return the list of SupplyChainElement values that are not present (False).
        """
        with self._lock:
            return _find_missing(supplier_assessments)


def _evaluate_completeness(
    supplier_assessments: Dict[SupplyChainElement, bool],
) -> bool:
    """Return True only if every SupplyChainElement is present (True)."""
    provided: set[SupplyChainElement] = {
        element for element, present in supplier_assessments.items() if present
    }
    return _ALL_ELEMENTS.issubset(provided)


def _find_missing(
    supplier_assessments: Dict[SupplyChainElement, bool],
) -> list[SupplyChainElement]:
    """Return all SupplyChainElement values that are not present (False)."""
    provided: set[SupplyChainElement] = {
        element for element, present in supplier_assessments.items() if present
    }
    return [e for e in SupplyChainElement if e not in provided]