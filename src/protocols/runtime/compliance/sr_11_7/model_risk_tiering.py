"""
WQ-UNI-100 — SR 11-7 Model Risk Tiering.

Implements model risk tiering per SR 11-7 Section II (risk proportionality).
Provides a tiering taxonomy (high/medium/low/undetermined) with associated
validation and monitoring requirements.

Depends on:
  - WQ-UNI-013 (US Financial Compliance Layer)
  - WQ-UNI-004 (Model Inventory)

Admissibility rules enforced:
  1. All types are frozen — no mutation after construction.
  2. All enum values are explicit strings — no inference or defaults.
  3. All records carry ISO8601 UTC timestamps.
  4. Tier assignments are deterministic and reproducible.
  5. All tier assignments are traceable and reviewable.

SR 11-7 Section II Risk Proportionality:
  - Validation and monitoring intensity must be proportionate to model risk
  - Higher risk models require more rigorous validation and monitoring
  - Risk tiering must be documented and reviewable
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

# Import control violation writer from WQ-UNI-073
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

# IncidentResponseEngine for canonical incident promotion (WQ-UNI-3171)
try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
    _INCIDENT_ENGINE_AVAILABLE = True
except ImportError:
    _INCIDENT_ENGINE_AVAILABLE = False
    IncidentResponseEngine = None  # type: ignore


# ---------------------------------------------------------------------------
# Shared schema import (cross-harness contract for WQ-UNI-102)
# ---------------------------------------------------------------------------
from src.protocols.runtime.compliance._shared.model_risk_profile import RiskLevel

# ---------------------------------------------------------------------------
# Enumerations (local aliases for ValidationIntensity, MonitoringIntensity only)
# ---------------------------------------------------------------------------


class ValidationIntensity(str, enum.Enum):
    """
    Validation intensity levels mapped to risk tiers.

    Values:
        rigorous    — Comprehensive independent validation required.
        standard    — Standard validation with documentation.
        minimal     — Basic validation with limited documentation.
        pending     — Validation requirements not yet determined.
    """
    RIGOROUS = "rigorous"
    STANDARD = "standard"
    MINIMAL = "minimal"
    PENDING = "pending"


class MonitoringIntensity(str, enum.Enum):
    """
    Monitoring intensity levels mapped to risk tiers.

    Values:
        continuous  — Ongoing real-time monitoring with frequent reviews.
        periodic    — Regular periodic monitoring (e.g., quarterly).
        basic       — Basic monitoring with annual reviews.
        pending     — Monitoring requirements not yet determined.
    """
    CONTINUOUS = "continuous"
    PERIODIC = "periodic"
    BASIC = "basic"
    PENDING = "pending"


# ---------------------------------------------------------------------------
# Frozen dataclasses — Core types
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TierCriteria:
    """
    Immutable criteria defining a risk tier.

    Fields:
        tier_id:            Unique identifier for this tier criteria set.
        risk_level:         The RiskLevel this criteria defines.
        impact_threshold:   Description of impact threshold (e.g., ">$1M loss").
        complexity_level:   Description of model complexity (e.g., "high complexity").
        usage_scope:        Description of usage scope (e.g., "enterprise-wide").
        validation_intensity: Required validation intensity for this tier.
        monitoring_intensity: Required monitoring intensity for this tier.
        review_frequency:   Required review frequency (e.g., "annual", "quarterly").
        defined_at:         ISO8601 UTC timestamp when criteria was defined.
    """
    tier_id: str
    risk_level: RiskLevel
    impact_threshold: str
    complexity_level: str
    usage_scope: str
    validation_intensity: ValidationIntensity
    monitoring_intensity: MonitoringIntensity
    review_frequency: str
    defined_at: str

    def to_dict(self) -> dict:
        return {
            "tier_id": self.tier_id,
            "risk_level": self.risk_level.value,
            "impact_threshold": self.impact_threshold,
            "complexity_level": self.complexity_level,
            "usage_scope": self.usage_scope,
            "validation_intensity": self.validation_intensity.value,
            "monitoring_intensity": self.monitoring_intensity.value,
            "review_frequency": self.review_frequency,
            "defined_at": self.defined_at,
        }


@dataclass(frozen=True)
class ModelRiskTier:
    """
    Immutable record of a model's risk tier assignment.

    Fields:
        assignment_id:      Unique identifier for this assignment (uuid4).
        model_id:           Identifier of the model being tiered.
        model_name:         Human-readable name of the model.
        risk_level:         Assigned RiskLevel.
        criteria_id:        Reference to TierCriteria used for assignment.
        justification:      Written justification for the tier assignment.
        assigned_by:        Identifier of the entity making the assignment.
        recorded_at:        ISO8601 UTC timestamp of assignment.
    """
    assignment_id: str
    model_id: str
    model_name: str
    risk_level: RiskLevel
    criteria_id: str
    justification: str
    assigned_by: str
    recorded_at: str

    def to_dict(self) -> dict:
        return {
            "assignment_id": self.assignment_id,
            "model_id": self.model_id,
            "model_name": self.model_name,
            "risk_level": self.risk_level.value,
            "criteria_id": self.criteria_id,
            "justification": self.justification,
            "assigned_by": self.assigned_by,
            "recorded_at": self.recorded_at,
        }


@dataclass(frozen=True)
class TierRequirements:
    """
    Immutable record of validation and monitoring requirements for a tier.

    Fields:
        tier_id:                Reference to the tier this applies to.
        risk_level:             The RiskLevel these requirements apply to.
        validation_requirements: List of validation requirements for this tier.
        monitoring_requirements: List of monitoring requirements for this tier.
        documentation_requirements: List of documentation requirements.
        review_frequency:       Required review frequency.
        independent_validation: Boolean indicating if independent validation required.
        defined_at:             ISO8601 UTC timestamp when requirements were defined.
    """
    tier_id: str
    risk_level: RiskLevel
    validation_requirements: Tuple[str, ...]
    monitoring_requirements: Tuple[str, ...]
    documentation_requirements: Tuple[str, ...]
    review_frequency: str
    independent_validation: bool
    defined_at: str

    def to_dict(self) -> dict:
        return {
            "tier_id": self.tier_id,
            "risk_level": self.risk_level.value,
            "validation_requirements": list(self.validation_requirements),
            "monitoring_requirements": list(self.monitoring_requirements),
            "documentation_requirements": list(self.documentation_requirements),
            "review_frequency": self.review_frequency,
            "independent_validation": self.independent_validation,
            "defined_at": self.defined_at,
        }


# ---------------------------------------------------------------------------
# In-memory store
# ---------------------------------------------------------------------------

class TierStore:
    """
    In-memory, thread-safe store for tier criteria and model assignments.

    Supports write and lookup by model_id, risk_level, and tier_id.
    No persistence layer — in-memory only, matching the ComplianceStore pattern.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tier_criteria: Dict[str, TierCriteria] = {}
        self._tier_requirements: Dict[str, TierRequirements] = {}
        self._model_assignments: Dict[str, ModelRiskTier] = {}

    # ------------------------------------------------------------------
    # Tier criteria write / read
    # ------------------------------------------------------------------

    def store_tier_criteria(self, criteria: TierCriteria) -> None:
        """Store tier criteria."""
        with self._lock:
            self._tier_criteria[criteria.tier_id] = criteria

    def get_tier_criteria(self, tier_id: str) -> Optional[TierCriteria]:
        """Return tier criteria for the given tier_id."""
        with self._lock:
            return self._tier_criteria.get(tier_id)

    def list_all_tier_criteria(self) -> List[TierCriteria]:
        """Return all tier criteria."""
        with self._lock:
            return list(self._tier_criteria.values())

    # ------------------------------------------------------------------
    # Tier requirements write / read
    # ------------------------------------------------------------------

    def store_tier_requirements(self, requirements: TierRequirements) -> None:
        """Store tier requirements."""
        with self._lock:
            self._tier_requirements[requirements.tier_id] = requirements

    def get_tier_requirements(self, tier_id: str) -> Optional[TierRequirements]:
        """Return tier requirements for the given tier_id."""
        with self._lock:
            return self._tier_requirements.get(tier_id)

    def list_all_tier_requirements(self) -> List[TierRequirements]:
        """Return all tier requirements."""
        with self._lock:
            return list(self._tier_requirements.values())

    # ------------------------------------------------------------------
    # Model assignment write / read
    # ------------------------------------------------------------------

    def store_assignment(self, assignment: ModelRiskTier) -> None:
        """Store a model tier assignment."""
        with self._lock:
            self._model_assignments[assignment.model_id] = assignment

    def get_assignment(self, model_id: str) -> Optional[ModelRiskTier]:
        """Return tier assignment for the given model_id."""
        with self._lock:
            return self._model_assignments.get(model_id)

    def list_all_assignments(self) -> List[ModelRiskTier]:
        """Return all model tier assignments."""
        with self._lock:
            return list(self._model_assignments.values())

    def get_assignments_by_risk_level(self, risk_level: RiskLevel) -> List[ModelRiskTier]:
        """Return all assignments for a given risk level."""
        with self._lock:
            return [
                a for a in self._model_assignments.values()
                if a.risk_level == risk_level
            ]

    def has_assignment(self, model_id: str) -> bool:
        """Return True if the model has a tier assignment."""
        with self._lock:
            return model_id in self._model_assignments


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class ModelRiskTieringEngine:
    """
    Orchestrates model risk tiering per SR 11-7 Section II.

    Responsibilities:
      - define_tier_criteria(): Establish criteria for each risk tier.
      - assign_tier(): Assign a model to a risk tier.
      - get_tier_requirements(): Retrieve validation/monitoring requirements.
      - list_model_tiers(): List all models with their tier assignments.

    All operations write to the provided TierStore.
    All outputs are deterministic and reproducible.
    All records carry ISO8601 UTC timestamps.
    """

    def __init__(
        self,
        store: Optional[TierStore] = None,
        control_writer: Optional["ControlViolationWriter"] = None,
    ) -> None:
        self._store = store or TierStore()
        self._control_writer = control_writer
        self._incident_engine: Optional[IncidentResponseEngine] = (
            IncidentResponseEngine() if _INCIDENT_ENGINE_AVAILABLE else None
        )

    def _write_control_violation(
        self,
        rule_id: str,
        actor_id: str,
        detected_at: str,
    ) -> None:
        """Write a control violation record for risk tiering violations."""
        if not self._control_writer:
            return
        record = ControlViolationRecord(
            control_id="UCL-013",
            rule_id=rule_id,
            actor_id=actor_id,
            violation_type="sr11_7_risk_tiering_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; SR 11-7 tiering engine emission",
        )
        trace_id = f"risk-tier-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine is not None:
            canonical_incident_emit(record, engine=self._incident_engine)

    def _utc_now(self) -> str:
        """Return current UTC timestamp in ISO8601 format."""
        return datetime.now(timezone.utc).isoformat()

    def define_tier_criteria(
        self,
        risk_level: RiskLevel,
        impact_threshold: str,
        complexity_level: str,
        usage_scope: str,
        validation_intensity: ValidationIntensity,
        monitoring_intensity: MonitoringIntensity,
        review_frequency: str,
        tier_id: Optional[str] = None,
    ) -> TierCriteria:
        """
        Define criteria for a risk tier.

        Args:
            risk_level: The RiskLevel this criteria defines.
            impact_threshold: Description of impact threshold.
            complexity_level: Description of model complexity.
            usage_scope: Description of usage scope.
            validation_intensity: Required validation intensity.
            monitoring_intensity: Required monitoring intensity.
            review_frequency: Required review frequency.
            tier_id: Optional explicit tier identifier (uuid4 if not provided).

        Returns:
            A validated TierCriteria record.
        """
        criteria_id = tier_id or str(uuid.uuid4())
        defined_at = self._utc_now()

        criteria = TierCriteria(
            tier_id=criteria_id,
            risk_level=risk_level,
            impact_threshold=impact_threshold,
            complexity_level=complexity_level,
            usage_scope=usage_scope,
            validation_intensity=validation_intensity,
            monitoring_intensity=monitoring_intensity,
            review_frequency=review_frequency,
            defined_at=defined_at,
        )
        self._store.store_tier_criteria(criteria)
        return criteria

    def define_tier_requirements(
        self,
        risk_level: RiskLevel,
        validation_requirements: List[str],
        monitoring_requirements: List[str],
        documentation_requirements: List[str],
        review_frequency: str,
        independent_validation: bool,
        tier_id: Optional[str] = None,
    ) -> TierRequirements:
        """
        Define validation and monitoring requirements for a risk tier.

        Args:
            risk_level: The RiskLevel these requirements apply to.
            validation_requirements: List of validation requirements.
            monitoring_requirements: List of monitoring requirements.
            documentation_requirements: List of documentation requirements.
            review_frequency: Required review frequency.
            independent_validation: Whether independent validation is required.
            tier_id: Optional explicit tier identifier.

        Returns:
            A TierRequirements record.
        """
        requirements_id = tier_id or str(uuid.uuid4())
        defined_at = self._utc_now()

        requirements = TierRequirements(
            tier_id=requirements_id,
            risk_level=risk_level,
            validation_requirements=tuple(validation_requirements),
            monitoring_requirements=tuple(monitoring_requirements),
            documentation_requirements=tuple(documentation_requirements),
            review_frequency=review_frequency,
            independent_validation=independent_validation,
            defined_at=defined_at,
        )
        self._store.store_tier_requirements(requirements)
        return requirements

    def assign_tier(
        self,
        model_id: str,
        model_name: str,
        risk_level: RiskLevel,
        criteria_id: str,
        justification: str,
        assigned_by: str,
        assignment_id: Optional[str] = None,
    ) -> ModelRiskTier:
        """
        Assign a model to a risk tier.

        Args:
            model_id: Identifier of the model being tiered.
            model_name: Human-readable name of the model.
            risk_level: Assigned RiskLevel.
            criteria_id: Reference to TierCriteria used for assignment.
            justification: Written justification for the tier assignment.
            assigned_by: Identifier of the entity making the assignment.
            assignment_id: Optional explicit assignment identifier.

        Returns:
            A ModelRiskTier record.

        Raises:
            ValueError: If criteria_id does not exist in the store.
        """
        # Verify criteria exists
        criteria = self._store.get_tier_criteria(criteria_id)
        if criteria is None:
            detected_at = self._utc_now()
            self._write_control_violation(
                rule_id="sr11-7-tier-criteria-not-found",
                actor_id=assigned_by,
                detected_at=detected_at,
            )
            raise ValueError(f"Tier criteria {criteria_id} not found")

        # Verify risk level matches criteria
        if criteria.risk_level != risk_level:
            detected_at = self._utc_now()
            self._write_control_violation(
                rule_id="sr11-7-tier-risk-level-mismatch",
                actor_id=assigned_by,
                detected_at=detected_at,
            )
            raise ValueError(
                f"Risk level {risk_level.value} does not match "
                f"criteria risk level {criteria.risk_level.value}"
            )

        assignment_id = assignment_id or str(uuid.uuid4())
        recorded_at = self._utc_now()

        assignment = ModelRiskTier(
            assignment_id=assignment_id,
            model_id=model_id,
            model_name=model_name,
            risk_level=risk_level,
            criteria_id=criteria_id,
            justification=justification,
            assigned_by=assigned_by,
            recorded_at=recorded_at,
        )
        self._store.store_assignment(assignment)
        return assignment

    def get_tier_requirements(
        self,
        risk_level: RiskLevel,
    ) -> Optional[TierRequirements]:
        """
        Retrieve validation and monitoring requirements for a risk tier.

        Args:
            risk_level: The RiskLevel to get requirements for.

        Returns:
            TierRequirements for the given risk level, or None if not defined.
        """
        # Find tier requirements by risk_level directly
        all_requirements = self._store.list_all_tier_requirements()
        matching_requirements = [
            r for r in all_requirements if r.risk_level == risk_level
        ]

        if not matching_requirements:
            return None

        # Return the first matching requirements
        return matching_requirements[0]

    def list_model_tiers(self) -> List[ModelRiskTier]:
        """
        List all models with their tier assignments.

        Returns:
            List of ModelRiskTier records for all assigned models.
        """
        return self._store.list_all_assignments()

    def get_model_tier(self, model_id: str) -> Optional[ModelRiskTier]:
        """
        Get the tier assignment for a specific model.

        Args:
            model_id: Identifier of the model.

        Returns:
            ModelRiskTier for the model, or None if not assigned.
        """
        return self._store.get_assignment(model_id)

    def get_models_by_risk_level(self, risk_level: RiskLevel) -> List[ModelRiskTier]:
        """
        Get all models assigned to a specific risk level.

        Args:
            risk_level: The RiskLevel to filter by.

        Returns:
            List of ModelRiskTier records for models at this risk level.
        """
        return self._store.get_assignments_by_risk_level(risk_level)

    def has_undetermined_models(self) -> bool:
        """
        Check if any models have undetermined risk tier.

        Returns:
            True if any models are assigned UNDETERMINED risk level.
        """
        assignments = self.get_models_by_risk_level(RiskLevel.UNDETERMINED)
        return len(assignments) > 0


