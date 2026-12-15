"""
WQ-UNI-089 — ART-15 Accuracy, Robustness & Cybersecurity Controls (EU AI Act gap).

Implements accuracy measurement, adversarial robustness controls, and
cybersecurity controls to satisfy EU AI Act Article 15. ART-15 requires
high-risk AI systems to achieve appropriate levels of accuracy, robustness,
and cybersecurity, including resilience against attempts to alter system
behaviour.

Depends on: WQ-UNI-011 (EU AI Act gap analysis), WQ-UNI-002 (UCL abstraction)

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in outputs.
  4. Controls with no measured_value are assessed as non-compliant by default
     unless threshold is also None (indicating a qualitative-only control).
  5. All records carry generated_at ISO8601 UTC timestamp.
  6. overall_compliant is True only when ALL registered controls are compliant.
  7. assess_control raises KeyError for unknown control_id — never silently passes.
  8. Built-in controls cover each ControlDomain with at least 2 controls.

Article 15 Coverage:
  ART-15(1)  — Accuracy: appropriate accuracy levels with declared metrics.
  ART-15(2)  — Robustness: resilience to errors, inconsistencies, adversarial inputs.
  ART-15(3)  — Cybersecurity: resilience against unauthorised third-party attacks.
  ART-15(4)  — Resilience: performance continuity under perturbation.

UCL Control cross-reference (WQ-UNI-002):
  UCL-001 — Input Validation Controls (ART-15(3))
  UCL-002 — Authentication and Access Controls (ART-15(3))
  UCL-018 — Adversarial Input Detection (ART-15(2), ART-15(3))
"""
# WQ-UNI-089

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional

# Import control violation writer from WQ-UNI-169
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
# Control Domain Enumeration
# ---------------------------------------------------------------------------

class ControlDomain(str, enum.Enum):
    """
    Domain classification for ART-15 controls.

    Maps to the distinct obligations under EU AI Act Article 15:
      ACCURACY         — ART-15(1): appropriate accuracy levels.
      ROBUSTNESS       — ART-15(2): resilience to errors and inconsistencies.
      CYBERSECURITY    — ART-15(3): protection against third-party attacks.
      RESILIENCE       — ART-15(4): performance continuity under perturbation.
      BIAS_MONITORING  — ART-15(1)/(2): ongoing monitoring for accuracy drift and
                         bias that affects robustness guarantees.
    """
    ACCURACY = "accuracy"
    ROBUSTNESS = "robustness"
    CYBERSECURITY = "cybersecurity"
    RESILIENCE = "resilience"
    BIAS_MONITORING = "bias_monitoring"


# ---------------------------------------------------------------------------
# Core types — all frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ART15Control:
    """
    An individual ART-15 compliance control.

    Fields:
        control_id:       Unique identifier for this control (e.g. "ACC-001").
        domain:           ControlDomain classifying the ART-15 sub-obligation.
        requirement:      Human-readable description of the obligation.
        measured_value:   Observed/measured value for this control (or None if
                          not yet assessed or qualitative).
        threshold:        Boundary value (or None for qualitative controls).
                          Interpretation depends on lower_is_better.
        compliant:        True if the control satisfies its requirement.
                          For quantitative controls:
                            lower_is_better=False: measured_value >= threshold
                            lower_is_better=True:  measured_value <= threshold
                          For qualitative controls (threshold is None): set
                          explicitly by the caller.
        article_ref:      The specific Article 15 sub-clause this control
                          satisfies (e.g. "ART-15(1)", "ART-15(3)").
        lower_is_better:  When True, compliance requires measured_value <=
                          threshold (e.g. error rates, bias differentials).
                          Defaults to False (higher is better).
    """
    control_id: str
    domain: ControlDomain
    requirement: str
    measured_value: Optional[float]
    threshold: Optional[float]
    compliant: bool
    article_ref: str
    lower_is_better: bool = False

    def to_dict(self) -> dict:
        return {
            "control_id": self.control_id,
            "domain": self.domain.value,
            "requirement": self.requirement,
            "measured_value": self.measured_value,
            "threshold": self.threshold,
            "compliant": self.compliant,
            "article_ref": self.article_ref,
            "lower_is_better": self.lower_is_better,
        }


