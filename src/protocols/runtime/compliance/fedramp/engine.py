"""
WQ-UNI-3083 — FedRAMP Assessment Engine.

Provides FedRAMPAssessmentEngine for assessing compliance against NIST SP 800-53
controls within FedRAMP Low/Moderate/High baselines, with cross-reference
mapping to SOC 2, ISO 27001, and NIST CSF, and ControlViolationWriter
integration for detected control gaps.

Design follows PCIDSSEngine (pci_dss/mapper.py) and ISO27001Mapper
(iso_27001/mapper.py) patterns.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from src.protocols.runtime.compliance.fedramp.controls import (
    CONTROLS_BY_ID,
    get_controls_for_baseline,
)
from src.protocols.runtime.compliance.fedramp.cross_reference import (
    ALL_CROSS_REFERENCES,
    FedRAMPCrossReferenceEngine,
)
from src.protocols.runtime.compliance.fedramp.schema import (
    FedRAMPAssessmentResult,
    FedRAMPBaseline,
    FedRAMPControl,
    FedRAMPControlStatus,
    FedRAMPPackageType,
)

# Attempt to import ControlViolationWriter for integration.
# Graceful degradation if the dependency path is unavailable (e.g. in tests).
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationRecord,
        ControlViolationWriter,
        canonical_incident_emit,
    )
    _WRITER_AVAILABLE = True
except ImportError:
    _WRITER_AVAILABLE = False
    ControlViolationRecord = None  # type: ignore[assignment]


def _determine_overall_status(
    assessments: Tuple[Tuple[FedRAMPControl, FedRAMPControlStatus], ...],
) -> str:
    """
    Determine overall compliance status from individual control assessments.

    Rules:
      - Any NOT_SATISFIED -> "not_satisfied"
      - Any PARTIALLY_SATISFIED -> "partially_satisfied"
      - Any NOT_ASSESSED -> "not_assessed"
      - Otherwise -> "satisfied"
    """
    overall = "satisfied"
    for _ctrl, status in assessments:
        if status == FedRAMPControlStatus.NOT_SATISFIED:
            return "not_satisfied"
        if status == FedRAMPControlStatus.PARTIALLY_SATISFIED:
            overall = "partially_satisfied"
        if (
            status == FedRAMPControlStatus.NOT_ASSESSED
            and overall == "satisfied"
        ):
            overall = "not_assessed"
    return overall


def _detect_gaps(
    assessments: Tuple[Tuple[FedRAMPControl, FedRAMPControlStatus], ...],
) -> Tuple[FedRAMPControl, ...]:
    """
    Detect controls that have unsatisfied or not-assessed status.

    Returns:
        Tuple of FedRAMPControl entries that constitute gaps.
    """
    return tuple(
        ctrl
        for ctrl, status in assessments
        if status
        in (
            FedRAMPControlStatus.NOT_SATISFIED,
            FedRAMPControlStatus.NOT_ASSESSED,
            FedRAMPControlStatus.PARTIALLY_SATISFIED,
        )
    )


# ---------------------------------------------------------------------------
# FedRAMPAssessmentEngine
# ---------------------------------------------------------------------------


class FedRAMPAssessmentEngine:
    """
    FedRAMP assessment engine for NIST SP 800-53 control compliance.

    Provides:
      - assess():             Full FedRAMP assessment for a given baseline
      - assess_control():     Single control assessment
      - get_cross_references():  Cross-reference lookup via FedRAMPCrossReferenceEngine
      - detect_gaps():        Detect unsatisfied/not-assessed controls
      - generate_report():    Generate full FedRAMPAssessmentResult

    ControlViolationWriter integration:
      - Gaps detected during assess() emit ControlViolationRecord via the writer.
      - If no writer is configured, no crash occurs -- assessment still completes.
    """

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine=None,
    ) -> None:
        """
        Initialize the FedRAMP assessment engine.

        Args:
            control_writer: Optional ControlViolationWriter for emitting
                            violation events when control gaps are detected.
        """
        self._controls: Dict[str, FedRAMPControl] = dict(CONTROLS_BY_ID)
        self._cross_ref_engine = FedRAMPCrossReferenceEngine()
        self._writer = control_writer
        self._incident_engine = incident_engine

    # ------------------------------------------------------------------
    # Assessment
    # ------------------------------------------------------------------

    def assess(
        self,
        system_id: str = "fedramp-surface",
        *,
        baseline: FedRAMPBaseline = FedRAMPBaseline.MODERATE,
        package_type: FedRAMPPackageType = FedRAMPPackageType.PROVISIONAL_AUTHORIZATION,
        control_assessments: Optional[
            Tuple[Tuple[FedRAMPControl, FedRAMPControlStatus], ...]
        ] = None,
        provider_name: str = "InnerLight",
    ) -> FedRAMPAssessmentResult:
        """
        Run a full FedRAMP control assessment for the given baseline.

        Args:
            system_id:          Identifier of the system under assessment.
            baseline:           FedRAMP baseline (Low/Moderate/High).
            package_type:       FedRAMP authorization package type.
            control_assessments:  Optional pre-defined control->status pairs.
                                If None, all controls for the baseline are
                                treated as NOT_ASSESSED.
            provider_name:      Legal name of the organisation being assessed.

        Returns:
            A FedRAMPAssessmentResult with all assessed controls,
            cross-references, and detected gaps.
        """
        assessed_at = datetime.now(timezone.utc).isoformat()

        # Resolve baseline controls if no assessments provided
        if control_assessments is None:
            baseline_controls = get_controls_for_baseline(baseline.value)
            control_assessments = tuple(
                (ctrl, FedRAMPControlStatus.NOT_ASSESSED)
                for ctrl in baseline_controls
            )

        # Determine overall status
        overall_status = _determine_overall_status(control_assessments)

        # Detect gaps
        gaps = _detect_gaps(control_assessments)

        # Emit violations for gaps
        if gaps and self._writer:
            self._emit_control_gap_violation(gaps, assessed_at)

        return FedRAMPAssessmentResult(
            assessment_id=str(uuid.uuid4()),
            system_id=system_id,
            package_type=package_type,
            baseline=baseline,
            control_assessments=control_assessments,
            cross_references=ALL_CROSS_REFERENCES,
            overall_status=overall_status,
            assessed_at=assessed_at,
            provider_name=provider_name,
        )

    def assess_control(
        self,
        control_id: str,
        status: FedRAMPControlStatus = FedRAMPControlStatus.NOT_ASSESSED,
    ) -> Tuple[FedRAMPControl, FedRAMPControlStatus]:
        """
        Assess a single FedRAMP/NIST control.

        Args:
            control_id: NIST SP 800-53 control identifier (e.g. "AC-1").
            status:     Assessment status to assign.

        Returns:
            A (control, status) tuple.

        Raises:
            KeyError: If control_id is not in the catalogue.
        """
        if control_id not in self._controls:
            raise KeyError(
                f"Unknown FedRAMP/NIST control_id: {control_id!r}. "
                f"Known controls: {sorted(self._controls.keys())}"
            )
        return (self._controls[control_id], status)

    # ------------------------------------------------------------------
    # Cross-references
    # ------------------------------------------------------------------

    def get_cross_references(
        self,
        control_id: str,
        target_framework: Optional[str] = None,
    ) -> Tuple:
        """
        Look up cross-references for a FedRAMP/NIST control.

        Args:
            control_id:       NIST SP 800-53 control identifier.
            target_framework: Optional filter by framework name.

        Returns:
            Tuple of FedRAMPCrossReference entries.
        """
        return self._cross_ref_engine.lookup(
            control_id=control_id, target_framework=target_framework
        )

    def get_all_cross_references(
        self,
        control_id: str,
    ) -> Dict[str, list]:
        """
        Return all cross-references for a control_id grouped by framework.

        Args:
            control_id: NIST SP 800-53 control identifier.

        Returns:
            Dict mapping target_framework -> list of FedRAMPCrossReference.
        """
        return self._cross_ref_engine.get_all_references(control_id=control_id)

    # ------------------------------------------------------------------
    # Gap detection
    # ------------------------------------------------------------------

    def detect_gaps(
        self,
        control_assessments: Tuple[
            Tuple[FedRAMPControl, FedRAMPControlStatus], ...
        ],
    ) -> Tuple[FedRAMPControl, ...]:
        """
        Detect controls that are not satisfied or not assessed.

        Args:
            control_assessments: Tuple of (control, status) pairs.

        Returns:
            Tuple of FedRAMPControl entries that constitute gaps.
        """
        return _detect_gaps(control_assessments)

    # ------------------------------------------------------------------
    # Report generation
    # ------------------------------------------------------------------

    def generate_report(
        self,
        system_id: str = "fedramp-surface",
        *,
        baseline: FedRAMPBaseline = FedRAMPBaseline.MODERATE,
        package_type: FedRAMPPackageType = FedRAMPPackageType.PROVISIONAL_AUTHORIZATION,
        provider_name: str = "InnerLight",
    ) -> FedRAMPAssessmentResult:
        """
        Generate a complete FedRAMP assessment report.

        Alias for assess() with default not_assessed controls.
        """
        return self.assess(
            system_id=system_id,
            baseline=baseline,
            package_type=package_type,
            provider_name=provider_name,
        )

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------

    def list_controls(self) -> Tuple[FedRAMPControl, ...]:
        """Return all controls in the catalogue."""
        return tuple(self._controls.values())

    def get_control_count(self) -> int:
        """Return the total number of controls in the catalogue."""
        return len(self._controls)

    # ------------------------------------------------------------------
    # ControlViolationWriter integration
    # ------------------------------------------------------------------

    def _emit_control_gap_violation(
        self,
        gaps: Tuple[FedRAMPControl, ...],
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for FedRAMP control gaps."""
        if not _WRITER_AVAILABLE or self._writer is None:
            return

        gap_ids = ", ".join(g.control_id for g in gaps)
        record = ControlViolationRecord(
            control_id="UCL-003",
            rule_id="fedramp-control-gap",
            actor_id="fedramp-assessment-engine",
            violation_type="fedramp_control_gap_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis=(
                "role_descriptions.md: Engineering section -- owns implementation; "
                f"FedRAMP control gaps detected on {gap_ids}"
            ),
        )
        trace_id = f"fedramp-violation-{uuid.uuid4().hex[:8]}"
        payload = {
            "control_id": record.control_id,
            "rule_id": record.rule_id,
            "actor_id": record.actor_id,
            "violation_type": record.violation_type,
            "detected_at": record.detected_at,
            "blocked": record.blocked,
            "consequence_owner": record.consequence_owner,
            "accountable_role": record.accountable_role,
            "ownership_basis": record.ownership_basis,
            "source": "runtime.compliance",
        }
        self._writer._emit(
            payload=payload,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)


__all__ = [
    "FedRAMPAssessmentEngine",
]