# ---------------------------------------------------------------------------
# Default tier definitions (SR 11-7 Section II)
# ---------------------------------------------------------------------------

def create_default_tier_criteria(engine: ModelRiskTieringEngine) -> Dict[RiskLevel, TierCriteria]:
    """
    Create default tier criteria per SR 11-7 Section II guidance.

    Args:
        engine: ModelRiskTieringEngine instance.

    Returns:
        Dict mapping RiskLevel to TierCriteria.
    """
    criteria = {}

    # High risk tier
    criteria[RiskLevel.HIGH] = engine.define_tier_criteria(
        risk_level=RiskLevel.HIGH,
        impact_threshold="Potential loss > $10M or material regulatory impact",
        complexity_level="High complexity — novel techniques, multiple inputs",
        usage_scope="Enterprise-wide or customer-facing decisions",
        validation_intensity=ValidationIntensity.RIGOROUS,
        monitoring_intensity=MonitoringIntensity.CONTINUOUS,
        review_frequency="quarterly",
    )

    # Medium risk tier
    criteria[RiskLevel.MEDIUM] = engine.define_tier_criteria(
        risk_level=RiskLevel.MEDIUM,
        impact_threshold="Potential loss $1M-$10M or moderate operational impact",
        complexity_level="Moderate complexity — established techniques",
        usage_scope="Department-level or internal operations",
        validation_intensity=ValidationIntensity.STANDARD,
        monitoring_intensity=MonitoringIntensity.PERIODIC,
        review_frequency="semi-annual",
    )

    # Low risk tier
    criteria[RiskLevel.LOW] = engine.define_tier_criteria(
        risk_level=RiskLevel.LOW,
        impact_threshold="Potential loss < $1M or minimal operational impact",
        complexity_level="Low complexity — simple calculations, well-understood",
        usage_scope="Limited scope or auxiliary decisions",
        validation_intensity=ValidationIntensity.MINIMAL,
        monitoring_intensity=MonitoringIntensity.BASIC,
        review_frequency="annual",
    )

    return criteria


