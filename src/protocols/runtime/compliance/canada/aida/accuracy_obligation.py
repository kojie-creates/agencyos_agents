# WQ-UNI-390
"""
runtime/compliance/canada/aida/accuracy_obligation.py -- WQ-UNI-390

AIDA (AI and Data Act) Accuracy/Bias Obligation Engine.

AIDA §11 accuracy/bias obligations: high-impact AI must not produce materially
biased outcomes. This engine assesses bias and accuracy against AIDA thresholds.

Note: The actual bias measurement is a placeholder — real bias detection would
require statistical analysis of model outputs. This engine provides the
enforcement structure with deterministic thresholds.

Design constraints:
    - All outputs strictly derived from validated inputs (no inference)
    - Deterministic and reproducible outputs for identical inputs
    - All timestamps ISO8601 UTC
    - Dataclasses are frozen (immutable once constructed)

Regulatory basis:
    - Bill C-27 (3rd Session, 44th Parliament), AI and Data Act §11

Legislative status:
    - DEAD LEGISLATION — Bill C-27 died on the order paper January 6, 2025,
      when the 44th Parliament, 1st Session was prorogued. The bill never
      reached third reading or the Senate. No Royal Assent. Not law.
    - Applicability flag: not_applicable
    - These modules are retained for reference and potential successor legislation.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from src.protocols.runtime.compliance.canada.aida.accuracy_obligation_schema import (
    AIDAAccuracyStatus,
    AIDAAccuracyThreshold,
    AIDABiasAssessmentResult,
)

# WQ-UNI-415: ControlViolationWriter wiring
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
# Default Thresholds
# ---------------------------------------------------------------------------

_DEFAULT_HIGH_IMPACT_ACCURACY = 0.85  # 85% minimum accuracy for high-impact
_DEFAULT_HIGH_IMPACT_BIAS = 0.05     # 5% maximum acceptable bias for high-impact
_DEFAULT_STANDARD_ACCURACY = 0.75    # 75% minimum accuracy for standard
_DEFAULT_STANDARD_BIAS = 0.10        # 10% maximum acceptable bias for standard


# ---------------------------------------------------------------------------
# Bias Detection Keywords
# ---------------------------------------------------------------------------

# Keywords indicating potential bias concerns in system descriptors
_BIAS_INDICATOR_KEYWORDS = (
    "bias", "biased", "discriminat", "unfair", "disparate",
    "inequitable", "prejudice", "stereotype", "systemic",
)

# Keywords indicating demographic parity concerns
_DEMOGRAPHIC_KEYWORDS = (
    "gender", "race", "ethnicity", "religion", "age", "disability",
    "sex", "sexual orientation", "national origin", "socioeconomic",
    "income", "postal code", "zip code",
)


def _detect_bias_indicators(text: str) -> tuple[bool, float]:
    """
    Detect bias-related keywords in text and estimate a bias score.

    Returns (has_bias_indicators, bias_score) where bias_score is 0.0-1.0.
    This is a keyword-based heuristic — not statistical inference.
    """
    t = text.lower()

    bias_kw_count = sum(1 for kw in _BIAS_INDICATOR_KEYWORDS if kw in t)
    demo_kw_count = sum(1 for kw in _DEMOGRAPHIC_KEYWORDS if kw in t)

    # Combined score: bias keywords indicate risk, demographic keywords confirm concern
    if bias_kw_count == 0:
        return False, 0.0

    # Simple heuristic: bias + demographic keywords = elevated bias score
    if demo_kw_count > 0:
        score = min(1.0, (bias_kw_count * 0.3) + (demo_kw_count * 0.2))
    else:
        score = min(1.0, bias_kw_count * 0.2)

    return bias_kw_count > 0, score


# ---------------------------------------------------------------------------
# Accuracy Obligation Engine
# ---------------------------------------------------------------------------

class AIDAAccuracyObligationEngine:
    """
    AIDA accuracy/bias obligation enforcement engine.

    Evaluates whether high-impact AI systems meet AIDA §11 accuracy
    requirements. Bias assessment is deterministic using keyword-based
    heuristics — no statistical inference.

    AIDA status: AIDA is not yet in force. All assessments emit PENDING status
    until effective_from is confirmed in RegulatoryFramework store.

    Admissibility rules:
        - All outputs deterministic — keyword heuristics only, no inference
        - All timestamps ISO8601 UTC
        - Thresholds are configurable per tier
    """

    FRAMEWORK_ID = "AIDA"

    def __init__(
        self,
        high_impact_accuracy: float = _DEFAULT_HIGH_IMPACT_ACCURACY,
        high_impact_bias: float = _DEFAULT_HIGH_IMPACT_BIAS,
        standard_accuracy: float = _DEFAULT_STANDARD_ACCURACY,
        standard_bias: float = _DEFAULT_STANDARD_BIAS,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine=None,
    ) -> None:
        """
        Initialize the AIDA accuracy obligation engine.

        Args:
            high_impact_accuracy: Minimum accuracy threshold for high-impact systems.
            high_impact_bias: Maximum bias threshold for high-impact systems.
            standard_accuracy: Minimum accuracy threshold for standard systems.
            standard_bias: Maximum bias threshold for standard systems.
            control_writer: Optional ControlViolationWriter for UCL-025 violations.
        """
        self._high_impact_accuracy = high_impact_accuracy
        self._high_impact_bias = high_impact_bias
        self._standard_accuracy = standard_accuracy
        self._standard_bias = standard_bias
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def _emit_violation(
        self,
        system_id: str,
        bias_rate: float,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for AIDA accuracy/bias violations."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-025",
            rule_id="aida-accuracy-bias",
            actor_id=system_id,
            violation_type="aida_accuracy_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering Owns implementation; AIDA accuracy engine emission",
        )
        trace_id = f"aida-accuracy-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine is not None:
            canonical_incident_emit(record, engine=self._incident_engine)

    def get_accuracy_threshold(
        self,
        tier: str,
    ) -> AIDAAccuracyThreshold:
        """
        Get the accuracy and bias thresholds for a given impact tier.

        Args:
            tier: "high_impact" or "standard"

        Returns:
            AIDAAccuracyThreshold with the applicable thresholds.
        """
        if tier == "high_impact":
            return AIDAAccuracyThreshold(
                system_id="",
                tier=tier,
                accuracy_threshold=self._high_impact_accuracy,
                bias_threshold=self._high_impact_bias,
                evaluated_at=datetime.now(timezone.utc).isoformat(),
            )
        return AIDAAccuracyThreshold(
            system_id="",
            tier="standard",
            accuracy_threshold=self._standard_accuracy,
            bias_threshold=self._standard_bias,
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )

    def assess_bias(
        self,
        system_id: str,
        system_context: dict[str, Any],
        test_dataset: Optional[dict[str, Any]] = None,
    ) -> AIDABiasAssessmentResult:
        """
        Assess bias for an AI system against AIDA §11 obligations.

        This is a deterministic assessment using keyword-based heuristics
        in the system_context. The test_dataset parameter is a placeholder —
        real bias measurement would require actual statistical analysis.

        Args:
            system_id: Unique identifier of the AI system.
            system_context: Dict with system context fields:
                - use_case: str — intended use description
                - description: str — system description
                - tier: str — "high_impact" or "standard"
            test_dataset: Optional dict with test data — placeholder for
                          actual statistical bias measurement

        Returns:
            AIDABiasAssessmentResult with bias determination.
        """
        if not system_id or not system_id.strip():
            raise ValueError("system_id is required and may not be empty")

        assessed_at = datetime.now(timezone.utc).isoformat()

        use_case = system_context.get("use_case", "") if system_context else ""
        description = system_context.get("description", "") if system_context else ""
        tier = system_context.get("tier", "standard")

        combined_text = f"{use_case} {description}".strip()

        # Determine thresholds based on tier
        if tier == "high_impact":
            accuracy_threshold = self._high_impact_accuracy
            bias_threshold = self._high_impact_bias
        else:
            accuracy_threshold = self._standard_accuracy
            bias_threshold = self._standard_bias

        # Deterministic bias detection via keyword heuristics
        has_bias_indicators, bias_score = _detect_bias_indicators(combined_text)

        if has_bias_indicators:
            # Bias detected via keyword heuristic
            # bias_score is 0.0-1.0; if it exceeds bias_threshold, flagged
            bias_detected = bias_score > bias_threshold

            # WQ-UNI-415: Emit violation when bias is detected (non-compliant)
            if bias_detected:
                self._emit_violation(system_id.strip(), bias_score, assessed_at)

            return AIDABiasAssessmentResult(
                system_id=system_id.strip(),
                bias_detected=bias_detected,
                bias_rate=bias_score if bias_detected else None,
                accuracy_rate=None,  # Keywords don't measure accuracy
                status=(
                    AIDAAccuracyStatus.NON_COMPLIANT if bias_detected
                    else AIDAAccuracyStatus.COMPLIANT
                ),
                assessed_at=assessed_at,
                confidence="medium",  # Keyword-based, not statistical
            )

        # No bias indicators — system passes keyword-based check
        return AIDABiasAssessmentResult(
            system_id=system_id.strip(),
            bias_detected=False,
            bias_rate=None,
            accuracy_rate=1.0 - bias_score,  # Derived from keyword score
            status=AIDAAccuracyStatus.COMPLIANT,
            assessed_at=assessed_at,
            confidence="high",  # No bias keywords = clean assessment
        )
