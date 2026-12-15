"""
GDPR Art 35 DPIA Triggers — WQ-UNI-369.

Nine trigger criteria per Art 35(1) + WP29 guidance for determining
whether a DPIA is required before processing begins.

Reference: WP29 Guidelines on Data Protection Impact Assessment (WP248rev1)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional, Tuple


# ---------------------------------------------------------------------------
# Trigger criteria enumeration
# ---------------------------------------------------------------------------

class TriggerCriterion(str, Enum):
    """
    Nine DPIA trigger criteria per Art 35(1) and WP29 guidance.

    Values:
        SYSTEMATIC_MONITORING: Systematic monitoring of behaviour
        LARGE_SCALE_SPECIAL_CATEGORY: Large-scale processing of special category data
        LARGE_SCALE_CRIMINAL_DATA: Large-scale processing of data relating to criminal convictions
        PUBLIC_ACCESS_LARGE_SCALE: Public access processing at large scale
        PROFILING_LEGAL_SIGNIFICANT: Profiling with legal/significant effects
        DATA_MINIMIZATION_INFERENCE: Data minimization tech inference
        INVISIBLE_PROCESSING: Invisible processing / behavioral monitoring
        CROSS_BORDER_INADEQUATE: Cross-border transfers with inadequate safeguards
        VULNERABLE_SUBJECTS: Vulnerable data subjects (children, mentally incapacitated)
    """
    SYSTEMATIC_MONITORING = "systematic_monitoring"
    LARGE_SCALE_SPECIAL_CATEGORY = "large_scale_special_category"
    LARGE_SCALE_CRIMINAL_DATA = "large_scale_criminal_data"
    PUBLIC_ACCESS_LARGE_SCALE = "public_access_large_scale"
    PROFILING_LEGAL_SIGNIFICANT = "profiling_legal_significant"
    DATA_MINIMIZATION_INFERENCE = "data_minimization_inference"
    INVISIBLE_PROCESSING = "invisible_processing"
    CROSS_BORDER_INADEQUATE = "cross_border_inadequate"
    VULNERABLE_SUBJECTS = "vulnerable_subjects"


# ---------------------------------------------------------------------------
# Requirement result
# ---------------------------------------------------------------------------

class DPIARequirementStatus(str, Enum):
    """Result of DPIA requirement evaluation."""
    REQUIRED = "required"
    NOT_REQUIRED = "not_required"


@dataclass(frozen=True)
class DPIARequirementResult:
    """
    Result of evaluating whether a DPIA is required.

    Fields:
        processing_activity_id: The processing activity evaluated.
        status: REQUIRED or NOT_REQUIRED.
        trigger_criteria: List of trigger criteria that were met (empty if not required).
        assessed_at: ISO8601 timestamp (optional, defaults to now).
    """
    processing_activity_id: str
    status: DPIARequirementStatus
    trigger_criteria: Tuple[TriggerCriterion, ...] = field(default_factory=tuple)
    assessed_at: Optional[str] = None

    @property
    def summary(self) -> str:
        """Human-readable summary of triggered criteria."""
        if not self.trigger_criteria:
            return "DPIA not required"
        names = [c.value for c in self.trigger_criteria]
        return f"DPIA required — triggers: {', '.join(names)}"

    def to_dict(self) -> dict:
        return {
            "processing_activity_id": self.processing_activity_id,
            "status": self.status.value,
            "trigger_criteria": [c.value for c in self.trigger_criteria],
            "assessed_at": self.assessed_at,
        }


# ---------------------------------------------------------------------------
# Special category data markers
# ---------------------------------------------------------------------------

SPECIAL_CATEGORY_DATA: frozenset[str] = frozenset({
    "racial_ethnic_origin",
    "political_opinion",
    "religious_philosophical_belief",
    "trade_union_membership",
    "genetic_data",
    "biometric_data",
    "health_data",
    "sex_life_sexual_orientation",
    "criminal_conviction_data",  # separate trigger but often treated similarly
})

VULNERABLE_SUBJECT_MARKERS: frozenset[str] = frozenset({
    "children",
    "mentally_incapacitated",
    "elderly",
    "refugees_asylum_seekers",
    "other_vulnerable_groups",
})


# ---------------------------------------------------------------------------
# DPIA Required Evaluator
# ---------------------------------------------------------------------------

class DPIARequiredEvaluator:
    """
    Evaluates whether a DPIA is required for a given processing activity.

    Implements the nine Art 35(1) + WP29 trigger criteria.

    Usage::

        evaluator = DPIARequiredEvaluator()
        result = evaluator.evaluate(processing_activity)
        if result.status == DPIARequirementStatus.REQUIRED:
            # DPIA is mandatory before processing
    """

    def evaluate(self, activity: ProcessingActivity) -> DPIARequirementResult:
        """
        Evaluate all nine trigger criteria against the processing activity.

        Parameters
        ----------
        activity : ProcessingActivity
            The processing activity to evaluate.

        Returns
        -------
        DPIARequirementResult
            Frozen result with status and list of triggered criteria.
        """
        triggered: List[TriggerCriterion] = []

        # Criterion 1: Systematic monitoring of behaviour
        if activity.is_systematic_monitoring:
            triggered.append(TriggerCriterion.SYSTEMATIC_MONITORING)

        # Criterion 2: Large-scale processing of special category data
        if self._is_large_scale_special_category(activity):
            triggered.append(TriggerCriterion.LARGE_SCALE_SPECIAL_CATEGORY)

        # Criterion 3: Large-scale processing of data relating to criminal convictions
        if self._is_large_scale_criminal_data(activity):
            triggered.append(TriggerCriterion.LARGE_SCALE_CRIMINAL_DATA)

        # Criterion 4: Public access processing at large scale
        if self._is_public_access_large_scale(activity):
            triggered.append(TriggerCriterion.PUBLIC_ACCESS_LARGE_SCALE)

        # Criterion 5: Profiling with legal or significant effects
        if self._is_profiling_legal_significant(activity):
            triggered.append(TriggerCriterion.PROFILING_LEGAL_SIGNIFICANT)

        # Criterion 6: Data minimization technology inference
        if self._is_data_minimization_inference(activity):
            triggered.append(TriggerCriterion.DATA_MINIMIZATION_INFERENCE)

        # Criterion 7: Invisible processing / behavioral monitoring
        if activity.uses_invisible_processing:
            triggered.append(TriggerCriterion.INVISIBLE_PROCESSING)

        # Criterion 8: Cross-border transfers with inadequate safeguards
        if self._is_cross_border_inadequate(activity):
            triggered.append(TriggerCriterion.CROSS_BORDER_INADEQUATE)

        # Criterion 9: Vulnerable data subjects
        if self._is_vulnerable_subjects(activity):
            triggered.append(TriggerCriterion.VULNERABLE_SUBJECTS)

        status = DPIARequirementStatus.REQUIRED if triggered else DPIARequirementStatus.NOT_REQUIRED

        return DPIARequirementResult(
            processing_activity_id=activity.processing_activity_id,
            status=status,
            trigger_criteria=tuple(triggered),
        )

    # -------------------------------------------------------------------------
    # Private evaluation helpers
    # -------------------------------------------------------------------------

    def _is_large_scale_special_category(self, activity: ProcessingActivity) -> bool:
        """Large-scale processing of special category data (Art 35(1)(b))."""
        if not activity.is_large_scale:
            return False
        return bool(
            set(activity.data_categories) & SPECIAL_CATEGORY_DATA
        )

    def _is_large_scale_criminal_data(self, activity: ProcessingActivity) -> bool:
        """Large-scale processing of data relating to criminal convictions (Art 35(1)(c))."""
        if not activity.is_large_scale:
            return False
        return "criminal_conviction_data" in activity.data_categories

    def _is_public_access_large_scale(self, activity: ProcessingActivity) -> bool:
        """
        Public access processing at large scale.

        Not a direct Art 35(1) trigger but referenced in WP29 guidance for
        systems making automated decisions significantly affecting individuals.
        """
        if not activity.is_large_scale:
            return False
        # Check if any operation implies public accessibility
        public_ops = {"public_disclosure", "public_access", "public_matching"}
        return bool(set(activity.processing_operations) & public_ops)

    def _is_profiling_legal_significant(self, activity: ProcessingActivity) -> bool:
        """
        Profiling with legal or similarly significant effects (Art 35(1)(d)).

        Only triggers when BOTH profiling is involved AND effects are
        legal or similarly significant — not just any profiling.
        """
        return (
            activity.involves_profiling
            and activity.profiling_legal_significant_effect
        )

    def _is_data_minimization_inference(self, activity: ProcessingActivity) -> bool:
        """
        Processing that uses technical data minimization or inference techniques.

        Art 35(1)(e) — technologies that process data in ways that
        individuals may not anticipate or consent to.
        """
        inference_ops = {"inference", "prediction", "profiling", "pattern_recognition", "ml_processing"}
        return bool(set(activity.processing_operations) & inference_ops)

    def _is_cross_border_inadequate(self, activity: ProcessingActivity) -> bool:
        """
        Cross-border data transfers with inadequate safeguards (Art 35(1)(f)).

        Triggers when:
        - Cross-border transfer is involved AND
        - Adequacy is "inadequate" (no SCCs, BCRs, or adequacy decision)
        """
        if not activity.involves_cross_border_transfer:
            return False
        return activity.transfer_adequacy == "inadequate"

    def _is_vulnerable_subjects(self, activity: ProcessingActivity) -> bool:
        """
        Processing targeting vulnerable data subjects (Art 35(1)(h)).

        Includes children and mentally incapacitated individuals.
        """
        return bool(
            set(activity.vulnerable_subjects) & VULNERABLE_SUBJECT_MARKERS
        )


# ---------------------------------------------------------------------------
# Convenience function
# ---------------------------------------------------------------------------

def is_dpia_required(activity: ProcessingActivity) -> DPIARequirementResult:
    """
    Evaluate whether a DPIA is required for the given processing activity.

    Shortcut for DPIARequiredEvaluator().evaluate(activity).

    Parameters
    ----------
    activity : ProcessingActivity
        The processing activity to evaluate.

    Returns
    -------
    DPIARequirementResult
        Frozen result with status and triggered criteria.
    """
    return DPIARequiredEvaluator().evaluate(activity)


# ---------------------------------------------------------------------------
# Processing Activity (input type for trigger evaluation)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ProcessingActivity:
    """
    Input type for DPIA trigger evaluation.

    This is NOT the ProcessingDescription from the schema — this is the
    raw input from the system registration before DPIA workflow begins.

    Fields:
        processing_activity_id: Unique identifier.
        data_categories: Categories of data processed.
        processing_operations: Operations performed.
        is_systematic_monitoring: Criterion 1 trigger.
        is_large_scale: Scale threshold for criteria 2/3/4.
        involves_profiling: Criterion 5 trigger (part 1).
        profiling_legal_significant_effect: Criterion 5 trigger (part 2).
        uses_invisible_processing: Criterion 7 trigger.
        involves_cross_border_transfer: Criterion 8 trigger (part 1).
        transfer_adequacy: "adequate" | "safeguards" | "inadequate" | None — Criterion 8 (part 2).
        vulnerable_subjects: Subjects who may be vulnerable (children, etc.).
        purpose: Stated purpose of processing.
    """
    processing_activity_id: str
    data_categories: Tuple[str, ...]
    processing_operations: Tuple[str, ...]
    is_systematic_monitoring: bool
    is_large_scale: bool
    involves_profiling: bool
    profiling_legal_significant_effect: bool
    uses_invisible_processing: bool
    involves_cross_border_transfer: bool
    transfer_adequacy: Optional[str]  # "adequate" | "safeguards" | "inadequate" | None
    vulnerable_subjects: Tuple[str, ...]
    purpose: str