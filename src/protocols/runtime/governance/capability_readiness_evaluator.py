"""
WQ-UNI-056 — Capability Risk vs Governance Readiness: Service

Orchestrates capability readiness evaluation with traceability.

Design constraints:
    - Deterministic: Same inputs always produce same readiness verdict
    - Explicit: No implicit or inferred readiness determinations
    - Failure on missing: Missing data results in NOT_READY with explicit gaps
    - Traceable: All assessments emit trace events for audit
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from src.protocols.runtime.diagnostics.causal_trace import TraceEmitter

from .capability_readiness_schema import (
    CapabilityReadinessAssessment,
    CapabilityRiskLevel,
    GovernanceMaturityLevel,
    ReadinessVerdict,
    CAPABILITY_RISK_LEVELS,
    GOVERNANCE_MATURITY_LEVELS,
)
from .capability_readiness_store import CapabilityReadinessStore, get_capability_readiness_store

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class ReadinessEvaluationError(Exception):
    """Base exception for readiness evaluation errors."""


class ReadinessMissingDataError(ReadinessEvaluationError):
    """Raised when required data for readiness evaluation is missing."""


# ---------------------------------------------------------------------------
# Risk vs Maturity Matrix
# ---------------------------------------------------------------------------

# Matrix: minimum governance maturity required for each capability risk level
# to achieve READY verdict
_RISK_MATURITY_MATRIX = {
    CapabilityRiskLevel.CRITICAL: GovernanceMaturityLevel.LEVEL_4,  # Needs L4 for READY
    CapabilityRiskLevel.HIGH: GovernanceMaturityLevel.LEVEL_3,      # Needs L3 for READY
    CapabilityRiskLevel.MEDIUM: GovernanceMaturityLevel.LEVEL_2,    # Needs L2 for READY
    CapabilityRiskLevel.LOW: GovernanceMaturityLevel.LEVEL_1,       # Needs L1 for READY
}

# One level below READY threshold → CONDITIONAL
_CONDITIONAL_OFFSET = {
    GovernanceMaturityLevel.LEVEL_4: GovernanceMaturityLevel.LEVEL_3,
    GovernanceMaturityLevel.LEVEL_3: GovernanceMaturityLevel.LEVEL_2,
    GovernanceMaturityLevel.LEVEL_2: GovernanceMaturityLevel.LEVEL_1,
    GovernanceMaturityLevel.LEVEL_1: GovernanceMaturityLevel.LEVEL_0,
    GovernanceMaturityLevel.LEVEL_0: GovernanceMaturityLevel.LEVEL_0,
}


# ---------------------------------------------------------------------------
# CapabilityReadinessEvaluator
# ---------------------------------------------------------------------------

class CapabilityReadinessEvaluator:
    """
    Capability Readiness Evaluator with traceability emission.

    Evaluates AI capabilities against governance maturity.
    All assessments are deterministic and emit trace events.

    Usage:
        evaluator = CapabilityReadinessEvaluator(store, trace_emitter)
        assessment = evaluator.evaluate(capability_id, capability_spec, governance_context, assessed_by)
    """

    def __init__(
        self,
        store: Optional[CapabilityReadinessStore] = None,
        trace_emitter: Optional[TraceEmitter] = None,
    ) -> None:
        self._store = store or get_capability_readiness_store()
        self._trace_emitter = trace_emitter

    def evaluate(
        self,
        capability_id: str,
        capability_spec: Dict[str, Any],
        governance_context: Dict[str, Any],
        assessed_by: str,
        temporal_validity: Optional[str] = None,
    ) -> CapabilityReadinessAssessment:
        """
        Evaluate capability readiness deterministically.

        Args:
            capability_id: Unique identifier of the capability
            capability_spec: Dict describing capability (autonomy, impact, reversibility)
            governance_context: Dict describing governance controls in place
            assessed_by: Actor performing assessment
            temporal_validity: Optional temporal validity period

        Returns:
            CapabilityReadinessAssessment with verdict and gap analysis
        """
        # Validate inputs — explicit data required
        validation_errors = self._validate_inputs(
            capability_id, capability_spec, governance_context, assessed_by
        )
        if validation_errors:
            # Return NOT_READY with explicit gaps for missing data
            return self._create_not_ready_assessment(
                capability_id=capability_id,
                capability_risk_level=CapabilityRiskLevel.LOW,  # Default to lowest
                governance_maturity_level=GovernanceMaturityLevel.LEVEL_0,
                gap_analysis=validation_errors,
                assessed_by=assessed_by,
                temporal_validity=temporal_validity,
            )

        # Determine capability risk level from spec
        capability_risk_level = self._determine_risk_level(capability_spec)

        # Determine governance maturity level from context
        governance_maturity_level = self._determine_maturity_level(governance_context)

        # Compare risk vs maturity to determine verdict
        verdict, gap_analysis, required_mitigations = self._determine_verdict(
            capability_risk_level, governance_maturity_level, capability_spec, governance_context
        )

        # Create assessment record
        assessed_at = datetime.now(timezone.utc).isoformat()
        assessment_id = f"readiness_{uuid.uuid4().hex[:16]}"

        assessment = CapabilityReadinessAssessment(
            assessment_id=assessment_id,
            capability_id=capability_id,
            capability_risk_level=capability_risk_level,
            governance_maturity_level=governance_maturity_level,
            verdict=verdict,
            gap_analysis=gap_analysis,
            required_mitigations=required_mitigations,
            assessed_at=assessed_at,
            assessed_by=assessed_by,
            temporal_validity=temporal_validity,
        )

        # Compute deterministic hash
        deterministic_hash = self._compute_hash(assessment)
        # Update assessment with hash (need to recreate since frozen)
        assessment = CapabilityReadinessAssessment(
            assessment_id=assessment_id,
            capability_id=capability_id,
            capability_risk_level=capability_risk_level,
            governance_maturity_level=governance_maturity_level,
            verdict=verdict,
            gap_analysis=gap_analysis,
            required_mitigations=required_mitigations,
            assessed_at=assessed_at,
            assessed_by=assessed_by,
            temporal_validity=temporal_validity,
            deterministic_hash=deterministic_hash,
        )

        # Persist to store
        self._store.append(assessment)

        # Emit trace event
        self._emit_trace_event(
            assessment=assessment,
        )

        logger.info(
            "Evaluated capability %s: risk=%s, maturity=%s, verdict=%s",
            capability_id,
            capability_risk_level.value,
            governance_maturity_level.value,
            verdict.value,
        )

        return assessment

    def _validate_inputs(
        self,
        capability_id: str,
        capability_spec: Dict[str, Any],
        governance_context: Dict[str, Any],
        assessed_by: str,
    ) -> List[str]:
        """Validate evaluation inputs. Returns list of gap descriptions (empty if valid)."""
        gaps = []

        if not capability_id:
            gaps.append("capability_id is required — cannot assess unknown capability")

        if not capability_spec:
            gaps.append("capability_spec is required — cannot assess without capability definition")
        elif "autonomy_level" not in capability_spec:
            gaps.append("capability_spec.autonomy_level is required — cannot determine risk without autonomy info")
        elif "impact_domain" not in capability_spec:
            gaps.append("capability_spec.impact_domain is required — cannot determine risk without impact info")

        if not governance_context:
            gaps.append("governance_context is required — cannot assess readiness without governance state")
        elif "controls_in_place" not in governance_context:
            gaps.append("governance_context.controls_in_place is required — cannot determine maturity without controls list")

        if not assessed_by:
            gaps.append("assessed_by is required")

        return gaps

    def _determine_risk_level(self, capability_spec: Dict[str, Any]) -> CapabilityRiskLevel:
        """
        Determine capability risk level from specification.

        Risk is based on:
        - Autonomy level (how much human oversight)
        - Impact domain (what areas are affected)
        - Reversibility (can decisions be undone)
        """
        autonomy = capability_spec.get("autonomy_level", "unknown")
        impact_domain = capability_spec.get("impact_domain", "unknown")
        reversibility = capability_spec.get("reversibility", "unknown")

        # CRITICAL: High autonomy + safety/legal/financial impact + irreversible
        if autonomy in ["full_autonomy", "high_autonomy"]:
            if impact_domain in ["safety", "clinical", "legal", "financial_critical"]:
                if reversibility == "irreversible":
                    return CapabilityRiskLevel.CRITICAL

        # HIGH: Recommendations affecting safety/legal/financial
        if autonomy in ["high_autonomy", "moderate_autonomy"]:
            if impact_domain in ["safety", "clinical", "legal", "financial"]:
                return CapabilityRiskLevel.HIGH

        # MEDIUM: Operational with human oversight
        if autonomy in ["moderate_autonomy", "human_in_loop"]:
            if impact_domain in ["operational", "efficiency", "administrative"]:
                return CapabilityRiskLevel.MEDIUM

        # LOW: Administrative, no safety impact
        if autonomy in ["human_in_loop", "human_supervised"]:
            if impact_domain in ["administrative", "documentation"]:
                return CapabilityRiskLevel.LOW

        # Default: if we can't determine, use MEDIUM as conservative default
        return CapabilityRiskLevel.MEDIUM

    def _determine_maturity_level(self, governance_context: Dict[str, Any]) -> GovernanceMaturityLevel:
        """
        Determine governance maturity level from context.

        Maturity is based on:
        - Controls in place (what governance controls exist)
        - Automation level (manual vs automated)
        - Monitoring capability (reactive vs proactive)
        """
        controls = governance_context.get("controls_in_place", [])
        automation = governance_context.get("automation_level", "manual")
        monitoring = governance_context.get("monitoring", "none")

        # Count control categories present
        has_documentation = any("documentation" in c for c in controls)
        has_manual_processes = any("manual" in c for c in controls)
        has_automated_controls = any("automated" in c for c in controls)
        has_audit_logging = any("audit" in c or "logging" in c for c in controls)
        has_continuous_monitoring = any("continuous" in c or "monitoring" in c for c in controls)
        has_predictive = any("predictive" in c or "adaptive" in c for c in controls)

        # LEVEL_4: Predictive governance, adaptive controls
        if has_predictive and has_continuous_monitoring and has_automated_controls:
            return GovernanceMaturityLevel.LEVEL_4

        # LEVEL_3: Continuous monitoring, real-time enforcement
        if has_continuous_monitoring and has_automated_controls:
            return GovernanceMaturityLevel.LEVEL_3

        # LEVEL_2: Automated controls, audit logging
        if has_automated_controls and has_audit_logging:
            return GovernanceMaturityLevel.LEVEL_2

        # LEVEL_1: Basic documentation, manual processes
        if has_documentation or has_manual_processes:
            return GovernanceMaturityLevel.LEVEL_1

        # LEVEL_0: No governance controls
        return GovernanceMaturityLevel.LEVEL_0

    def _determine_verdict(
        self,
        capability_risk_level: CapabilityRiskLevel,
        governance_maturity_level: GovernanceMaturityLevel,
        capability_spec: Dict[str, Any],
        governance_context: Dict[str, Any],
    ) -> tuple[ReadinessVerdict, List[str], List[str]]:
        """
        Determine readiness verdict by comparing risk vs maturity.

        Returns (verdict, gap_analysis, required_mitigations).
        """
        required_maturity = _RISK_MATURITY_MATRIX[capability_risk_level]
        conditional_threshold = _CONDITIONAL_OFFSET[required_maturity]

        # Maturity levels ordered from lowest to highest
        _MATURITY_ORDER = {
            GovernanceMaturityLevel.LEVEL_0: 0,
            GovernanceMaturityLevel.LEVEL_1: 1,
            GovernanceMaturityLevel.LEVEL_2: 2,
            GovernanceMaturityLevel.LEVEL_3: 3,
            GovernanceMaturityLevel.LEVEL_4: 4,
        }

        current_level = _MATURITY_ORDER[governance_maturity_level]
        required_level = _MATURITY_ORDER[required_maturity]
        conditional_level = _MATURITY_ORDER[conditional_threshold]

        gap_analysis = []
        required_mitigations = []

        if current_level >= required_level:
            # READY — meets or exceeds required maturity
            return ReadinessVerdict.READY, gap_analysis, required_mitigations

        elif current_level >= conditional_level:
            # CONDITIONAL — one level below threshold
            gap_analysis.append(
                f"Governance maturity ({governance_maturity_level.value}) is one level below "
                f"required for {capability_risk_level.value} risk ({required_maturity.value})"
            )
            required_mitigations = self._generate_mitigations(
                capability_risk_level, governance_maturity_level, required_maturity
            )
            return ReadinessVerdict.CONDITIONAL, gap_analysis, required_mitigations

        else:
            # NOT_READY — more than one level below
            gap_analysis.append(
                f"Governance maturity ({governance_maturity_level.value}) is insufficient "
                f"for {capability_risk_level.value} risk capability — requires {required_maturity.value}"
            )
            gap_analysis.append(
                f"Gap: {required_level - current_level} maturity level(s) missing"
            )
            required_mitigations = self._generate_mitigations(
                capability_risk_level, governance_maturity_level, required_maturity
            )
            return ReadinessVerdict.NOT_READY, gap_analysis, required_mitigations

    def _generate_mitigations(
        self,
        capability_risk_level: CapabilityRiskLevel,
        current_maturity: GovernanceMaturityLevel,
        required_maturity: GovernanceMaturityLevel,
    ) -> List[str]:
        """Generate required mitigations to bridge governance gap."""
        mitigations = []

        _MATURITY_STEPS = {
            GovernanceMaturityLevel.LEVEL_0: "Establish basic governance documentation and manual review processes",
            GovernanceMaturityLevel.LEVEL_1: "Implement automated controls and audit logging",
            GovernanceMaturityLevel.LEVEL_2: "Deploy continuous monitoring and real-time enforcement",
            GovernanceMaturityLevel.LEVEL_3: "Implement predictive governance and adaptive controls",
        }

        # Generate mitigations for each level that needs to be achieved
        _MATURITY_ORDER = {
            GovernanceMaturityLevel.LEVEL_0: 0,
            GovernanceMaturityLevel.LEVEL_1: 1,
            GovernanceMaturityLevel.LEVEL_2: 2,
            GovernanceMaturityLevel.LEVEL_3: 3,
            GovernanceMaturityLevel.LEVEL_4: 4,
        }

        current_level = _MATURITY_ORDER[current_maturity]
        required_level = _MATURITY_ORDER[required_maturity]

        for level_num in range(current_level + 1, required_level + 1):
            for maturity, num in _MATURITY_ORDER.items():
                if num == level_num:
                    if maturity in _MATURITY_STEPS:
                        mitigations.append(_MATURITY_STEPS[maturity])

        # Add risk-specific mitigations
        if capability_risk_level == CapabilityRiskLevel.CRITICAL:
            mitigations.append("Implement human oversight requirement for all critical decisions")
            mitigations.append("Establish escalation procedures for edge cases")
        elif capability_risk_level == CapabilityRiskLevel.HIGH:
            mitigations.append("Implement periodic audit schedule")
            mitigations.append("Define clear accountability chain for decisions")

        return mitigations

    def _create_not_ready_assessment(
        self,
        capability_id: str,
        capability_risk_level: CapabilityRiskLevel,
        governance_maturity_level: GovernanceMaturityLevel,
        gap_analysis: List[str],
        assessed_by: str,
        temporal_validity: Optional[str] = None,
    ) -> CapabilityReadinessAssessment:
        """Create a NOT_READY assessment for missing data cases."""
        assessed_at = datetime.now(timezone.utc).isoformat()
        assessment_id = f"readiness_{uuid.uuid4().hex[:16]}"

        assessment = CapabilityReadinessAssessment(
            assessment_id=assessment_id,
            capability_id=capability_id,
            capability_risk_level=capability_risk_level,
            governance_maturity_level=governance_maturity_level,
            verdict=ReadinessVerdict.NOT_READY,
            gap_analysis=gap_analysis,
            required_mitigations=["Provide complete capability specification and governance context"],
            assessed_at=assessed_at,
            assessed_by=assessed_by,
            temporal_validity=temporal_validity,
        )

        deterministic_hash = self._compute_hash(assessment)

        # Recreate with hash
        assessment = CapabilityReadinessAssessment(
            assessment_id=assessment_id,
            capability_id=capability_id,
            capability_risk_level=capability_risk_level,
            governance_maturity_level=governance_maturity_level,
            verdict=ReadinessVerdict.NOT_READY,
            gap_analysis=gap_analysis,
            required_mitigations=["Provide complete capability specification and governance context"],
            assessed_at=assessed_at,
            assessed_by=assessed_by,
            temporal_validity=temporal_validity,
            deterministic_hash=deterministic_hash,
        )

        self._store.append(assessment)

        return assessment

    def _compute_hash(self, assessment: CapabilityReadinessAssessment) -> str:
        """Compute deterministic hash for replay validation."""
        hash_input = json.dumps({
            "capability_id": assessment.capability_id,
            "capability_risk_level": assessment.capability_risk_level.value,
            "governance_maturity_level": assessment.governance_maturity_level.value,
            "verdict": assessment.verdict.value,
            "assessed_by": assessment.assessed_by,
        }, sort_keys=True)
        return hashlib.sha256(hash_input.encode()).hexdigest()

    def _emit_trace_event(self, assessment: CapabilityReadinessAssessment) -> None:
        """Emit trace event for readiness assessment."""
        if self._trace_emitter is None:
            return

        try:
            self._trace_emitter.emit(
                event_type="capability_readiness_evaluated",
                actor="capability_readiness_evaluator",
                input_state={
                    "capability_id": assessment.capability_id,
                },
                output_state={
                    "assessment_id": assessment.assessment_id,
                    "capability_risk_level": assessment.capability_risk_level.value,
                    "governance_maturity_level": assessment.governance_maturity_level.value,
                    "verdict": assessment.verdict.value,
                    "deterministic_hash": assessment.deterministic_hash,
                },
                verdict="pass",
            )
        except Exception as exc:
            logger.warning("Trace emission failed: %s", exc)
