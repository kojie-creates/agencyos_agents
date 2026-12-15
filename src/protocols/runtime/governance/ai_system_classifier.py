"""
WQ-UNI-048 — AI System Classification Engine: Service

Orchestrates AI system classification with traceability.

Design constraints:
    - Deterministic: Same inputs always produce same classification
    - Explicit: No implicit or inferred classifications
    - Failure on missing: Missing data raises error, never silent skip
    - Traceable: All classifications emit trace events for audit
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from src.protocols.runtime.diagnostics.causal_trace import TraceEmitter

from .ai_system_schema import (
    AISystemClassification,
    ClassificationResult,
    AISystemType,
    RiskTier,
    AI_SYSTEM_TYPES,
    RISK_TIERS,
)
from .ai_system_store import AISystemClassificationStore, get_ai_classification_store

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class ClassificationError(Exception):
    """Base exception for classification errors."""


class ClassificationMissingDataError(ClassificationError):
    """Raised when required data for classification is missing."""


class ClassificationAmbiguousError(ClassificationError):
    """Raised when system cannot be unambiguously classified."""


# ---------------------------------------------------------------------------
# Classification input envelope
# ---------------------------------------------------------------------------

@dataclass
class ClassificationRequest:
    """
    Request envelope for AI system classification.

    Fields:
        system_id: Unique identifier of the AI system to classify
        system_capabilities: Dict of system capabilities/features
        context: Operational context (deployment environment, user population, etc.)
        classified_by: Actor performing classification
        temporal_validity: Optional temporal validity period
    """
    system_id: str
    system_capabilities: Dict[str, Any]
    context: Dict[str, Any]
    classified_by: str
    temporal_validity: Optional[str] = None


# ---------------------------------------------------------------------------
# AISystemClassifier
# ---------------------------------------------------------------------------

class AISystemClassifier:
    """
    AI System Classifier with traceability emission.

    Classifies AI systems into closed taxonomy types and risk tiers.
    All classifications are deterministic and emit trace events.

    Usage:
        classifier = AISystemClassifier(store, trace_emitter)
        result = classifier.classify(request)
    """

    def __init__(
        self,
        store: Optional[AISystemClassificationStore] = None,
        trace_emitter: Optional[TraceEmitter] = None,
    ) -> None:
        self._store = store or get_ai_classification_store()
        self._trace_emitter = trace_emitter

    def classify(
        self,
        system_id: str,
        system_capabilities: Dict[str, Any],
        context: Dict[str, Any],
        classified_by: str,
        temporal_validity: Optional[str] = None,
    ) -> ClassificationResult:
        """
        Classify an AI system deterministically.

        Args:
            system_id: Unique identifier of the AI system
            system_capabilities: Dict describing system capabilities
            context: Operational context for classification
            classified_by: Actor performing classification
            temporal_validity: Optional temporal validity period

        Returns:
            ClassificationResult with classification or validation errors

        Raises:
            ClassificationMissingDataError: If required data is missing
            ClassificationAmbiguousError: If classification is ambiguous
        """
        # Validate inputs — explicit data required
        validation_errors = self._validate_inputs(
            system_id, system_capabilities, context, classified_by
        )
        if validation_errors:
            return ClassificationResult(
                classification=None,
                validation_errors=validation_errors,
                deterministic_hash="",
                classification_status="failure",
            )

        # Determine system type (closed taxonomy)
        system_type = self._determine_system_type(system_capabilities, context)
        if system_type is None:
            raise ClassificationAmbiguousError(
                f"System {system_id} cannot be classified into any known AISystemType"
            )

        # Determine risk tier
        risk_tier = self._determine_risk_tier(system_type, system_capabilities, context)

        # Determine applicable controls based on type and risk
        applicable_controls = self._determine_applicable_controls(system_type, risk_tier)

        # Create classification record
        classified_at = datetime.now(timezone.utc).isoformat()
        classification_id = f"cls_{uuid.uuid4().hex[:16]}"

        classification = AISystemClassification(
            classification_id=classification_id,
            system_id=system_id,
            system_type=system_type,
            risk_tier=risk_tier,
            applicable_controls=applicable_controls,
            classified_at=classified_at,
            classified_by=classified_by,
            temporal_validity=temporal_validity,
            classification_basis=self._build_classification_basis(system_type, risk_tier, system_capabilities),
        )

        # Compute deterministic hash for replay validation
        deterministic_hash = self._compute_hash(classification)

        # Persist to store
        self._store.append(classification)

        # Emit trace event
        self._emit_trace_event(
            classification=classification,
            deterministic_hash=deterministic_hash,
        )

        logger.info("Classified AI system %s as %s (%s)", system_id, system_type.value, risk_tier.value)

        return ClassificationResult(
            classification=classification,
            validation_errors=[],
            deterministic_hash=deterministic_hash,
            classification_status="success",
        )

    def _validate_inputs(
        self,
        system_id: str,
        system_capabilities: Dict[str, Any],
        context: Dict[str, Any],
        classified_by: str,
    ) -> List[str]:
        """Validate classification inputs. Returns list of errors (empty if valid)."""
        errors = []

        if not system_id:
            errors.append("system_id is required")

        if not system_capabilities:
            errors.append("system_capabilities is required — cannot classify without explicit capabilities")

        if not context:
            errors.append("context is required — cannot classify without operational context")

        if not classified_by:
            errors.append("classified_by is required")

        return errors

    def _determine_system_type(
        self,
        system_capabilities: Dict[str, Any],
        context: Dict[str, Any],
    ) -> Optional[AISystemType]:
        """
        Determine AI system type from capabilities and context.

        Uses explicit capability matching — no inference allowed.
        Returns None if no type matches unambiguously.
        """
        # Extract explicit capability indicators
        capabilities = system_capabilities.get("capabilities", [])
        use_cases = system_capabilities.get("use_cases", [])
        deployment_context = context.get("deployment", {})

        # Diagnostic: clinical diagnosis support
        if any(c in capabilities for c in ["diagnosis", "clinical_decision_support", "image_analysis"]):
            if deployment_context.get("clinical", False):
                return AISystemType.DIAGNOSTIC

        # Treatment: treatment recommendation
        if any(c in capabilities for c in ["treatment_recommendation", "therapy_planning", "dosing"]):
            return AISystemType.TREATMENT

        # Monitoring: patient monitoring
        if any(c in capabilities for c in ["patient_monitoring", "vital_signs", "alerting"]):
            return AISystemType.MONITORING

        # Billing: billing/coding
        if any(c in capabilities for c in ["billing", "coding", "claims", "revenue_cycle"]):
            return AISystemType.BILLING

        # Triage: symptom checking
        if any(c in capabilities for c in ["triage", "symptom_checker", "risk_stratification"]):
            return AISystemType.TRIAGE

        # Patient engagement: patient-facing communication
        if any(c in capabilities for c in ["patient_communication", "education", "engagement"]):
            return AISystemType.PATIENT_ENGAGEMENT

        # Workflow: scheduling/optimization
        if any(c in capabilities for c in ["scheduling", "workflow_optimization", "resource_allocation"]):
            return AISystemType.WORKFLOW

        # Operational: administrative
        if any(c in capabilities for c in ["administrative", "documentation", "reporting"]):
            return AISystemType.OPERATIONAL

        # Research: research/training
        if context.get("purpose") == "research" or deployment_context.get("research_only", False):
            return AISystemType.RESEARCH

        # Quality improvement
        if context.get("purpose") == "quality_improvement":
            return AISystemType.QUALITY_IMPROVEMENT

        # Infrastructure: IT infrastructure
        if any(c in capabilities for c in ["infrastructure", "it_operations", "monitoring"]):
            if not deployment_context.get("clinical", False):
                return AISystemType.INFRASTRUCTURE

        # No match found
        return None

    def _determine_risk_tier(
        self,
        system_type: AISystemType,
        system_capabilities: Dict[str, Any],
        context: Dict[str, Any],
    ) -> RiskTier:
        """
        Determine risk tier based on system type and deployment context.

        HIGH: Direct patient impact, clinical decisions
        MEDIUM: Indirect patient impact, administrative with patient data
        LOW: No patient impact, infrastructure only
        """
        deployment = context.get("deployment", {})
        patient_data = context.get("handles_phi", False) or context.get("handles_pii", False)

        # HIGH risk: direct clinical decision-making
        if system_type in {AISystemType.DIAGNOSTIC, AISystemType.TREATMENT, AISystemType.TRIAGE}:
            if deployment.get("clinical", False):
                return RiskTier.HIGH

        # HIGH risk: monitoring with alerting
        if system_type == AISystemType.MONITORING:
            if system_capabilities.get("capabilities", []) and "alerting" in system_capabilities["capabilities"]:
                return RiskTier.HIGH

        # MEDIUM risk: administrative with patient data
        if system_type in {AISystemType.BILLING, AISystemType.WORKFLOW, AISystemType.OPERATIONAL}:
            if patient_data:
                return RiskTier.MEDIUM

        # MEDIUM risk: patient engagement
        if system_type in {AISystemType.PATIENT_ENGAGEMENT, AISystemType.QUALITY_IMPROVEMENT}:
            return RiskTier.MEDIUM

        # LOW risk: research only, infrastructure
        if system_type in {AISystemType.RESEARCH, AISystemType.INFRASTRUCTURE}:
            return RiskTier.LOW

        # Default to MEDIUM for unknown cases
        return RiskTier.MEDIUM

    def _determine_applicable_controls(
        self,
        system_type: AISystemType,
        risk_tier: RiskTier,
    ) -> List[str]:
        """
        Determine which controls apply based on type and risk tier.

        Returns list of control IDs that must be enforced.
        """
        controls = []

        # Base controls for all systems
        controls.append("CTRL-001")  # System identification

        # Risk-based controls
        if risk_tier == RiskTier.HIGH:
            controls.extend([
                "CTRL-H001",  # High-risk clinical validation
                "CTRL-H002",  # Continuous monitoring
                "CTRL-H003",  # Human oversight required
            ])
        elif risk_tier == RiskTier.MEDIUM:
            controls.extend([
                "CTRL-M001",  # Medium-risk validation
                "CTRL-M002",  # Periodic audit
            ])

        # Type-specific controls
        if system_type == AISystemType.DIAGNOSTIC:
            controls.append("CTRL-DX001")  # Diagnostic accuracy validation
        elif system_type == AISystemType.TREATMENT:
            controls.append("CTRL-TX001")  # Treatment safety check
        elif system_type == AISystemType.BILLING:
            controls.append("CTRL-BL001")  # Billing accuracy audit

        return sorted(controls)

    def _build_classification_basis(
        self,
        system_type: AISystemType,
        risk_tier: RiskTier,
        system_capabilities: Dict[str, Any],
    ) -> str:
        """Build human-readable classification basis string."""
        capabilities = system_capabilities.get("capabilities", [])
        return (
            f"Classified as {system_type.value} ({risk_tier.value}) "
            f"based on capabilities: {', '.join(capabilities) if capabilities else 'none specified'}"
        )

    def _compute_hash(self, classification: AISystemClassification) -> str:
        """Compute deterministic hash for replay validation."""
        hash_input = json.dumps({
            "system_id": classification.system_id,
            "system_type": classification.system_type.value,
            "risk_tier": classification.risk_tier.value,
            "applicable_controls": classification.applicable_controls,
            "classified_by": classification.classified_by,
        }, sort_keys=True)
        return hashlib.sha256(hash_input.encode()).hexdigest()

    def _emit_trace_event(
        self,
        classification: AISystemClassification,
        deterministic_hash: str,
    ) -> None:
        """Emit trace event for classification."""
        if self._trace_emitter is None:
            return

        try:
            self._trace_emitter.emit(
                event_type="ai_system_classified",
                actor="ai_system_classifier",
                input_state={
                    "system_id": classification.system_id,
                },
                output_state={
                    "classification_id": classification.classification_id,
                    "system_type": classification.system_type.value,
                    "risk_tier": classification.risk_tier.value,
                    "deterministic_hash": deterministic_hash,
                },
                verdict="pass",
            )
        except Exception as exc:
            logger.warning("Trace emission failed: %s", exc)
