"""
GDPR Art 22 Enforcement Gate — WQ-UNI-367.

Main gate evaluation logic for GDPR Article 22 automated decision-making.

Gate verdict logic:
  1. Verify Art 5 legitimacy_basis precondition (ATTESTATION_EXISTS)
     → BLOCKED if not satisfied
  2. Determine scope via is_art22_in_scope()
     → APPROVED (threshold not met) if out of scope
  3. Evaluate all four exception conditions independently
     → APPROVED if ANY exception applies
  4. If in scope AND no exception applies
     → BLOCKED (human review required)
  5. If BLOCKED AND human_review_submission provided AND approved
     → CONDITIONAL_APPROVED

Verdicts:
  - APPROVED: automated decision may proceed
  - BLOCKED: human review required before proceeding
  - CONDITIONAL_APPROVED: automated decision may proceed with human review on record

Regulatory basis: GDPR Art 22(1)-(3)
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.compliance.gdpr.art22.schema import (
    Art22Attestation,
    GateVerdict,
    ExceptionResult,
    ExceptionType,
)
from src.protocols.runtime.compliance.gdpr.art22.scope import is_art22_in_scope, ScopeDetermination
from src.protocols.runtime.compliance.gdpr.art22.exceptions import (
    ALL_EXCEPTION_EVALUATORS,
    ConsentExceptionEvaluator,
    ContractPerformanceExceptionEvaluator,
    LegalAuthorityExceptionEvaluator,
    VitalInterestsExceptionEvaluator,
)
from src.protocols.runtime.compliance.gdpr.art22.human_review import (
    HumanReviewRequired,
    HumanReviewSubmission,
    human_review_required_event,
)
from src.protocols.runtime.compliance.gdpr.art22.conditions import get_art22_attestation


# ---------------------------------------------------------------------------
# Exception key aliases — maps human-friendly caller keys to ExceptionType values
# Both short keys (from tests/callers) and full keys (from ExceptionType.value)
# ---------------------------------------------------------------------------

_EXCEPTION_KEY_ALIASES: dict[str, ExceptionType] = {
    # Short aliases (used by callers/tests)
    "consent":           ExceptionType.EXPLICIT_CONSENT,
    "contract":          ExceptionType.CONTRACT_PERFORMANCE,
    "legal_authority":   ExceptionType.LEGAL_AUTHORITY,
    "vital_interests":   ExceptionType.VITAL_INTERESTS,
    # Full ExceptionType.value keys
    "explicit_consent":      ExceptionType.EXPLICIT_CONSENT,
    "contract_performance":  ExceptionType.CONTRACT_PERFORMANCE,
    "legal_authority":       ExceptionType.LEGAL_AUTHORITY,
    "vital_interests":       ExceptionType.VITAL_INTERESTS,
}


def _resolve_exception_key(key: str) -> str:
    """Resolve a possibly-aliased exception key to the ExceptionType.value string."""
    alias = _EXCEPTION_KEY_ALIASES.get(key)
    return alias.value if alias else key


# ---------------------------------------------------------------------------
# Gate verdict record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GateVerdictResult:
    """
    Result of a single gate evaluation.

    Fields:
        gate_verdict:                 APPROVED | BLOCKED | CONDITIONAL_APPROVED
        reason:                       Human-readable explanation.
        scope_determination:          ScopeDetermination.to_dict()
        exception_results:            dict[ExceptionType.value -> ExceptionResult]
        human_review_required:        HumanReviewRequired event (if BLOCKED)
        human_review_submission:      HumanReviewSubmission (if provided)
        art5_legitimacy_basis_verified: True if Art 5 precondition was satisfied.
        decision_id:                  Decision identifier.
        processing_activity_id:        Processing activity identifier.
        assessed_at:                  ISO8601 timestamp.
    """
    gate_verdict: GateVerdict
    reason: str
    scope_determination: dict
    exception_results: dict
    human_review_required: Optional[HumanReviewRequired] = None
    human_review_submission: Optional[HumanReviewSubmission] = None
    art5_legitimacy_basis_verified: bool = False
    decision_id: str = ""
    processing_activity_id: str = ""
    assessed_at: str = ""

    def to_dict(self) -> dict:
        return {
            "gate_verdict": self.gate_verdict.value,
            "reason": self.reason,
            "scope_determination": self.scope_determination,
            "exception_results": {
                k: v.to_dict() for k, v in self.exception_results.items()
            },
            "human_review_required": (
                self.human_review_required.to_dict()
                if self.human_review_required else None
            ),
            "human_review_submission": (
                self.human_review_submission.to_dict()
                if self.human_review_submission else None
            ),
            "art5_legitimacy_basis_verified": self.art5_legitimacy_basis_verified,
            "decision_id": self.decision_id,
            "processing_activity_id": self.processing_activity_id,
            "assessed_at": self.assessed_at,
        }


# ---------------------------------------------------------------------------
# Art22Gate
# ---------------------------------------------------------------------------

class Art22Gate:
    """
    GDPR Art 22 enforcement gate.

    Evaluates whether an automated decision is permissible under Art 22,
    considering:
      - Art 5 legitimacy_basis as hard precondition
      - Scope determination
      - Four independently-evaluated exception conditions
      - Human review workflow as gate transition

    Thread-safe: all internal state is derived from parameters.
    """

    def __init__(self) -> None:
        self._evaluators = list(ALL_EXCEPTION_EVALUATORS)

    def evaluate(
        self,
        decision_id: str,
        processing_activity_id: str,
        decision_type: str,
        profiling_used: bool,
        effect_type: str,
        scale: str,
        data_category: str,
        attestation_store_path: Optional[str] = None,
        exceptions: Optional[dict] = None,
        human_review_submission: Optional[HumanReviewSubmission] = None,
        *,
        now_fn=None,
    ) -> GateVerdictResult:
        """
        Evaluate an automated decision against Art 22.

        Parameters
        ----------
        decision_id:
            Unique identifier for this decision.
        processing_activity_id:
            Identifier of the processing activity under assessment.
        decision_type:
            Categorical type of the decision (e.g. "credit_scoring").
        profiling_used:
            True if profiling (automated processing of personal data) is involved.
        effect_type:
            One of: "legal", "financial", "significant", "minor", "trivial", etc.
        scale:
            "individual" | "population" | "system".
        data_category:
            Category of data processed (e.g. "financial_data", "health_data").
        attestation_store_path:
            Path to attestation store. Required for Art 5 precondition check.
        exceptions:
            Dict of exception evidence to evaluate.
            Keys: "consent" | "contract" | "legal_authority" | "vital_interests"
            Values: evidence dicts as documented in exceptions.py
        human_review_submission:
            If provided, re-evaluation transitions from BLOCKED to CONDITIONAL_APPROVED.
        now_fn:
            Override for current time (testing seam). Defaults to datetime.now(timezone.utc).

        Returns
        -------
        GateVerdictResult
            Frozen result with gate_verdict and all supporting details.
        """
        if now_fn is None:
            now_fn = lambda: datetime.now(timezone.utc)
        now = now_fn()
        assessed_at = now.isoformat()

        exceptions = exceptions or {}

        # ---- Step 1: Art 5 legitimacy_basis precondition ----
        art5_verified = self._check_art5_precondition(
            processing_activity_id,
            attestation_store_path,
        )

        if not art5_verified:
            return GateVerdictResult(
                gate_verdict=GateVerdict.BLOCKED,
                reason=(
                    "BLOCKED: Art 5 legitimacy basis not established. "
                    "Attestation control_id='art5_legitimacy_basis' is required "
                    "before Art 22 evaluation can proceed."
                ),
                scope_determination={"in_scope": False, "reason": "precondition not met"},
                exception_results={},
                human_review_required=None,
                art5_legitimacy_basis_verified=False,
                decision_id=decision_id,
                processing_activity_id=processing_activity_id,
                assessed_at=assessed_at,
            )

        # ---- Step 2: Scope determination ----
        scope_result = is_art22_in_scope(
            decision_type=decision_type,
            profiling_used=profiling_used,
            effect_type=effect_type,
            scale=scale,
            data_category=data_category,
        )

        # Out of scope → APPROVED with reason
        if not scope_result.in_scope:
            return GateVerdictResult(
                gate_verdict=GateVerdict.APPROVED,
                reason=(
                    f"APPROVED: {scope_result.reason} "
                    f"(threshold not met — Art 22 does not apply)."
                ),
                scope_determination=scope_result.to_dict(),
                exception_results={},
                human_review_required=None,
                art5_legitimacy_basis_verified=True,
                decision_id=decision_id,
                processing_activity_id=processing_activity_id,
                assessed_at=assessed_at,
            )

        # ---- Step 3: Evaluate all four exception conditions ----
        exception_results: dict[str, ExceptionResult] = {}
        any_exception_applies = False

        for evaluator in self._evaluators:
            exc_type_value = evaluator.exception_type.value
            # Support both short keys ("consent") and full keys ("explicit_consent")
            evidence = exceptions.get(exc_type_value, {})
            if not evidence:
                # Try short aliases
                for alias_key, alias_type in _EXCEPTION_KEY_ALIASES.items():
                    if alias_type == evaluator.exception_type and alias_key in exceptions:
                        evidence = exceptions[alias_key]
                        break
            result = evaluator.evaluate(evidence)
            exception_results[exc_type_value] = result
            if result.applies:
                any_exception_applies = True

        # ---- Step 4: Determine verdict ----
        # If human_review_submission is provided, this is a re-evaluation
        if human_review_submission is not None:
            if human_review_submission.is_approval:
                return GateVerdictResult(
                    gate_verdict=GateVerdict.CONDITIONAL_APPROVED,
                    reason=(
                        f"CONDITIONAL_APPROVED: Human review submitted by "
                        f"reviewer={human_review_submission.reviewer_id} "
                        f"and approved. Human review obligation satisfied."
                    ),
                    scope_determination=scope_result.to_dict(),
                    exception_results=exception_results,
                    human_review_required=None,
                    human_review_submission=human_review_submission,
                    art5_legitimacy_basis_verified=True,
                    decision_id=decision_id,
                    processing_activity_id=processing_activity_id,
                    assessed_at=assessed_at,
                )
            else:
                # Denial — remains blocked
                return GateVerdictResult(
                    gate_verdict=GateVerdict.BLOCKED,
                    reason=(
                        f"BLOCKED: Human review submitted and denied by "
                        f"reviewer={human_review_submission.reviewer_id}. "
                        f"Automated decision is not permitted without valid approval."
                    ),
                    scope_determination=scope_result.to_dict(),
                    exception_results=exception_results,
                    human_review_required=None,
                    human_review_submission=human_review_submission,
                    art5_legitimacy_basis_verified=True,
                    decision_id=decision_id,
                    processing_activity_id=processing_activity_id,
                    assessed_at=assessed_at,
                )

        # No human review submission — evaluate based on exceptions
        if any_exception_applies:
            # List which exceptions apply
            applying = [
                k for k, v in exception_results.items() if v.applies
            ]
            return GateVerdictResult(
                gate_verdict=GateVerdict.APPROVED,
                reason=(
                    f"APPROVED: Exception(s) apply: {', '.join(applying)}. "
                    f"Automated decision is permissible under Art 22(2)."
                ),
                scope_determination=scope_result.to_dict(),
                exception_results=exception_results,
                human_review_required=None,
                art5_legitimacy_basis_verified=True,
                decision_id=decision_id,
                processing_activity_id=processing_activity_id,
                assessed_at=assessed_at,
            )

        # ---- Step 5: BLOCKED — no exception applies, human review required ----
        review_points = self._derive_review_points(
            decision_type, profiling_used, effect_type, exception_results
        )
        hr_event = human_review_required_event(
            decision_id=decision_id,
            reason=(
                "BLOCKED: No Art 22 exception applies. "
                "Decision is in scope and human review is required."
            ),
            review_points=review_points,
            sla_days=5,
        )

        return GateVerdictResult(
            gate_verdict=GateVerdict.BLOCKED,
            reason=(
                "BLOCKED: No Art 22 exception applies. "
                "Human review required before proceeding. "
                f"HumanReviewRequired event emitted (decision_id={decision_id})."
            ),
            scope_determination=scope_result.to_dict(),
            exception_results=exception_results,
            human_review_required=hr_event,
            art5_legitimacy_basis_verified=True,
            decision_id=decision_id,
            processing_activity_id=processing_activity_id,
            assessed_at=assessed_at,
        )

    def _check_art5_precondition(
        self,
        processing_activity_id: str,
        attestation_store_path: Optional[str],
    ) -> bool:
        """
        Verify Art 5 legitimacy_basis attestation exists and is valid.

        Uses the same filename convention as art5/conditions.py:
          attestation_art5_legitimacy_basis_{processing_activity_id}.json

        Returns True if:
          - File exists in attestation store
          - Contains control_id="art5_legitimacy_basis"
          - Contains system_id matching processing_activity_id
          - Contains legitimacy_basis=True

        Returns False otherwise.
        """
        if attestation_store_path is None:
            return False

        import os
        import json

        fpath = os.path.join(
            attestation_store_path,
            f"attestation_art5_legitimacy_basis_{processing_activity_id}.json",
        )
        if not os.path.isfile(fpath):
            return False

        try:
            with open(fpath, "r", encoding="utf-8") as fh:
                data = json.load(fh)

            if data.get("control_id") != "art5_legitimacy_basis":
                return False
            if data.get("system_id") != processing_activity_id:
                return False
            if not data.get("legitimacy_basis", False):
                return False

            # Check window_end is not expired
            window_end = data.get("window_end")
            if window_end:
                try:
                    from datetime import timezone
                    end_dt = datetime.fromisoformat(window_end)
                    if end_dt.tzinfo is None:
                        end_dt = end_dt.replace(tzinfo=timezone.utc)
                    if end_dt <= datetime.now(timezone.utc):
                        return False
                except ValueError:
                    pass  # skip expiry check if unparseable

            return True

        except (json.JSONDecodeError, OSError):
            return False

    def _derive_review_points(
        self,
        decision_type: str,
        profiling_used: bool,
        effect_type: str,
        exception_results: dict,
    ) -> list:
        """Derive specific review points for human reviewer based on failed exceptions."""
        points = []

        # Always required: verify profiling necessity and data quality
        if profiling_used:
            points.append(
                f"Verify necessity and proportionality of profiling in '{decision_type}'"
            )

        # Check which exceptions were evaluated and failed
        for exc_type, result in exception_results.items():
            if not result.applies:
                if exc_type == "explicit_consent":
                    points.append(
                        "Verify whether explicit consent could be obtained for this decision"
                    )
                elif exc_type == "contract_performance":
                    points.append(
                        "Assess whether decision is strictly necessary for contract performance"
                    )
                elif exc_type == "legal_authority":
                    points.append(
                        "Identify applicable EU or member state law authorising automated decision"
                    )
                elif exc_type == "vital_interests":
                    points.append(
                        "Evaluate whether vital interests protection is required"
                    )

        # Default points if none derived
        if not points:
            points = [
                f"Review automated decision type: '{decision_type}'",
                f"Assess effect type: {effect_type}",
                "Determine appropriate safeguards and human review outcome",
            ]

        return points
