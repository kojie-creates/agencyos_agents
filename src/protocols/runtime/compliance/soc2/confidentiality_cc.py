# WQ-UNI-451
"""
SOC 2 Confidentiality CC — Wrapper aggregating C1 + C2.

Aggregates the SOC 2 Confidentiality surface across both criteria:
  C1 — Confidential Information Identification (ConfidentialityC1Engine)
  C2 — Secure Disposal of Confidential Information (DisposalEngine)

This wrapper provides a single evaluatable SOC 2 Confidentiality surface.
Callers interact with C1 evaluation through this class; C2 disposal operations
are performed directly on the injected DisposalEngine.

Control ID: SOC2-CONF-CC

Design constraints:
  - Constructor injection only. No module-level singletons.
  - C2 is covered by the existing DisposalEngine (runtime/compliance/secure_disposal/).
  - C1 is evaluated via ConfidentialityC1Engine (this package).
  - All timestamps are ISO 8601 UTC.

Usage::

    from src.protocols.runtime.compliance.soc2.confidentiality_c1 import ConfidentialityC1Engine
    from src.protocols.runtime.compliance.soc2.confidentiality_cc import ConfidentialityCC
    from src.protocols.runtime.compliance.secure_disposal.engine import DisposalEngine

    c1 = ConfidentialityC1Engine(control_writer=writer)
    cc = ConfidentialityCC(c1_engine=c1, disposal_engine=disposal_engine)

    result = cc.evaluate_identification(
        asset_id="asset-001",
        classification_label="Confidential",
        policy_documented=True,
        inventory_current=True,
    )
    report = cc.generate_report()
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

from src.protocols.runtime.compliance.soc2.confidentiality_c1 import (
    ComplianceResult,
    ConfidentialityC1Engine,
    C1EvaluationRecord,
)

try:
    from src.protocols.runtime.compliance.secure_disposal.engine import DisposalEngine
    _DISPOSAL_AVAILABLE = True
except ImportError:  # pragma: no cover
    _DISPOSAL_AVAILABLE = False
    DisposalEngine = None  # type: ignore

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
# Report dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ConfidentialityCCReport:
    """
    Immutable report of the full SOC 2 Confidentiality surface evaluation.

    Attributes:
        report_id:          Unique identifier for this report.
        generated_at:       ISO 8601 UTC timestamp when the report was generated.
        c1_evaluations:     Tuple of all C1 evaluation records.
        c1_compliant_count: Number of compliant C1 evaluations.
        c1_violation_count: Number of non-compliant C1 evaluations.
        c2_covered:         True when a DisposalEngine was supplied (C2 in scope).
        overall_compliant:  True when no C1 violations exist and C2 is covered.
    """

    report_id: str
    generated_at: str
    c1_evaluations: tuple
    c1_compliant_count: int
    c1_violation_count: int
    c2_covered: bool
    overall_compliant: bool


# ---------------------------------------------------------------------------
# Wrapper engine
# ---------------------------------------------------------------------------

class ConfidentialityCC:
    """
    SOC 2 Confidentiality CC wrapper aggregating C1 identification and C2 disposal.

    C1 — Confidential information identification and classification.
         Evaluated through this class via evaluate_identification().

    C2 — Secure disposal of confidential information.
         Evaluated via the injected DisposalEngine (runtime/compliance/secure_disposal/).
         Callers invoke disposal operations directly on disposal_engine; this
         wrapper tracks its presence for report generation.

    Args:
        c1_engine:       ConfidentialityC1Engine instance (required).
        disposal_engine: DisposalEngine instance for C2 coverage (optional;
                         when None, C2 is marked as not covered in reports).
        control_writer:  Optional ControlViolationWriter for emitting CC-level
                         violation events to the ImmutableEventLog.
    """

    CONTROL_ID = "SOC2-CONF-CC"

    def __init__(
        self,
        c1_engine: ConfidentialityC1Engine,
        disposal_engine: Optional["DisposalEngine"] = None,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine=None,
    ) -> None:
        self._c1 = c1_engine
        self._disposal = disposal_engine
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    # ------------------------------------------------------------------
    # C1 delegation
    # ------------------------------------------------------------------

    def evaluate_identification(
        self,
        asset_id: str,
        classification_label: str,
        policy_documented: bool,
        inventory_current: bool,
    ) -> ComplianceResult:
        """
        Evaluate a confidential information asset for C1 compliance.

        Delegates entirely to the injected ConfidentialityC1Engine.

        Args:
            asset_id:             Unique identifier for the data asset.
            classification_label: Assigned classification label.
            policy_documented:    True if a classification policy is documented.
            inventory_current:    True if asset appears in a current inventory.

        Returns:
            ComplianceResult with compliant flag and reason string.
        """
        result = self._c1.evaluate_asset(
            asset_id=asset_id,
            classification_label=classification_label,
            policy_documented=policy_documented,
            inventory_current=inventory_current,
        )
        if not result.compliant:
            self._emit_cc_violation(asset_id=asset_id, reason=result.reason)
        return result

    # ------------------------------------------------------------------
    # Report
    # ------------------------------------------------------------------

    def generate_report(self) -> ConfidentialityCCReport:
        """
        Generate a ConfidentialityCCReport aggregating C1 and C2 coverage.

        Returns:
            ConfidentialityCCReport — immutable snapshot of the surface state.
        """
        c1_evals: List[C1EvaluationRecord] = self._c1.list_evaluations()
        c1_compliant = self._c1.compliant_count()
        c1_violations = self._c1.violation_count()
        c2_covered = self._disposal is not None

        overall_compliant = (c1_violations == 0) and c2_covered

        return ConfidentialityCCReport(
            report_id=str(uuid.uuid4()),
            generated_at=datetime.now(timezone.utc).isoformat(),
            c1_evaluations=tuple(c1_evals),
            c1_compliant_count=c1_compliant,
            c1_violation_count=c1_violations,
            c2_covered=c2_covered,
            overall_compliant=overall_compliant,
        )

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------

    @property
    def c1_engine(self) -> ConfidentialityC1Engine:
        """Return the underlying C1 engine."""
        return self._c1

    @property
    def disposal_engine(self) -> Optional["DisposalEngine"]:
        """Return the underlying C2 disposal engine, or None."""
        return self._disposal

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _emit_cc_violation(self, asset_id: str, reason: str) -> None:
        """Emit a SOC2-CONF-CC ControlViolationRecord for CC-level tracking."""
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return

        record = ControlViolationRecord(
            control_id=self.CONTROL_ID,
            rule_id="soc2-confidentiality-cc-surface",
            actor_id=asset_id,
            violation_type="confidentiality_cc_surface_violation",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "role_descriptions.md: Engineering owns SOC 2 Confidentiality CC "
                "surface wrapper; SOC2-CONF-CC fires when C1 identification fails "
                "for a data asset under the confidentiality surface"
            ),
        )
        trace_id = f"soc2-conf-cc-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)
