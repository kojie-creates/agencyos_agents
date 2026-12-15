"""
NIS2 Art 21 Risk Management Engine.

Implements evaluation of the ten technical, operational, and organisational
measures mandated by Art 21(2) of Directive (EU) 2022/2555 (NIS2).

Control ID: NIS2-ART21
Violation type: nis2_art21_risk_mgmt_violation
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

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


# Art 21(2) measure labels keyed by measure_id (a–j)
_MEASURE_LABELS: dict[str, str] = {
    "a": "risk analysis and information system security policies",
    "b": "incident handling",
    "c": "business continuity, backup management, disaster recovery, crisis management",
    "d": "supply chain security",
    "e": "security in network and information systems acquisition, development and maintenance",
    "f": "effectiveness assessment of cybersecurity risk-management measures",
    "g": "basic cyber hygiene practices and cybersecurity training",
    "h": "cryptography and encryption policies",
    "i": "human resources security, access control and asset management",
    "j": "multi-factor or continuous authentication",
}

VALID_MEASURE_IDS = frozenset(_MEASURE_LABELS)


@dataclass
class ComplianceResult:
    """Result of a compliance evaluation."""

    compliant: bool
    reason: str = ""


@dataclass(frozen=True)
class NIS2RiskMgmtRecord:
    """Immutable aggregate result for a full Art 21(2) evaluation."""

    entity_id: str
    measures_present: dict  # key=measure_id (a-j), value=bool
    overall_compliant: bool
    violations: tuple
    evaluated_at: str  # ISO8601 UTC


class NIS2RiskManagementEngine:
    """
    Evaluates entities against NIS2 Art 21 risk management requirements.

    Art 21(1) requires appropriate technical, operational and organisational
    measures to manage risks to network and information systems. Art 21(2)
    specifies ten mandatory measure categories (a–j).

    Args:
        control_writer: Optional ControlViolationWriter for emitting
                        violation events to the ImmutableEventLog.
    """

    CONTROL_ID = "NIS2-ART21"

    def __init__(self, control_writer: Optional["ControlViolationWriter"] = None) -> None:
        self._control_writer = control_writer
        self._incident_engine = IncidentResponseEngine()

    def _emit_violation(self, entity_id: str, measure_id: str, reason: str) -> None:
        """Emit a ControlViolationRecord when a single measure is missing."""
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return

        import uuid

        record = ControlViolationRecord(
            control_id=self.CONTROL_ID,
            rule_id=f"nis2-art21-measure-{measure_id}",
            actor_id=entity_id,
            violation_type="nis2_art21_risk_mgmt_violation",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "role_descriptions.md: Engineering owns NIS2 Art 21 risk management "
                "gate implementation; NIS2-ART21 fires when a mandatory measure "
                "under Directive (EU) 2022/2555 Art 21(2) is not implemented"
            ),
        )
        trace_id = f"nis2-art21-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        canonical_incident_emit(record, engine=self._incident_engine)

    def evaluate_measure(
        self,
        entity_id: str,
        measure_id: str,
        measure_implemented: bool,
    ) -> ComplianceResult:
        """
        Evaluate a single Art 21(2) measure.

        Args:
            entity_id:           Identifier of the entity being evaluated.
            measure_id:          One of "a" through "j" (Art 21(2) sub-clauses).
            measure_implemented: True if the measure is in place.

        Returns:
            ComplianceResult — compliant=True when measure is implemented,
            compliant=False with reason when not. Emits a violation record
            to the ControlViolationWriter when not implemented.

        Raises:
            ValueError: if measure_id is not one of "a"–"j".
        """
        if measure_id not in VALID_MEASURE_IDS:
            raise ValueError(
                f"Invalid measure_id {measure_id!r}. Must be one of: "
                + ", ".join(sorted(VALID_MEASURE_IDS))
            )

        if not measure_implemented:
            label = _MEASURE_LABELS[measure_id]
            reason = f"Art 21(2)({measure_id}) not implemented: {label}"
            self._emit_violation(entity_id, measure_id, reason)
            return ComplianceResult(compliant=False, reason=reason)

        return ComplianceResult(compliant=True, reason="")

    def evaluate(
        self,
        entity_id: str,
        risk_policy: bool,
        incident_handling: bool,
        business_continuity: bool,
        supply_chain: bool,
        secure_development: bool,
        effectiveness_assessment: bool,
        cyber_hygiene: bool,
        cryptography_policy: bool,
        hr_access_control: bool,
        mfa_deployed: bool,
    ) -> NIS2RiskMgmtRecord:
        """
        Aggregate all ten Art 21(2) measures into a single record.

        Args:
            entity_id:               Identifier for the entity under evaluation.
            risk_policy:             Art 21(2)(a) — risk analysis and info-sec policies.
            incident_handling:       Art 21(2)(b) — incident handling.
            business_continuity:     Art 21(2)(c) — BCM/backup/DR/crisis management.
            supply_chain:            Art 21(2)(d) — supply chain security.
            secure_development:      Art 21(2)(e) — secure acquisition/development/maintenance.
            effectiveness_assessment: Art 21(2)(f) — effectiveness assessment procedures.
            cyber_hygiene:           Art 21(2)(g) — cyber hygiene and training.
            cryptography_policy:     Art 21(2)(h) — cryptography and encryption policies.
            hr_access_control:       Art 21(2)(i) — HR security, access control, asset mgmt.
            mfa_deployed:            Art 21(2)(j) — MFA or continuous authentication.

        Returns:
            NIS2RiskMgmtRecord — frozen, with per-measure map, overall compliance
            flag, tuple of violation reason strings, and ISO8601 UTC timestamp.
        """
        inputs = {
            "a": risk_policy,
            "b": incident_handling,
            "c": business_continuity,
            "d": supply_chain,
            "e": secure_development,
            "f": effectiveness_assessment,
            "g": cyber_hygiene,
            "h": cryptography_policy,
            "i": hr_access_control,
            "j": mfa_deployed,
        }

        violations: list[str] = []
        for measure_id, implemented in inputs.items():
            result = self.evaluate_measure(entity_id, measure_id, implemented)
            if not result.compliant:
                violations.append(result.reason)

        return NIS2RiskMgmtRecord(
            entity_id=entity_id,
            measures_present=dict(inputs),
            overall_compliant=len(violations) == 0,
            violations=tuple(violations),
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )
