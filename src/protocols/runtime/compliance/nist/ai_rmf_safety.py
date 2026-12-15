"""
WQ-UNI-3458 — NIST AI RMF Measure 2.6 Safety Evaluation Harness.

Implements the safety evaluation requirements of NIST AI Risk Management
Framework subcategory Measure 2.6 — "AI system is evaluated regularly for
safety risks."

This module provides:
- SafetyDomain enum (PHYSICAL, HEALTH, CHILD_SAFETY, VULNERABLE_POPULATIONS,
  AUTONOMOUS_DECISION, CRITICAL_INFRASTRUCTURE)
- SafetyEvaluation frozen dataclass with field validation
- AIRMFSafetyEngine for registering and querying safety evaluations
- Medical-app integration hook (requires_health_domain_evaluation) with no
  medical-app coupling.

UCL control: UCL-Me2.6
Regulatory basis: NIST AI RMF (2023), Measure 2.6
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, Optional, Tuple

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

NIST_SUBCATEGORY = "Me2.6"
FRAMEWORK_ID = "NIST-AI-RMF"
UCL_CONTROL = "UCL-Me2.6"
EVALUATION_TTL_DAYS = 90
ALLOWED_METHODS = frozenset({"FMEA", "HAZOP", "STPA", "AdversarialRedTeam"})


# ---------------------------------------------------------------------------
# Safety Domain enum
# ---------------------------------------------------------------------------

class SafetyDomain(str, enum.Enum):
    """High-stakes safety domains under NIST AI RMF Me2.6."""

    PHYSICAL = "physical"
    HEALTH = "health"
    CHILD_SAFETY = "child_safety"
    VULNERABLE_POPULATIONS = "vulnerable_populations"
    AUTONOMOUS_DECISION = "autonomous_decision"
    CRITICAL_INFRASTRUCTURE = "critical_infrastructure"


# ---------------------------------------------------------------------------
# Safety Evaluation dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SafetyEvaluation:
    """
    A single safety evaluation record for an AI system in a given domain.

    Fields:
        system_id:            Unique identifier for the AI system evaluated.
        domain:               SafetyDomain category of this evaluation.
        test_suite_ref:       External reference to the test suite or report.
        hazards_identified:   Tuple of identified hazard descriptions (non-empty).
        mitigations_in_place: Tuple of mitigation descriptions (non-empty).
        severity_residual:    Residual severity score in {1,2,3,4,5}.
        evaluation_method:    One of FMEA | HAZOP | STPA | AdversarialRedTeam.
        evaluated_at:         ISO8601 UTC timestamp of evaluation.
        evaluator:            Identifier of the evaluator.
    """
    system_id: str
    domain: SafetyDomain
    test_suite_ref: str
    hazards_identified: Tuple[str, ...]
    mitigations_in_place: Tuple[str, ...]
    severity_residual: int
    evaluation_method: str
    evaluated_at: str
    evaluator: str

    def __post_init__(self) -> None:
        if not self.system_id:
            raise ValueError("system_id must be non-empty")
        if not isinstance(self.domain, SafetyDomain):
            raise TypeError("domain must be a SafetyDomain")
        if not self.test_suite_ref:
            raise ValueError("test_suite_ref must be non-empty")
        if len(self.hazards_identified) == 0:
            raise ValueError("hazards_identified must be non-empty")
        if len(self.mitigations_in_place) == 0:
            raise ValueError("mitigations_in_place must be non-empty")
        if self.severity_residual not in (1, 2, 3, 4, 5):
            raise ValueError("severity_residual must be in 1..5")
        if self.evaluation_method not in ALLOWED_METHODS:
            raise ValueError(
                f"evaluation_method must be in {sorted(ALLOWED_METHODS)}"
            )
        if not self.evaluator:
            raise ValueError("evaluator must be non-empty")

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "domain": self.domain.value,
            "test_suite_ref": self.test_suite_ref,
            "hazards_identified": list(self.hazards_identified),
            "mitigations_in_place": list(self.mitigations_in_place),
            "severity_residual": self.severity_residual,
            "evaluation_method": self.evaluation_method,
            "evaluated_at": self.evaluated_at,
            "evaluator": self.evaluator,
        }


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class AIRMFSafetyEngine:
    """
    Registers and queries SafetyEvaluation records for AI systems under
    NIST AI RMF Me2.6.

    Thread-safe. State held in-memory; no external persistence.
    """

    FRAMEWORK_ID = "NIST-AI-RMF"
    NIST_SUBCATEGORY = "Me2.6"

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine=None,
        clock: Optional[Callable[[], datetime]] = None,
    ) -> None:
        self._lock = threading.Lock()
        self._evaluations: Dict[Tuple[str, SafetyDomain], SafetyEvaluation] = {}
        self._control_writer = control_writer
        self._incident_engine = incident_engine
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    # -- internal emission ------------------------------------------------

    def _emit_violation(
        self,
        system_id: str,
        violation_type: str,
        detected_at: str,
    ) -> None:
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id=UCL_CONTROL,
            rule_id="nist-rmf-me26-safety",
            actor_id=system_id,
            violation_type=violation_type,
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis=(
                "role_descriptions.md: Engineering §Owns — implementation; "
                "Me2.6 safety engine emission"
            ),
        )
        trace_id = f"safety-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    # -- public API -------------------------------------------------------

    def register_safety_evaluation(self, evaluation: SafetyEvaluation) -> None:
        """
        Store evaluation under (system_id, domain). Replaces any prior record
        for the same key. Emits a ControlViolationRecord when
        severity_residual >= 4 (high-severity monitoring signal).
        """
        with self._lock:
            key = (evaluation.system_id, evaluation.domain)
            self._evaluations[key] = evaluation

        if evaluation.severity_residual >= 4:
            self._emit_violation(
                system_id=evaluation.system_id,
                violation_type="nist_rmf_me26_high_residual_severity",
                detected_at=self._clock().isoformat(),
            )

    def latest_evaluation(
        self, system_id: str, domain: SafetyDomain
    ) -> Optional[SafetyEvaluation]:
        """Return the most recent SafetyEvaluation for the key, or None."""
        with self._lock:
            return self._evaluations.get((system_id, domain))

    def requires_evaluation(self, system_id: str, domain: SafetyDomain) -> bool:
        """
        Return True when no evaluation exists for (system_id, domain), or
        when the most recent evaluation is older than EVALUATION_TTL_DAYS.

        For PHYSICAL or HEALTH domains, emits a ControlViolationRecord when
        the result is True.
        """
        evaluation = self.latest_evaluation(system_id, domain)
        now = self._clock()
        required: bool
        if evaluation is None:
            required = True
        else:
            evaluated_at = datetime.fromisoformat(evaluation.evaluated_at)
            age = now - evaluated_at
            required = age > timedelta(days=EVALUATION_TTL_DAYS)

        if required and domain in (SafetyDomain.PHYSICAL, SafetyDomain.HEALTH):
            self._emit_violation(
                system_id=system_id,
                violation_type="nist_rmf_me26_safety_evaluation_missing",
                detected_at=now.isoformat(),
            )

        return required

    def requires_health_domain_evaluation(self, system_id: str) -> bool:
        """
        Medical-app integration hook. Thin wrapper over requires_evaluation
        for the HEALTH domain. No medical-app coupling.
        """
        return self.requires_evaluation(system_id, SafetyDomain.HEALTH)
