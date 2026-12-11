"""
Ontario Bill 194 — Children's Data Governance.

WQ-UNI-2968

Net-new module (no upstream wrapper).
Control ID: BILL194-CHILD-DATA
PENDING_PROCLAMATION: True
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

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

from src.protocols.runtime.compliance.canada.ontario.bill_194.schema import OntarioApplicabilityContext

PENDING_PROCLAMATION: bool = True

CONTROL_ID = "BILL194-CHILD-DATA"

# Valid age group identifiers
_AGE_GROUPS = frozenset({"under_13", "13_to_17", "adult"})


@dataclass(frozen=True)
class ComplianceResult:
    """Result of a children's data governance evaluation."""

    compliant: bool
    reason: str = ""


class ChildrensDataGovernanceEngine:
    """
    Bill 194 Children's Data Governance evaluation engine.

    Enforces age-tiered data governance requirements for datasets involving minors.

    Age-tiering (when proclaimed):
      - "under_13": purpose_documented + consent_obtained required
      - "13_to_17": purpose_documented + consent_obtained required
      - "adult": out of scope — always compliant

    Args:
        control_writer — optional ControlViolationWriter for emitting violations.
    """

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine=None,
    ) -> None:
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def evaluate(
        self,
        dataset_id: str,
        data_subject_age_group: str,
        purpose_documented: bool,
        consent_obtained: bool,
        retention_within_limit: bool,
        context: OntarioApplicabilityContext,
    ) -> ComplianceResult:
        """
        Evaluate children's data governance compliance for a dataset.

        Args:
            dataset_id              — Unique identifier for the dataset.
            data_subject_age_group  — "under_13" | "13_to_17" | "adult"
            purpose_documented      — True if purpose is documented.
            consent_obtained        — True if consent has been obtained.
            retention_within_limit  — True if retention is within permitted limit.
            context                 — OntarioApplicabilityContext.

        Returns:
            ComplianceResult with pending_proclamation sentinel when flag is True.
            ComplianceResult(compliant=True) for adult data.
            ComplianceResult with violation details when children's data requirements unmet.
        """
        if PENDING_PROCLAMATION:
            return ComplianceResult(
                compliant=True,
                reason="pending_proclamation: evaluation deferred — children's data governance regulations not yet proclaimed.",
            )

        # Adult data is out of scope
        if data_subject_age_group == "adult":
            return ComplianceResult(
                compliant=True,
                reason="not_in_scope: adult data",
            )

        # For under_13 and 13_to_17: purpose_documented + consent_obtained required
        violations = []
        if not purpose_documented:
            violations.append("purpose not documented")
        if not consent_obtained:
            violations.append("consent not obtained")

        if violations:
            reason = (
                f"BILL194-CHILD-DATA: Dataset '{dataset_id}' (age group: {data_subject_age_group}) "
                f"is non-compliant: {'; '.join(violations)}."
            )
            self._emit_violation(dataset_id, data_subject_age_group, reason)
            return ComplianceResult(compliant=False, reason=reason)

        return ComplianceResult(compliant=True, reason="")

    def _emit_violation(
        self,
        dataset_id: str,
        age_group: str,
        reason: str,
    ) -> None:
        """Emit a ControlViolationRecord when a violation is detected."""
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return

        import uuid
        from datetime import datetime, timezone

        record = ControlViolationRecord(
            control_id=CONTROL_ID,
            rule_id=f"bill194-children-data-{age_group}",
            actor_id=dataset_id,
            violation_type="bill194_childrens_data_governance_violation",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis=(
                "Ontario Bill 194: Children's data requires documented purpose and "
                "consent; age group determines tier of requirements."
            ),
        )
        trace_id = f"bill194-child-data-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine is not None:
            canonical_incident_emit(record, engine=self._incident_engine)
