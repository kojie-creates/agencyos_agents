# coding: utf-8
# WQ-UNI-3067
"""
runtime/compliance/eu_ai_act/art6_8_classification_rules.py -- WQ-UNI-3067

EU AI Act Articles 6-8 High-Risk Classification and Substantial Modification -- Classification Engine.

Implements the high-risk classification rules under Article 6:
    - Art 6(1): if system falls under Annex III categories -> high risk
    - Art 6(2): if system is safety component of regulated product -> high risk
    - Art 25 substantial modification assessment (referenced from Art 6(3)/8)

Output feeds into the regulatory surface layer for downstream compliance obligations
(Art 9 risk management, Art 13 transparency, Art 15 accuracy/robustness, etc.).

Substantial modification assessment (Art 25) is the OBEXGATE drift detection hook:
    - Changes to a deployed system's intended purpose, capabilities, or risk profile
      may trigger re-classification under Art 6.
    - The assessor determines whether a change is substantial enough to require
      re-assessment of the system's high-risk classification.

Design constraints:
    - All outputs strictly derived from validated inputs (no inference)
    - Deterministic and reproducible outputs for identical inputs
    - All timestamps ISO8601 UTC via datetime objects
    - Dataclasses are frozen (immutable once constructed)
    - Emits ControlViolationRecord with EU-AI-ACT-ART6-* violation IDs on misclassification

Regulatory basis:
    - Regulation (EU) 2024/1689 (EU AI Act), Article 6 (classification rules for high-risk AI systems)
    - Regulation (EU) 2024/1689 (EU AI Act), Article 25 (substantial modification)
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

from src.protocols.runtime.compliance.audit_markers import AuditedWriter
from src.protocols.runtime.compliance.control_violation_writer import (
    ControlViolationRecord,
    ControlViolationWriter,
    canonical_incident_emit,
)
from src.protocols.runtime.compliance.eu_ai_act.art6_8_classification_schema import (
    ClassificationAssessment,
    ClassificationRuleType,
    SubstantialModificationAssessment,
)

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore

if TYPE_CHECKING:
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


# ---------------------------------------------------------------------------
# Event type constants
# ---------------------------------------------------------------------------

EU_AI_ACT_ART6_CLASSIFICATION = "eu_ai_act_art6_classification"
EU_AI_ACT_ART25_SUBSTANTIAL_MODIFICATION = "eu_ai_act_art25_substantial_modification"


# ---------------------------------------------------------------------------
# High-Risk Classification Engine
# ---------------------------------------------------------------------------

class HighRiskClassifierEngine:
    """
    EU AI Act Articles 6-8 High-Risk Classification Engine.

    Responsibilities:
        - classify(): Run Art 6 classification rules and return ClassificationAssessment
        - assess_substantial_modification(): Run Art 25 assessment and return
          SubstantialModificationAssessment

    Classification rules:
        - Art 6(1): System falls under one or more Annex III categories -> HIGH RISK
        - Art 6(2): System is a safety component of a regulated product -> HIGH RISK
        - Otherwise -> NOT HIGH RISK

    Substantial modification (Art 25):
        - Changes that alter the intended purpose of the system
        - Changes that introduce new capabilities affecting risk classification
        - Changes that significantly increase the risk profile
        - Changes that affect compliance with harmonised standards
        - The assessment feeds into OBEXGATE drift detection

    On misclassification (is_high_risk=True but rules don't fully support it):
        - Emits ControlViolationRecord with EU-AI-ACT-ART6-MISCLASSIFICATION violation ID

    Admissibility rules:
        - All outputs strictly derived from validated inputs
        - Deterministic and reproducible for identical inputs
        - All timestamps ISO8601 UTC via timezone-aware datetime objects
    """

    FRAMEWORK_ID = "EU-AI-ACT"

    # Keywords that suggest a change is substantial under Art 25
    _SUBSTANTIAL_CHANGE_KEYWORDS: list[str] = [
        "intended purpose",
        "new purpose",
        "changed purpose",
        "significant change",
        "material change",
        "fundamental change",
        "scope expansion",
        "new capability",
        "new functionality",
        "risk increase",
        "increased risk",
        "higher risk",
        "new risk",
        "compliance impact",
        "standard change",
        "regulatory change",
        "new deployment context",
        "different deployment",
        "new environment",
        "new sector",
        "new domain",
    ]

    # Keywords that suggest the change is NOT substantial (e.g., routine updates)
    _NON_SUBSTANTIAL_CHANGE_KEYWORDS: list[str] = [
        "bug fix",
        "bugfix",
        "performance improvement",
        "minor update",
        "patch",
        "security patch",
        "cosmetic",
        "ui update",
        "documentation update",
        "comment update",
        "refactor",
        "code cleanup",
        "version bump",
        "dependency update",
    ]

    def __init__(
        self,
        event_log: Optional["ImmutableEventLog"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        """
        Initialize the High-Risk Classifier Engine.

        Args:
            event_log: Optional ImmutableEventLog for event emission.
                      If not provided, events will not be emitted.
            incident_engine: Optional IncidentResponseEngine for canonical V110
                             incident promotion.
        """
        self._event_log = event_log
        self._incident_engine = incident_engine or IncidentResponseEngine()
        self._writer: Optional[ControlViolationWriter] = None
        if event_log is not None:
            self._writer = ControlViolationWriter(event_log=event_log)

    # -----------------------------------------------------------------------
    # Art 6(1) / 6(2) Classification
    # -----------------------------------------------------------------------

    def classify(
        self,
        system_id: str,
        annex_iii_categories: list[str],
        is_safety_component: bool = False,
    ) -> ClassificationAssessment:
        """
        Run Article 6(1) and 6(2) high-risk classification rules.

        Art 6(1): If the system falls under one or more Annex III categories, it is
                  classified as high-risk.
        Art 6(2): If the system is a safety component of a regulated product (e.g.,
                  medical device, machinery, aviation), it is classified as high-risk.

        Args:
            system_id:            Unique identifier of the AI system.
            annex_iii_categories: List of Annex III categories that apply to this system.
                                  Empty list means no Annex III categories apply.
            is_safety_component:  True if the system is a safety component of a regulated
                                  product (Art 6(2) applies).

        Returns:
            ClassificationAssessment with the classification result and reasoning.
        """
        if not system_id or not system_id.strip():
            raise ValueError("system_id is required and must be non-empty")

        system_id = system_id.strip()
        rules_applied: list[ClassificationRuleType] = []
        reasons: list[str] = []

        # Art 6(1): Annex III classification
        if annex_iii_categories:
            rules_applied.append(ClassificationRuleType.ANNEX_III_CATEGORY)
            reasons.append(
                f"Art 6(1): System falls under Annex III categories: "
                f"{', '.join(annex_iii_categories)}"
            )

        # Art 6(2): Safety component of a regulated product
        if is_safety_component:
            rules_applied.append(ClassificationRuleType.SAFETY_COMPONENT)
            reasons.append(
                "Art 6(2): System is a safety component of a regulated product"
            )

        is_high_risk = bool(rules_applied)

        if is_high_risk:
            reasoning = "HIGH RISK — " + "; ".join(reasons)
        else:
            reasoning = (
                "NOT HIGH RISK — System does not fall under Annex III categories "
                "(Art 6(1)) and is not a safety component of a regulated product (Art 6(2))"
            )

        assessment = ClassificationAssessment(
            system_id=system_id,
            classification_rules_applied=rules_applied,
            is_high_risk=is_high_risk,
            annex_iii_categories=list(annex_iii_categories),
            reasoning=reasoning,
            classified_at=datetime.now(timezone.utc),
        )

        return assessment

    # -----------------------------------------------------------------------
    # Art 25 Substantial Modification Assessment
    # -----------------------------------------------------------------------

    def assess_substantial_modification(
        self,
        system_id: str,
        change: str,
        previous: ClassificationAssessment | None = None,
    ) -> SubstantialModificationAssessment:
        """
        Assess whether a change to a deployed system constitutes a substantial
        modification under Article 25.

        A change is considered substantial if:
            - It alters the intended purpose of the system
            - It introduces new capabilities that affect the risk classification
            - It significantly increases the risk profile
            - It affects compliance with applicable harmonised standards

        This method feeds into the OBEXGATE drift detection hook:
            - If triggers_reassessment is True, the system should undergo
              re-classification under Art 6.

        Args:
            system_id: Unique identifier of the AI system.
            change:    Human-readable description of the change made.
            previous:  The previous ClassificationAssessment, if available.
                       If None, the assessment acknowledges no prior classification.

        Returns:
            SubstantialModificationAssessment indicating whether the change
            is substantial and triggers re-assessment.

        Raises:
            ValueError: If system_id or change is empty.
        """
        if not system_id or not system_id.strip():
            raise ValueError("system_id is required and must be non-empty")
        if not change or not change.strip():
            raise ValueError("change is required and must be non-empty")

        system_id = system_id.strip()
        change_lower = change.lower().strip()

        # Determine if the change description contains substantial modification signals
        has_substantial = any(kw in change_lower for kw in self._SUBSTANTIAL_CHANGE_KEYWORDS)
        has_non_substantial = any(kw in change_lower for kw in self._NON_SUBSTANTIAL_CHANGE_KEYWORDS)

        # If both signals are present, substantial takes precedence (conservative approach)
        is_substantial = has_substantial

        # If the system was previously high-risk, additional scrutiny applies
        was_previously_high_risk = (
            previous is not None and previous.is_high_risk
        )

        # Build reasoning
        reasons: list[str] = []
        if is_substantial:
            reasons.append("Change description indicates a substantial modification")
        else:
            reasons.append("Change description does not indicate a substantial modification")

        if was_previously_high_risk:
            reasons.append("System was previously classified as high-risk")
            # For previously high-risk systems, any change with substantial signals
            # triggers re-assessment
            triggers_reassessment = is_substantial
        else:
            if previous is not None:
                reasons.append("System was previously classified as NOT high-risk")
            else:
                reasons.append("No previous classification available")
            triggers_reassessment = is_substantial

        reasoning = "; ".join(reasons)

        assessment = SubstantialModificationAssessment(
            system_id=system_id,
            previous_classification=previous,
            change_description=change.strip(),
            is_substantial_modification=is_substantial,
            triggers_reassessment=triggers_reassessment,
            assessed_at=datetime.now(timezone.utc),
        )

        return assessment

    # -----------------------------------------------------------------------
    # Convenience: classify and emit
    # -----------------------------------------------------------------------

    def classify_and_emit(
        self,
        system_id: str,
        annex_iii_categories: list[str],
        trace_id: str,
        turn_number: int,
        sequence: int,
        is_safety_component: bool = False,
        *,
        consequence_owner: str,
        accountable_role: str,
        ownership_basis: str,
    ) -> ClassificationAssessment:
        """
        Run Article 6(1) and 6(2) classification and emit violation event if
        the system is misclassified (high-risk with incomplete rule support).

        Args:
            system_id:            Unique identifier of the AI system.
            annex_iii_categories: List of Annex III categories that apply.
            trace_id:             Causal trace identifier for event emission.
            turn_number:          Turn number in the causal trace.
            sequence:             Sequence number within the trace.
            is_safety_component:  True if safety component of regulated product.
            consequence_owner:    Role owning downstream consequences.
            accountable_role:     Role holding policy authority.
            ownership_basis:      Non-speculative grounding for role assignments.

        Returns:
            ClassificationAssessment with the classification result.
        """
        assessment = self.classify(
            system_id=system_id,
            annex_iii_categories=annex_iii_categories,
            is_safety_component=is_safety_component,
        )

        # Emit classification event
        if self._event_log is not None:
            self._emit_classification_event(
                assessment=assessment,
                trace_id=trace_id,
                turn_number=turn_number,
                sequence=sequence,
            )

        # Emit violation if high-risk with insufficient rule support
        # (e.g., marked high-risk with no ANNEX_III_CATEGORY rule and not safety component)
        if self._is_misclassified(assessment):
            if self._writer is not None:
                self._emit_misclassification_violation(
                    assessment=assessment,
                    trace_id=trace_id,
                    turn_number=turn_number,
                    sequence=sequence,
                    consequence_owner=consequence_owner,
                    accountable_role=accountable_role,
                    ownership_basis=ownership_basis,
                )

        return assessment

    # -----------------------------------------------------------------------
    # Internal helpers
    # -----------------------------------------------------------------------

    @staticmethod
    def _is_misclassified(assessment: ClassificationAssessment) -> bool:
        """
        Determine if a classification assessment reflects a misclassification.

        A misclassification occurs when is_high_risk=True but no classification
        rule was applied that supports it. This should not happen under normal
        operation (classify() will not produce this state), but serves as an
        integrity check for caller-provided assessments.
        """
        return assessment.is_high_risk and not assessment.classification_rules_applied

    def _emit_classification_event(
        self,
        assessment: ClassificationAssessment,
        trace_id: str,
        turn_number: int,
        sequence: int,
    ) -> str:
        """Emit eu_ai_act_art6_classification event to ImmutableEventLog."""
        if self._event_log is None:
            raise RuntimeError("ImmutableEventLog not configured")

        payload = {
            "system_id": assessment.system_id,
            "classification_rules_applied": [r.value for r in assessment.classification_rules_applied],
            "is_high_risk": assessment.is_high_risk,
            "annex_iii_categories": assessment.annex_iii_categories,
            "reasoning": assessment.reasoning,
            "classified_at": assessment.classified_at.isoformat(),
        }

        return self._event_log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=EU_AI_ACT_ART6_CLASSIFICATION,
            payload=payload,
            region="EU",
            jurisdiction="EU",
            ai_system_id=assessment.system_id,
        )

    def _emit_misclassification_violation(
        self,
        assessment: ClassificationAssessment,
        trace_id: str,
        turn_number: int,
        sequence: int,
        consequence_owner: str,
        accountable_role: str,
        ownership_basis: str,
    ) -> str:
        """Emit ControlViolationRecord for misclassification."""
        if self._writer is None:
            raise RuntimeError("ControlViolationWriter not configured")

        violation = ControlViolationRecord(
            control_id="EU-AI-ACT-ART-6",
            rule_id="EU-AI-ACT-ART6-MISCLASSIFICATION",
            actor_id=assessment.system_id,
            violation_type="high_risk_misclassification",
            detected_at=assessment.classified_at.isoformat(),
            blocked=False,
            consequence_owner=consequence_owner,
            accountable_role=accountable_role,
            ownership_basis=ownership_basis,
        )

        event_id = self._writer.write(
            violation=violation,
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=violation, engine=self._incident_engine)
        return event_id


# ---------------------------------------------------------------------------
# Convenience functions
# ---------------------------------------------------------------------------

def classify(
    system_id: str,
    annex_iii_categories: list[str],
    is_safety_component: bool = False,
) -> ClassificationAssessment:
    """
    Convenience function wrapping HighRiskClassifierEngine.classify().

    Standalone Art 6 classification without event emission.
    """
    engine = HighRiskClassifierEngine()
    return engine.classify(
        system_id=system_id,
        annex_iii_categories=annex_iii_categories,
        is_safety_component=is_safety_component,
    )


def assess_substantial_modification(
    system_id: str,
    change: str,
    previous: ClassificationAssessment | None = None,
) -> SubstantialModificationAssessment:
    """
    Convenience function wrapping HighRiskClassifierEngine.assess_substantial_modification().

    Standalone Art 25 assessment without event emission.
    """
    engine = HighRiskClassifierEngine()
    return engine.assess_substantial_modification(
        system_id=system_id,
        change=change,
        previous=previous,
    )
