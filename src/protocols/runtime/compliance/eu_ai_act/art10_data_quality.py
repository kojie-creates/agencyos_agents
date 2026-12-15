"""
WQ-UNI-175 — EU AI Act Article 10 Data Quality ControlViolationRecord Emission.

Implements EU AI Act Article 10 data quality obligations for high-risk AI systems.
Emits ControlViolationRecord via ControlViolationWriter when a data quality
violation is detected.

Governed artifact — do not modify without architectural review.

Article 10 requires that training, validation, and testing data used by high-risk
AI systems meets declared quality metrics (completeness, accuracy, representativeness).
Violations are emitted as eu_ai_act_art10_data_quality_violation.

WQ-UNI-175 design reference: team/handoffs/WQ-UNI-175_architect_design.md §5
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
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

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore


# ---------------------------------------------------------------------------
# Core types — frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DataQualityAssessment:
    """
    Immutable record of a data quality assessment for a dataset.

    Fields:
        dataset_id:          Identifier of the dataset assessed.
        quality_metric_gap: Which metric failed (completeness, accuracy, etc.).
        measured_value:     Actual measured value of the quality metric.
        threshold:         Required threshold for compliance.
        compliant:         True if all quality metrics are satisfied.
        detected_at:       ISO8601 UTC timestamp of detection.
    """
    dataset_id: str
    quality_metric_gap: str
    measured_value: Optional[float]
    threshold: float
    compliant: bool
    detected_at: str


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class ART10DataQualityEngine:
    """
    Assesses data quality compliance for high-risk AI systems under EU AI Act Art. 10.

    Responsibilities:
      - assess_dataset_quality(): Assess a dataset against Art. 10 quality requirements.
        Returns True if compliant; emits ControlViolationRecord and returns False if not.
      - assess_quality_metric():  Assess a single quality metric against its threshold.

    Thread-safe. All state is held in the instance; no external persistence.

    WQ-UNI-175 design reference: team/handoffs/WQ-UNI-175_architect_design.md §5
    """

    FRAMEWORK_ID = "EU-AI-ACT"
    CONTROL_ID = "UCL-020"  # Art. 10 data quality control

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._lock = threading.Lock()
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

    def _emit_violation(
        self,
        dataset_id: str,
        quality_metric_gap: str,
        measured_value: Optional[float],
        threshold: float,
        actor_id: str,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for Art. 10 data quality gaps."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id=self.CONTROL_ID,
            rule_id="eu_ai_act_art10",
            actor_id=actor_id,
            violation_type="eu_ai_act_art10_data_quality_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; ART-10 engine emission",
        )
        trace_id = f"art10-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def assess_dataset_quality(
        self,
        dataset_id: str,
        quality_metric_gap: str,
        measured_value: Optional[float],
        threshold: float,
        actor_id: str,
    ) -> bool:
        """
        Assess whether a dataset satisfies Art. 10 quality requirements.

        Returns True if the dataset meets the quality threshold (compliant).
        Returns False and emits a ControlViolationRecord if quality is below threshold.

        Args:
            dataset_id:          Identifier of the dataset being assessed.
            quality_metric_gap:  Which quality metric failed
                                     (e.g. "completeness", "accuracy", "representativeness").
            measured_value:      Observed/measured value for this quality metric (or None).
            threshold:           Required minimum threshold for compliance.
            actor_id:            System or actor that generated the violation.

        Returns:
            True if compliant; False if a violation was detected and emitted.
        """
        with self._lock:
            detected_at = datetime.now(timezone.utc).isoformat()

        # Determine compliance: measured_value >= threshold (higher is better)
        # If measured_value is None, treat as non-compliant
        if measured_value is None:
            non_compliant = True
        else:
            non_compliant = measured_value < threshold

        if non_compliant and self._control_writer:
            self._emit_violation(
                dataset_id=dataset_id,
                quality_metric_gap=quality_metric_gap,
                measured_value=measured_value,
                threshold=threshold,
                actor_id=actor_id,
                detected_at=detected_at,
            )

        return not non_compliant

    def assess_quality_metric(
        self,
        dataset_id: str,
        metric_name: str,
        measured_value: float,
        threshold: float,
        lower_is_better: bool = False,
        actor_id: str = "",
    ) -> bool:
        """
        Assess a single quality metric against its declared threshold.

        Args:
            dataset_id:       Identifier of the dataset being assessed.
            metric_name:       Name of the quality metric (e.g. "completeness").
            measured_value:    Observed/measured value for this metric.
            threshold:        Required threshold for compliance.
            lower_is_better:   When True, compliance requires measured <= threshold.
            actor_id:          System or actor that generated the violation.

        Returns:
            True if the metric meets the requirement; False if not.
        """
        with self._lock:
            detected_at = datetime.now(timezone.utc).isoformat()

        if lower_is_better:
            non_compliant = measured_value > threshold
        else:
            non_compliant = measured_value < threshold

        if non_compliant:
            if self._control_writer:
                self._emit_violation(
                    dataset_id=dataset_id,
                    quality_metric_gap=metric_name,
                    measured_value=measured_value,
                    threshold=threshold,
                    actor_id=actor_id or dataset_id,
                    detected_at=detected_at,
                )
            return False
        return True