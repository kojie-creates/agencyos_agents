"""
WQ-UNI-3454 — NIST AI RMF Me2.11 Fairness Measurement.

Implements the fairness measurement domain model for the Measure function of
NIST AI Risk Management Framework (AI RMF), subcategory Me2.11.

UCL control: UCL-3454
Regulatory basis: NIST AI RMF (2023), Measure 2.11 (fairness / bias evaluation)
"""

from __future__ import annotations

import enum
import math
import threading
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
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore


# ---------------------------------------------------------------------------
# Module constants
# ---------------------------------------------------------------------------

NIST_SUBCATEGORY = "Me2.11"
DISPARATE_IMPACT_THRESHOLD = 0.8  # 80% rule


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class ProtectedClass(str, enum.Enum):
    AGE = "age"
    GENDER = "gender"
    RACE = "race"
    RELIGION = "religion"
    DISABILITY = "disability"
    NATIONAL_ORIGIN = "national_origin"
    SEXUAL_ORIENTATION = "sexual_orientation"


class DisparityMetric(str, enum.Enum):
    DISPARATE_IMPACT_RATIO = "disparate_impact_ratio"
    EQUAL_OPPORTUNITY_DIFF = "equal_opportunity_diff"
    DEMOGRAPHIC_PARITY_DIFF = "demographic_parity_diff"


# ---------------------------------------------------------------------------
# Dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FairnessMeasurement:
    """
    A single fairness measurement for one (system_id, protected_class, metric).

    Frozen for determinism; equality and hashing follow field values.
    """
    measurement_id: str
    system_id: str
    protected_class: ProtectedClass
    metric: DisparityMetric
    value: float
    sample_size: int
    computed_at: str
    nist_subcategory: str
    threshold_violation: bool

    def to_dict(self) -> dict:
        return {
            "measurement_id": self.measurement_id,
            "system_id": self.system_id,
            "protected_class": self.protected_class.value,
            "metric": self.metric.value,
            "value": self.value,
            "sample_size": self.sample_size,
            "computed_at": self.computed_at,
            "nist_subcategory": self.nist_subcategory,
            "threshold_violation": self.threshold_violation,
        }


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class FairnessEngine:
    """
    Thread-safe in-memory engine for recording NIST AI RMF Me2.11 fairness
    measurements. Optionally emits ControlViolationRecord when disparate-impact
    ratio falls below the 80% rule.
    """

    FRAMEWORK_ID = "NIST-AI-RMF"

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine=None,
    ) -> None:
        self._lock = threading.Lock()
        self._measurements: List[FairnessMeasurement] = []
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def record_measurement(
        self,
        system_id: str,
        protected_class: ProtectedClass,
        metric: DisparityMetric,
        value: float,
        sample_size: int,
        computed_at: Optional[str] = None,
    ) -> FairnessMeasurement:
        if not isinstance(protected_class, ProtectedClass):
            raise TypeError("protected_class must be a ProtectedClass enum instance")
        if not isinstance(metric, DisparityMetric):
            raise TypeError("metric must be a DisparityMetric enum instance")
        if sample_size < 1:
            raise ValueError("sample_size must be >= 1")
        if not math.isfinite(value):
            raise ValueError("value must be a finite float (no NaN or inf)")

        ts = computed_at if computed_at is not None else datetime.now(timezone.utc).isoformat()
        threshold_violation = (
            metric == DisparityMetric.DISPARATE_IMPACT_RATIO
            and value < DISPARATE_IMPACT_THRESHOLD
        )

        measurement = FairnessMeasurement(
            measurement_id=uuid.uuid4().hex,
            system_id=system_id,
            protected_class=protected_class,
            metric=metric,
            value=value,
            sample_size=sample_size,
            computed_at=ts,
            nist_subcategory=NIST_SUBCATEGORY,
            threshold_violation=threshold_violation,
        )

        with self._lock:
            self._measurements.append(measurement)

        if threshold_violation and self._control_writer:
            self._emit_violation(system_id=system_id, detected_at=ts)

        return measurement

    def recent_measurements(
        self,
        system_id: Optional[str] = None,
        limit: int = 50,
    ) -> list[FairnessMeasurement]:
        with self._lock:
            data = list(self._measurements)
        if system_id is not None:
            data = [m for m in data if m.system_id == system_id]
        # Newest first, then apply limit
        data.reverse()
        if limit < 0:
            limit = 0
        return data[:limit]

    def _emit_violation(self, system_id: str, detected_at: str) -> None:
        record = ControlViolationRecord(
            control_id="UCL-3454",
            rule_id="nist-rmf-fairness-disparate-impact",
            actor_id=system_id,
            violation_type="nist_rmf_fairness_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis=(
                "role_descriptions.md: Engineering §Owns — implementation; "
                "FairnessEngine emission"
            ),
        )
        trace_id = f"fairness-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)