@dataclass(frozen=True)
class ART15ComplianceReport:
    """
    A point-in-time compliance report for a system against ART-15 controls.

    Fields:
        system_id:          Identifier of the system being assessed.
        controls:           List of ART15Control instances assessed.
        overall_compliant:  True only if every control in controls is compliant.
        generated_at:       ISO8601 UTC timestamp when this report was generated.
    """
    system_id: str
    controls: List[ART15Control]
    overall_compliant: bool
    generated_at: str

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "controls": [c.to_dict() for c in self.controls],
            "overall_compliant": self.overall_compliant,
            "generated_at": self.generated_at,
        }

    def controls_by_domain(self, domain: ControlDomain) -> List[ART15Control]:
        """Return all controls for a given ControlDomain."""
        return [c for c in self.controls if c.domain == domain]

    def non_compliant_controls(self) -> List[ART15Control]:
        """Return all controls that are not compliant."""
        return [c for c in self.controls if not c.compliant]


# ---------------------------------------------------------------------------
# Built-in control definitions
# ---------------------------------------------------------------------------

def _build_default_controls() -> List[ART15Control]:
    """
    Return the canonical set of built-in ART-15 controls.

    Each ControlDomain has at least 2 controls. All are initialised without
    measured_value (pending assessment). Quantitative controls default to
    non-compliant until assessed.
    """
    return [
        # -----------------------------------------------------------------
        # ACCURACY — ART-15(1)
        # -----------------------------------------------------------------
        ART15Control(
            control_id="ACC-001",
            domain=ControlDomain.ACCURACY,
            requirement=(
                "The system achieves a declared accuracy metric (e.g. F1 score) "
                "of at least the threshold specified for its intended use case, "
                "measured on a representative validation dataset."
            ),
            measured_value=None,
            threshold=0.85,
            compliant=False,
            article_ref="ART-15(1)",
        ),
        ART15Control(
            control_id="ACC-002",
            domain=ControlDomain.ACCURACY,
            requirement=(
                "Accuracy metrics are declared in the technical documentation "
                "and include confidence intervals, test dataset provenance, and "
                "any known performance limitations."
            ),
            measured_value=None,
            threshold=None,  # qualitative — must be set explicitly
            compliant=False,
            article_ref="ART-15(1)",
        ),
        ART15Control(
            control_id="ACC-003",
            domain=ControlDomain.ACCURACY,
            requirement=(
                "Error rates on out-of-distribution inputs are measured and "
                "remain below the declared maximum error rate threshold."
            ),
            measured_value=None,
            threshold=0.10,  # error rate must be <= 10 %
            compliant=False,
            article_ref="ART-15(1)",
            lower_is_better=True,
        ),

        # -----------------------------------------------------------------
        # ROBUSTNESS — ART-15(2)
        # -----------------------------------------------------------------
        ART15Control(
            control_id="ROB-001",
            domain=ControlDomain.ROBUSTNESS,
            requirement=(
                "The system maintains acceptable performance when exposed to "
                "noisy or corrupted inputs, as measured by performance degradation "
                "ratio under synthetic corruption benchmarks."
            ),
            measured_value=None,
            threshold=0.90,  # must retain >= 90 % of baseline performance
            compliant=False,
            article_ref="ART-15(2)",
        ),
        ART15Control(
            control_id="ROB-002",
            domain=ControlDomain.ROBUSTNESS,
            requirement=(
                "Adversarial perturbation tests (e.g. FGSM, PGD) show the "
                "system's accuracy does not degrade below the adversarial "
                "robustness threshold under bounded perturbations (eps <= 0.03)."
            ),
            measured_value=None,
            threshold=0.70,
            compliant=False,
            article_ref="ART-15(2)",
        ),
        ART15Control(
            control_id="ROB-003",
            domain=ControlDomain.ROBUSTNESS,
            requirement=(
                "The system includes input validation controls (UCL-001) that "
                "detect and reject inputs outside the declared operational design "
                "domain before inference is performed."
            ),
            measured_value=None,
            threshold=None,  # qualitative — UCL-001 presence check
            compliant=False,
            article_ref="ART-15(2)",
        ),

        # -----------------------------------------------------------------
        # CYBERSECURITY — ART-15(3)
        # -----------------------------------------------------------------
        ART15Control(
            control_id="CYB-001",
            domain=ControlDomain.CYBERSECURITY,
            requirement=(
                "Authentication and access controls (UCL-002) prevent "
                "unauthorised third parties from accessing model weights, "
                "training data, or inference APIs."
            ),
            measured_value=None,
            threshold=None,  # qualitative — UCL-002 presence check
            compliant=False,
            article_ref="ART-15(3)",
        ),
        ART15Control(
            control_id="CYB-002",
            domain=ControlDomain.CYBERSECURITY,
            requirement=(
                "Adversarial input detection controls (UCL-018) are active and "
                "achieve a detection rate above the threshold for known "
                "model-inversion and data-poisoning attack patterns."
            ),
            measured_value=None,
            threshold=0.95,
            compliant=False,
            article_ref="ART-15(3)",
        ),
        ART15Control(
            control_id="CYB-003",
            domain=ControlDomain.CYBERSECURITY,
            requirement=(
                "Security penetration testing covering model-specific attack "
                "surfaces (prompt injection, model extraction, membership "
                "inference) is performed at least annually and findings are "
                "tracked to remediation."
            ),
            measured_value=None,
            threshold=None,  # qualitative
            compliant=False,
            article_ref="ART-15(3)",
        ),

        # -----------------------------------------------------------------
        # RESILIENCE — ART-15(4)
        # -----------------------------------------------------------------
        ART15Control(
            control_id="RES-001",
            domain=ControlDomain.RESILIENCE,
            requirement=(
                "The system's performance under perturbation scenarios (data "
                "distribution shift, feature dropout) remains within the declared "
                "resilience tolerance as measured by performance retention ratio."
            ),
            measured_value=None,
            threshold=0.80,
            compliant=False,
            article_ref="ART-15(4)",
        ),
        ART15Control(
            control_id="RES-002",
            domain=ControlDomain.RESILIENCE,
            requirement=(
                "Fallback and fail-safe mechanisms are defined and tested: "
                "the system transitions to a safe state or defers to human "
                "oversight when confidence scores fall below the minimum "
                "operational confidence threshold."
            ),
            measured_value=None,
            threshold=None,  # qualitative
            compliant=False,
            article_ref="ART-15(4)",
        ),

        # -----------------------------------------------------------------
        # BIAS_MONITORING — ART-15(1)/(2)
        # -----------------------------------------------------------------
        ART15Control(
            control_id="BIA-001",
            domain=ControlDomain.BIAS_MONITORING,
            requirement=(
                "Demographic parity difference across protected attribute groups "
                "is monitored continuously and remains below the declared "
                "fairness threshold."
            ),
            measured_value=None,
            threshold=0.05,  # max acceptable demographic parity difference
            compliant=False,
            article_ref="ART-15(1)",
            lower_is_better=True,
        ),
        ART15Control(
            control_id="BIA-002",
            domain=ControlDomain.BIAS_MONITORING,
            requirement=(
                "Accuracy drift monitoring is active: model performance is "
                "re-evaluated at each deployment gate and compared against "
                "baseline; a drift alert is triggered when performance degrades "
                "beyond the declared drift threshold."
            ),
            measured_value=None,
            threshold=0.05,  # max acceptable accuracy drift from baseline
            compliant=False,
            article_ref="ART-15(2)",
            lower_is_better=True,
        ),
        ART15Control(
            control_id="BIA-003",
            domain=ControlDomain.BIAS_MONITORING,
            requirement=(
                "Post-deployment monitoring reports covering accuracy and "
                "fairness metrics are produced at a frequency commensurate "
                "with system risk level and shared with notified body where "
                "required."
            ),
            measured_value=None,
            threshold=None,  # qualitative
            compliant=False,
            article_ref="ART-15(1)",
        ),
    ]


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class ART15Engine:
    """
    Orchestrates registration, assessment, and reporting of ART-15 controls.

    Built-in controls for each ControlDomain are loaded at construction time.
    Additional controls may be registered via register_control(). Controls are
    immutable once stored — assessment produces a new ART15Control instance.

    Thread safety: all mutations are protected by an internal lock.

    Methods:
        register_control(control):              Add or replace a control by ID.
        assess_control(control_id, measured_value) -> ART15Control:
            Update a control's measured_value and recompute compliance.
        generate_report(system_id) -> ART15ComplianceReport:
            Produce a point-in-time compliance snapshot.
    """

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._lock = threading.Lock()
        self._controls: Dict[str, ART15Control] = {}
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()
        for control in _build_default_controls():
            self._controls[control.control_id] = control

    def _emit_violation(
        self,
        system_id: str,
        non_compliant_controls: List[ART15Control],
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for ART-15 compliance gaps."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-018",
            rule_id="art15-compliance-gap",
            actor_id=system_id,
            violation_type="art15_accuracy_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; ART-15 engine emission",
        )
        trace_id = f"art15-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def register_control(self, control: ART15Control) -> None:
        """
        Register or replace a control by control_id.

        If a control with the same control_id already exists it is replaced.
        The control is stored as-is — no recomputation of compliant is performed
        on registration; the caller is responsible for setting compliant correctly.

        Args:
            control: The ART15Control to register.
        """
        with self._lock:
            self._controls[control.control_id] = control

    # ------------------------------------------------------------------
    # Assessment
    # ------------------------------------------------------------------

    def assess_control(
        self, control_id: str, measured_value: float
    ) -> ART15Control:
        """
        Assess a quantitative control against its threshold.

        Looks up the control by control_id, assigns measured_value, and
        recomputes compliant:
          - If threshold is not None: compliant = (measured_value >= threshold)
          - If threshold is None: compliant is set to True (caller-supplied
            measurement satisfies a qualitative control by assertion).

        The assessed control replaces the stored control atomically.

        Args:
            control_id:     The ID of the control to assess.
            measured_value: The measured/observed value for this control.

        Returns:
            The updated ART15Control with compliant recomputed.

        Raises:
            KeyError: If control_id is not registered.
        """
        with self._lock:
            if control_id not in self._controls:
                raise KeyError(
                    f"ART15Engine: unknown control_id '{control_id}'. "
                    "Register the control before assessing it."
                )
            existing = self._controls[control_id]

            if existing.threshold is not None:
                if existing.lower_is_better:
                    compliant = measured_value <= existing.threshold
                else:
                    compliant = measured_value >= existing.threshold
            else:
                # Qualitative control: receiving any measured_value asserts
                # the operator has satisfied the requirement.
                compliant = True

            updated = ART15Control(
                control_id=existing.control_id,
                domain=existing.domain,
                requirement=existing.requirement,
                measured_value=measured_value,
                threshold=existing.threshold,
                compliant=compliant,
                article_ref=existing.article_ref,
                lower_is_better=existing.lower_is_better,
            )
            self._controls[control_id] = updated
            return updated

    # ------------------------------------------------------------------
    # Reporting
    # ------------------------------------------------------------------

    def generate_report(self, system_id: str) -> ART15ComplianceReport:
        """
        Generate a point-in-time ART-15 compliance report.

        Snapshots all registered controls. overall_compliant is True only if
        every control is compliant.

        Args:
            system_id: Identifier of the AI system being assessed.

        Returns:
            ART15ComplianceReport with a stable list of controls and
            overall_compliant flag.
        """
        with self._lock:
            controls = list(self._controls.values())

        overall_compliant = all(c.compliant for c in controls)
        generated_at = datetime.now(timezone.utc).isoformat()

        report = ART15ComplianceReport(
            system_id=system_id,
            controls=controls,
            overall_compliant=overall_compliant,
            generated_at=generated_at,
        )

        # Emit control violation when non-compliant
        if not overall_compliant and self._control_writer:
            non_compliant = [c for c in controls if not c.compliant]
            self._emit_violation(system_id, non_compliant, generated_at)

        return report

    # ------------------------------------------------------------------
    # Convenience accessors
    # ------------------------------------------------------------------

    def get_control(self, control_id: str) -> ART15Control:
        """
        Return a control by ID.

        Raises:
            KeyError: If control_id is not registered.
        """
        with self._lock:
            if control_id not in self._controls:
                raise KeyError(
                    f"ART15Engine: unknown control_id '{control_id}'."
                )
            return self._controls[control_id]

    def list_controls(self) -> List[ART15Control]:
        """Return all registered controls as a list."""
        with self._lock:
            return list(self._controls.values())
