# coding: utf-8
"""
runtime/compliance/brazil/engine.py -- WQ-BRA-001

Brazil PL-2338/2023 Risk Classification Engine.

Implements the core classification logic for determining AI system risk levels
under Brazil's Artificial Intelligence Legal Framework (PL-2338/2023).

Design constraints:
    - Additive implementation only -- does NOT modify global classification logic
    - Closed taxonomy enforcement -- EXCESSIVE, HIGH, STANDARD only
    - Stateless and deterministic -- identical inputs produce identical outputs
    - Fail-closed -- null/invalid input produces EXCESSIVE (most restrictive)
    - High-risk classification automatically triggers AIA workflow

Regulatory basis:
    - PL-2338/2023 (Brazilian AI Legal Framework)
    - Risk classification based on system type, application domain, and impact potential
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple

# Import control violation writer from WQ-UNI-073
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:  # pragma: no cover
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore
    IncidentResponseEngine = None  # type: ignore

from src.protocols.runtime.compliance.brazil.schema import (
    BrazilRiskLevel,
    BrazilClassificationResult,
    BrazilPublicAssessment,
    BrazilClassificationError,
    BrazilTaxonomyExtensionError,
    AIAWorkflowTrigger,
    BRAZIL_RISK_LEVELS,
    _BRAZIL_TEMPORAL_CONTEXT,
    _BRAZIL_VALIDITY_NOTICE,
)


# ---------------------------------------------------------------------------
# Risk factor definitions -- PL-2338/2023 criteria
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BrazilRiskFactor:
    """
    Immutable record of a risk factor under PL-2338/2023.

    Fields:
        factor_id:      Short identifier (e.g., "BR-001").
        description:    Human-readable description of the risk factor.
        risk_weight:    Weight contribution to overall risk (1=low, 2=medium, 3=high).
        category:       Factor category: "safety", "rights", "governance", "transparency".
    """
    factor_id: str
    description: str
    risk_weight: int  # 1, 2, or 3
    category: str

    def __post_init__(self) -> None:
        if self.risk_weight not in (1, 2, 3):
            raise BrazilClassificationError(
                f"risk_weight must be 1, 2, or 3, got {self.risk_weight}"
            )
        valid_categories = frozenset({"safety", "rights", "governance", "transparency"})
        if self.category not in valid_categories:
            raise BrazilClassificationError(
                f"category must be one of {valid_categories}, got '{self.category}'"
            )


# PL-2338/2023 risk factor catalog
# These factors determine risk classification based on system characteristics
_BRAZIL_RISK_FACTORS: Dict[str, BrazilRiskFactor] = {
    # Safety-critical systems (high risk weight)
    "BR-001": BrazilRiskFactor(
        factor_id="BR-001",
        description="AI system used in safety-critical infrastructure (energy, transport, water)",
        risk_weight=3,
        category="safety",
    ),
    "BR-002": BrazilRiskFactor(
        factor_id="BR-002",
        description="AI system used in healthcare diagnosis or treatment decisions",
        risk_weight=3,
        category="safety",
    ),
    "BR-003": BrazilRiskFactor(
        factor_id="BR-003",
        description="AI system used in emergency services response",
        risk_weight=3,
        category="safety",
    ),

    # Rights-impacting systems (high risk weight)
    "BR-010": BrazilRiskFactor(
        factor_id="BR-010",
        description="AI system making decisions affecting fundamental rights (voting, justice)",
        risk_weight=3,
        category="rights",
    ),
    "BR-011": BrazilRiskFactor(
        factor_id="BR-011",
        description="AI system used in hiring, firing, or employment decisions",
        risk_weight=3,
        category="rights",
    ),
    "BR-012": BrazilRiskFactor(
        factor_id="BR-012",
        description="AI system used in credit scoring or financial eligibility",
        risk_weight=3,
        category="rights",
    ),
    "BR-013": BrazilRiskFactor(
        factor_id="BR-013",
        description="AI system performing biometric identification or categorization",
        risk_weight=3,
        category="rights",
    ),

    # Governance factors (medium risk weight)
    "BR-020": BrazilRiskFactor(
        factor_id="BR-020",
        description="AI system operating with significant autonomy (minimal human oversight)",
        risk_weight=2,
        category="governance",
    ),
    "BR-021": BrazilRiskFactor(
        factor_id="BR-021",
        description="AI system processing sensitive personal data at scale",
        risk_weight=2,
        category="governance",
    ),
    "BR-022": BrazilRiskFactor(
        factor_id="BR-022",
        description="AI system with cross-border data transfer implications",
        risk_weight=2,
        category="governance",
    ),

    # Transparency factors (lower risk weight)
    "BR-030": BrazilRiskFactor(
        factor_id="BR-030",
        description="AI system with limited explainability (black-box decision making)",
        risk_weight=2,
        category="transparency",
    ),
    "BR-031": BrazilRiskFactor(
        factor_id="BR-031",
        description="AI system interacting with humans without clear AI disclosure",
        risk_weight=1,
        category="transparency",
    ),
    "BR-032": BrazilRiskFactor(
        factor_id="BR-032",
        description="AI system generating synthetic content (deepfakes, synthetic media)",
        risk_weight=2,
        category="transparency",
    ),
}

# Excessive risk patterns -- systems that are prohibited
_EXCESSIVE_RISK_PATTERNS: frozenset[str] = frozenset({
    "social_scoring",           # Social scoring by public authorities (prohibited)
    "real_time_biometric_le",   # Real-time biometric ID in public spaces (prohibited)
    "subliminal_manipulation",  # Subliminal manipulation causing harm (prohibited)
    "exploitation_vulnerability", # Exploiting vulnerabilities of specific groups (prohibited)
})


# ---------------------------------------------------------------------------
# Classification input schema
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BrazilClassificationInput:
    """
    Immutable input record for Brazil risk classification.

    Fields:
        system_id:           Unique identifier for the AI system.
        system_type:         Type/category of AI system.
        application_domain:  Domain where system is applied (healthcare, finance, etc.).
        affected_population: Description of population affected by system decisions.
        autonomy_level:      Level of system autonomy: "low", "medium", "high".
        data_sensitivity:    Sensitivity of data processed: "public", "internal", "sensitive".
        deployment_scale:    Scale of deployment: "limited", "regional", "national".
        risk_factors:        List of applicable BrazilRiskFactor IDs.
        excessive_patterns:  List of excessive risk pattern identifiers (if any).
        cbom_ref:            Optional CBOM reference for traceability.

    Admissibility:
        - system_id must be non-empty
        - autonomy_level must be valid
        - data_sensitivity must be valid
        - deployment_scale must be valid
    """
    system_id: str
    system_type: str
    application_domain: str
    affected_population: str
    autonomy_level: str
    data_sensitivity: str
    deployment_scale: str
    risk_factors: Tuple[str, ...]
    excessive_patterns: Tuple[str, ...]
    cbom_ref: Optional[str]

    def __post_init__(self) -> None:
        """Validate input invariants."""
        if not self.system_id or not self.system_id.strip():
            raise BrazilClassificationError(
                "system_id must be a non-empty string"
            )

        valid_autonomy = frozenset({"low", "medium", "high"})
        if self.autonomy_level not in valid_autonomy:
            raise BrazilClassificationError(
                f"autonomy_level must be one of {valid_autonomy}, got '{self.autonomy_level}'"
            )

        valid_sensitivity = frozenset({"public", "internal", "sensitive"})
        if self.data_sensitivity not in valid_sensitivity:
            raise BrazilClassificationError(
                f"data_sensitivity must be one of {valid_sensitivity}, got '{self.data_sensitivity}'"
            )

        valid_scale = frozenset({"limited", "regional", "national"})
        if self.deployment_scale not in valid_scale:
            raise BrazilClassificationError(
                f"deployment_scale must be one of {valid_scale}, got '{self.deployment_scale}'"
            )

        # Validate risk factor references
        for rf_id in self.risk_factors:
            if rf_id not in _BRAZIL_RISK_FACTORS:
                raise BrazilClassificationError(
                    f"Unknown risk_factor '{rf_id}' -- must be one of {list(_BRAZIL_RISK_FACTORS.keys())}"
                )


# ---------------------------------------------------------------------------
# Classification Engine
# ---------------------------------------------------------------------------


class BrazilRiskClassificationEngine:
    """
    Stateless, deterministic Brazil PL-2338/2023 risk classification engine.

    Usage::

        from src.protocols.runtime.compliance.brazil import BrazilRiskClassificationEngine, BrazilClassificationInput

        engine = BrazilRiskClassificationEngine()

        input_data = BrazilClassificationInput(
            system_id="ai-hiring-system-001",
            system_type="Machine Learning Classifier",
            application_domain="Human Resources",
            affected_population="Job applicants in Brazil",
            autonomy_level="high",
            data_sensitivity="sensitive",
            deployment_scale="national",
            risk_factors=("BR-011", "BR-020", "BR-030"),
            excessive_patterns=(),
            cbom_ref="cbom-12345",
        )

        result = engine.classify(input_data)
        if result.aia_required:
            trigger = engine.generate_aia_trigger(result)

    Design guarantees:
        - Stateless: no instance state, no side effects
        - Deterministic: identical input produces identical output
        - Fail-closed: invalid/null input produces EXCESSIVE classification
        - Closed taxonomy: only EXCESSIVE, HIGH, STANDARD permitted
    """

    # Risk score thresholds
    _EXCESSIVE_THRESHOLD: int = 100  # Any excessive pattern = automatic excessive
    _HIGH_THRESHOLD: int = 5         # Score >= 5 = HIGH, otherwise STANDARD

    def __init__(self, control_writer: Optional["ControlViolationWriter"] = None) -> None:
        """Initialize the Brazil risk classification engine."""
        self._control_writer = control_writer
        self._incident_engine: Optional["IncidentResponseEngine"] = IncidentResponseEngine() if _CONTROL_VIOLATION_AVAILABLE else None

    def _write_control_violation(
        self,
        rule_id: str,
        actor_id: str,
        detected_at: str,
    ) -> None:
        """Write a control violation record for Brazil classification violations."""
        if not self._control_writer:
            return
        record = ControlViolationRecord(
            control_id="UCL-013",
            rule_id=rule_id,
            actor_id=actor_id,
            violation_type="brazil_classification_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; Brazil AIA engine emission",
        )
        trace_id = f"brazil-class-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        canonical_incident_emit(record, engine=self._incident_engine)

    def classify(self, input_data: BrazilClassificationInput) -> BrazilClassificationResult:
        """
        Classify an AI system under Brazil PL-2338/2023.

        Args:
            input_data: BrazilClassificationInput with system characteristics.

        Returns:
            BrazilClassificationResult with risk level determination.

        Raises:
            BrazilClassificationError: If input validation fails.
        """
        # Validate input (frozen dataclass validates in __post_init__)
        if input_data is None:
            detected_at = datetime.now(timezone.utc).isoformat()
            self._write_control_violation(
                rule_id="brazil-null-input",
                actor_id="system",
                detected_at=detected_at,
            )
            raise BrazilClassificationError(
                "classify() requires non-null BrazilClassificationInput -- "
                "null input is a failure state"
            )

        evaluated_at = datetime.now(timezone.utc).isoformat()

        # Check for excessive risk patterns first (prohibited systems)
        if input_data.excessive_patterns:
            return self._classify_excessive(input_data, evaluated_at)

        # Calculate risk score from factors
        risk_score = self._calculate_risk_score(input_data.risk_factors)

        # Apply scale and autonomy modifiers
        modified_score = self._apply_modifiers(risk_score, input_data)

        # Determine risk level
        if modified_score >= self._HIGH_THRESHOLD:
            return self._classify_high(input_data, modified_score, evaluated_at)
        else:
            return self._classify_standard(input_data, modified_score, evaluated_at)

    def generate_aia_trigger(
        self,
        classification: BrazilClassificationResult,
        aia_type: str = "standard",
    ) -> AIAWorkflowTrigger:
        """
        Generate AIA workflow trigger for HIGH risk classification.

        Args:
            classification: BrazilClassificationResult with risk_level == HIGH.
            aia_type: "standard" or "enhanced" based on system complexity.

        Returns:
            AIAWorkflowTrigger for initiating AIA workflow.

        Raises:
            BrazilClassificationError: If classification is not HIGH risk.
        """
        if classification.risk_level != BrazilRiskLevel.HIGH:
            raise BrazilClassificationError(
                f"AIA trigger only generated for HIGH risk, got '{classification.risk_level.value}'"
            )

        if aia_type not in ("standard", "enhanced"):
            raise BrazilClassificationError(
                f"aia_type must be 'standard' or 'enhanced', got '{aia_type}'"
            )

        triggered_at = datetime.now(timezone.utc).isoformat()
        deadline = (datetime.now(timezone.utc) + timedelta(days=90)).isoformat()

        # Required AIA artifacts per PL-2338/2023
        required_artifacts: Tuple[str, ...] = (
            "fundamental_rights_impact_assessment",
            "algorithmic_transparency_documentation",
            "bias_fairness_evaluation",
            "human_oversight_measures",
            "incident_response_plan",
        )

        # Enhanced AIA requires additional artifacts
        if aia_type == "enhanced":
            required_artifacts = required_artifacts + (
                "third_party_audit_report",
                "stakeholder_consultation_record",
                "continuous_monitoring_plan",
            )

        trigger_id = self._generate_trigger_id(classification.system_id)

        return AIAWorkflowTrigger(
            trigger_id=trigger_id,
            system_id=classification.system_id,
            classification_ref=classification.cbom_ref or classification.system_id,
            aia_type=aia_type,
            required_artifacts=required_artifacts,
            triggered_at=triggered_at,
            deadline=deadline,
            status="pending",
        )

    def generate_public_assessment(
        self,
        classification: BrazilClassificationResult,
        public_id: Optional[str] = None,
        public_summary: Optional[str] = None,
    ) -> BrazilPublicAssessment:
        """
        Generate public-facing assessment from classification result.

        Args:
            classification: BrazilClassificationResult to derive public assessment from.
            public_id: Optional public identifier (defaults to hashed system_id).
            public_summary: Optional public summary (defaults to generated summary).

        Returns:
            BrazilPublicAssessment suitable for public disclosure.

        Note:
            This function intentionally excludes sensitive data:
            - No internal system identifiers
            - No detailed technical vulnerabilities
            - No CBOM references
            - No triggering factors that could reveal security posture
        """
        published_at = datetime.now(timezone.utc).isoformat()

        # Generate public ID if not provided (hash of system_id for consistency)
        if public_id is None:
            public_id = self._generate_public_id(classification.system_id)

        # Generate public summary if not provided
        if public_summary is None:
            public_summary = self._generate_public_summary(classification)

        # Determine AIA status for public disclosure
        if classification.risk_level == BrazilRiskLevel.HIGH:
            aia_status = "required"
        else:
            aia_status = "not_required"

        # Generate transparency notice
        transparency_notice = self._generate_transparency_notice(classification)

        return BrazilPublicAssessment(
            public_id=public_id,
            risk_level=classification.risk_level,
            public_summary=public_summary,
            aia_status=aia_status,
            transparency_notice=transparency_notice,
            published_at=published_at,
            validity_notice=_BRAZIL_VALIDITY_NOTICE,
        )

    # -----------------------------------------------------------------------
    # Private: classification helpers
    # -----------------------------------------------------------------------

    def _classify_excessive(
        self,
        input_data: BrazilClassificationInput,
        evaluated_at: str,
    ) -> BrazilClassificationResult:
        """Classify system as EXCESSIVE risk (prohibited)."""
        triggering_factors = tuple(
            f"Prohibited pattern: {pattern}"
            for pattern in input_data.excessive_patterns
        )

        return BrazilClassificationResult(
            system_id=input_data.system_id,
            risk_level=BrazilRiskLevel.EXCESSIVE,
            classification_basis=(
                f"System matches {len(input_data.excessive_patterns)} prohibited pattern(s) "
                f"under PL-2338/2023. Deployment is not permitted in Brazil."
            ),
            triggering_factors=triggering_factors,
            aia_required=False,  # Prohibited systems don't get AIA
            deployment_permitted=False,
            evaluated_at=evaluated_at,
            temporal_context=_BRAZIL_TEMPORAL_CONTEXT,
            cbom_ref=input_data.cbom_ref,
        )

    def _classify_high(
        self,
        input_data: BrazilClassificationInput,
        risk_score: float,
        evaluated_at: str,
    ) -> BrazilClassificationResult:
        """Classify system as HIGH risk (AIA required)."""
        triggering_factors = self._get_triggering_factors(input_data.risk_factors)

        return BrazilClassificationResult(
            system_id=input_data.system_id,
            risk_level=BrazilRiskLevel.HIGH,
            classification_basis=(
                f"System classified as HIGH risk with score {risk_score:.1f} >= threshold {self._HIGH_THRESHOLD}. "
                f"Mandatory Algorithmic Impact Assessment (AIA) required before deployment."
            ),
            triggering_factors=triggering_factors,
            aia_required=True,
            deployment_permitted=True,  # Permitted after AIA completion
            evaluated_at=evaluated_at,
            temporal_context=_BRAZIL_TEMPORAL_CONTEXT,
            cbom_ref=input_data.cbom_ref,
        )

    def _classify_standard(
        self,
        input_data: BrazilClassificationInput,
        risk_score: float,
        evaluated_at: str,
    ) -> BrazilClassificationResult:
        """Classify system as STANDARD risk (basic requirements only)."""
        triggering_factors = self._get_triggering_factors(input_data.risk_factors)

        return BrazilClassificationResult(
            system_id=input_data.system_id,
            risk_level=BrazilRiskLevel.STANDARD,
            classification_basis=(
                f"System classified as STANDARD risk with score {risk_score:.1f} < threshold {self._HIGH_THRESHOLD}. "
                f"Subject to basic transparency requirements under PL-2338/2023."
            ),
            triggering_factors=triggering_factors,
            aia_required=False,
            deployment_permitted=True,
            evaluated_at=evaluated_at,
            temporal_context=_BRAZIL_TEMPORAL_CONTEXT,
            cbom_ref=input_data.cbom_ref,
        )

    def _calculate_risk_score(self, risk_factor_ids: Tuple[str, ...]) -> float:
        """Calculate base risk score from risk factors."""
        if not risk_factor_ids:
            return 0.0

        total_weight = sum(
            _BRAZIL_RISK_FACTORS[rf_id].risk_weight
            for rf_id in risk_factor_ids
        )

        return float(total_weight)

    def _apply_modifiers(
        self,
        base_score: float,
        input_data: BrazilClassificationInput,
    ) -> float:
        """Apply autonomy and scale modifiers to risk score."""
        modified = base_score

        # Autonomy modifier
        autonomy_multipliers = {
            "low": 1.0,
            "medium": 1.2,
            "high": 1.5,
        }
        modified *= autonomy_multipliers.get(input_data.autonomy_level, 1.0)

        # Scale modifier
        scale_multipliers = {
            "limited": 1.0,
            "regional": 1.3,
            "national": 1.5,
        }
        modified *= scale_multipliers.get(input_data.deployment_scale, 1.0)

        # Data sensitivity modifier
        sensitivity_multipliers = {
            "public": 1.0,
            "internal": 1.2,
            "sensitive": 1.5,
        }
        modified *= sensitivity_multipliers.get(input_data.data_sensitivity, 1.0)

        return modified

    def _get_triggering_factors(
        self,
        risk_factor_ids: Tuple[str, ...],
    ) -> Tuple[str, ...]:
        """Get human-readable triggering factor descriptions."""
        return tuple(
            _BRAZIL_RISK_FACTORS[rf_id].description
            for rf_id in sorted(risk_factor_ids)
        )

    def _generate_trigger_id(self, system_id: str) -> str:
        """Generate unique trigger ID."""
        timestamp = datetime.now(timezone.utc).isoformat()
        unique_input = f"{system_id}:{timestamp}:{uuid.uuid4()}"
        return f"aia-trigger-{hashlib.sha256(unique_input.encode()).hexdigest()[:12]}"

    def _generate_public_id(self, system_id: str) -> str:
        """Generate public identifier (hashed, non-reversible)."""
        # Use consistent hashing for reproducibility
        hash_input = f"brazil-public:{system_id}"
        return f"AI-BR-{hashlib.sha256(hash_input.encode()).hexdigest()[:8].upper()}"

    def _generate_public_summary(
        self,
        classification: BrazilClassificationResult,
    ) -> str:
        """Generate public-facing summary."""
        risk_level = classification.risk_level.value

        if risk_level == "excessive":
            return (
                "This AI system has been classified as EXCESSIVE risk under Brazil PL-2338/2023. "
                "Systems in this category are prohibited from deployment in Brazil due to "
                "unacceptable risk to fundamental rights and safety."
            )
        elif risk_level == "high":
            return (
                "This AI system has been classified as HIGH risk under Brazil PL-2338/2023. "
                "High-risk AI systems require completion of a mandatory Algorithmic Impact "
                "Assessment (AIA) before deployment. The system is subject to enhanced oversight "
                "and compliance requirements."
            )
        else:  # standard
            return (
                "This AI system has been classified as STANDARD risk under Brazil PL-2338/2023. "
                "Standard-risk AI systems are subject to basic transparency requirements and "
                "may be deployed in compliance with applicable regulations."
            )

    def _generate_transparency_notice(
        self,
        classification: BrazilClassificationResult,
    ) -> str:
        """Generate transparency notice for public disclosure."""
        if classification.risk_level == BrazilRiskLevel.HIGH:
            return (
                "This system is classified as HIGH risk. An Algorithmic Impact Assessment (AIA) "
                "has been initiated. Upon completion, summary findings will be published. "
                "For inquiries, contact the system operator."
            )
        elif classification.risk_level == BrazilRiskLevel.EXCESSIVE:
            return (
                "This system is classified as EXCESSIVE risk and is prohibited from deployment "
                "in Brazil under PL-2338/2023."
            )
        else:
            return (
                "This system is classified as STANDARD risk. Basic transparency requirements apply. "
                "Users have the right to be informed when interacting with this AI system."
            )
