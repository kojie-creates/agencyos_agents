# WQ-UNI-451
"""
SOC 2 Confidentiality C1 — Confidential Information Identification Engine.

Implements SOC 2 Confidentiality criterion C1:
  C1 — Policies and Procedures for Identifying and Classifying Confidential
       Information: The entity has controls in place to identify, classify,
       and inventory confidential information assets.

Admissibility rules enforced:
  1. asset_id must be non-empty — no anonymous assets accepted.
  2. classification_label must be non-empty — unlabelled data is a violation.
  3. policy_documented must be True — undocumented policy is a violation.
  4. inventory_current must be True — stale inventory is a violation.
  5. All outputs are deterministic given identical inputs.
  6. Violation events are emitted via ControlViolationWriter when supplied.

Design constraints:
  - Constructor injection only. No module-level singletons.
  - All timestamps are ISO 8601 UTC.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:  # pragma: no cover
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore


# ---------------------------------------------------------------------------
# Local result type
# ---------------------------------------------------------------------------

@dataclass
class ComplianceResult:
    """Result of a single C1 compliance evaluation."""

    compliant: bool
    reason: str = ""


# ---------------------------------------------------------------------------
# C1 evaluation record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class C1EvaluationRecord:
    """Immutable record of a single C1 asset evaluation."""

    evaluation_id: str
    asset_id: str
    classification_label: str
    policy_documented: bool
    inventory_current: bool
    compliant: bool
    reason: str
    evaluated_at: str


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class ConfidentialityC1Engine:
    """
    Evaluates whether confidential information assets are properly identified
    and classified per SOC 2 Confidentiality criterion C1.

    An asset passes C1 when all of the following hold:
      - asset_id is non-empty
      - classification_label is non-empty
      - policy_documented is True
      - inventory_current is True

    Any failed condition is a SOC2-CONF-C1 violation.

    Args:
        control_writer: Optional ControlViolationWriter for emitting violation
                        events to the ImmutableEventLog.
    """

    CONTROL_ID = "SOC2-CONF-C1"

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine=None,
    ) -> None:
        self._control_writer = control_writer
        self._incident_engine = incident_engine
        self._records: List[C1EvaluationRecord] = []

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def evaluate_asset(
        self,
        asset_id: str,
        classification_label: str,
        policy_documented: bool,
        inventory_current: bool,
    ) -> ComplianceResult:
        """
        Evaluate a single confidential information asset for C1 compliance.

        Args:
            asset_id:             Unique identifier for the data asset.
            classification_label: Assigned classification label (e.g. "Confidential").
                                  Must be non-empty.
            policy_documented:    True if an identification/classification policy
                                  is formally documented for this asset type.
            inventory_current:    True if the asset appears in a current, reviewed
                                  confidential information inventory.

        Returns:
            ComplianceResult with compliant flag and reason string.

        Violation conditions (any one triggers a violation):
            - asset_id is empty
            - classification_label is empty or whitespace
            - policy_documented is False
            - inventory_current is False
        """
        result = self._run_checks(
            asset_id=asset_id,
            classification_label=classification_label,
            policy_documented=policy_documented,
            inventory_current=inventory_current,
        )

        record = C1EvaluationRecord(
            evaluation_id=str(uuid.uuid4()),
            asset_id=asset_id,
            classification_label=classification_label,
            policy_documented=policy_documented,
            inventory_current=inventory_current,
            compliant=result.compliant,
            reason=result.reason,
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )
        self._records.append(record)

        if not result.compliant:
            self._emit_violation(asset_id=asset_id, reason=result.reason)

        return result

    def list_evaluations(self) -> List[C1EvaluationRecord]:
        """Return a copy of all evaluation records."""
        return list(self._records)

    def compliant_count(self) -> int:
        """Return the number of compliant evaluations."""
        return sum(1 for r in self._records if r.compliant)

    def violation_count(self) -> int:
        """Return the number of non-compliant evaluations."""
        return sum(1 for r in self._records if not r.compliant)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _run_checks(
        self,
        asset_id: str,
        classification_label: str,
        policy_documented: bool,
        inventory_current: bool,
    ) -> ComplianceResult:
        if not asset_id or not asset_id.strip():
            return ComplianceResult(
                compliant=False,
                reason="asset_id must not be empty",
            )
        if not classification_label or not classification_label.strip():
            return ComplianceResult(
                compliant=False,
                reason="classification_label must not be empty",
            )
        if not policy_documented:
            return ComplianceResult(
                compliant=False,
                reason="policy not documented for confidential information identification",
            )
        if not inventory_current:
            return ComplianceResult(
                compliant=False,
                reason="confidential information inventory is not current",
            )
        return ComplianceResult(compliant=True, reason="")

    def _emit_violation(self, asset_id: str, reason: str) -> None:
        """Emit a ControlViolationRecord when a C1 violation is detected."""
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return

        record = ControlViolationRecord(
            control_id=self.CONTROL_ID,
            rule_id="soc2-confidentiality-c1-identification",
            actor_id=asset_id,
            violation_type="confidential_information_identification_violation",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "role_descriptions.md: Engineering owns SOC 2 Confidentiality C1 "
                "gate implementation; SOC2-CONF-C1 fires when a data asset lacks "
                "a classification label, documented policy, or current inventory entry"
            ),
        )
        trace_id = f"soc2-conf-c1-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)