def create_default_tier_requirements(
    engine: ModelRiskTieringEngine
) -> Dict[RiskLevel, TierRequirements]:
    """
    Create default tier requirements per SR 11-7 Section II guidance.

    Args:
        engine: ModelRiskTieringEngine instance.

    Returns:
        Dict mapping RiskLevel to TierRequirements.
    """
    requirements = {}

    # High risk requirements
    requirements[RiskLevel.HIGH] = engine.define_tier_requirements(
        risk_level=RiskLevel.HIGH,
        validation_requirements=[
            "Independent validation by qualified third party",
            "Comprehensive backtesting with historical data",
            "Stress testing under adverse scenarios",
            "Conceptual model review and documentation audit",
            "Outcome analysis comparing predicted vs actual results",
        ],
        monitoring_requirements=[
            "Real-time performance monitoring",
            "Weekly drift detection analysis",
            "Monthly threshold breach review",
            "Quarterly comprehensive model review",
            "Immediate escalation on material deviation",
        ],
        documentation_requirements=[
            "Full model development documentation",
            "Independent validation report",
            "Quarterly monitoring reports",
            "Change management logs",
            "Model risk assessment memo",
        ],
        review_frequency="quarterly",
        independent_validation=True,
    )

    # Medium risk requirements
    requirements[RiskLevel.MEDIUM] = engine.define_tier_requirements(
        risk_level=RiskLevel.MEDIUM,
        validation_requirements=[
            "Internal validation by independent team",
            "Backtesting with representative data",
            "Scenario analysis for key risks",
            "Documentation review and approval",
        ],
        monitoring_requirements=[
            "Daily performance metrics review",
            "Monthly drift detection",
            "Quarterly threshold analysis",
            "Semi-annual comprehensive review",
        ],
        documentation_requirements=[
            "Model development summary",
            "Internal validation report",
            "Quarterly monitoring summary",
            "Change logs",
        ],
        review_frequency="semi-annual",
        independent_validation=True,
    )

    # Low risk requirements
    requirements[RiskLevel.LOW] = engine.define_tier_requirements(
        risk_level=RiskLevel.LOW,
        validation_requirements=[
            "Basic conceptual soundness review",
            "Limited output testing",
            "Documentation completeness check",
        ],
        monitoring_requirements=[
            "Monthly performance check",
            "Annual threshold review",
            "Ad-hoc review on material change",
        ],
        documentation_requirements=[
            "Model summary document",
            "Annual review memo",
            "Basic change log",
        ],
        review_frequency="annual",
        independent_validation=False,
    )

    return requirements


# ---------------------------------------------------------------------------
# Module exports
# ---------------------------------------------------------------------------

__all__ = [
    # Enumerations
    "RiskLevel",
    "ValidationIntensity",
    "MonitoringIntensity",
    # Data classes
    "TierCriteria",
    "ModelRiskTier",
    "TierRequirements",
    # Store
    "TierStore",
    # Engine
    "ModelRiskTieringEngine",
    # Helpers
    "create_default_tier_criteria",
    "create_default_tier_requirements",
]
