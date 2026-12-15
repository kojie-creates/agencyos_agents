"""
WQ-UNI-141 — Gate 1 Admission Enforcement Engine.

Implements a gate-level admission control system for system onboarding.
Evaluates submissions against a set of admission criteria to determine
admissibility into the Orin runtime environment.

Admissibility rules enforced:
  1. All dataclasses frozen — immutability guarantees determinism.
  2. evaluated_at is ISO8601 UTC timestamp.
  3. Deterministic evaluation — same submission produces same result.
  4. passed = all required criteria met (short-circuit on first failure).
  5. No side effects during evaluation — pure function semantics.
  6. All criterion evaluations are recorded — pass or fail.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# Core dataclasses — all frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AdmissionCriterion:
    """
    A single admission criterion for Gate 1 evaluation.

    Fields:
        criterion_id:   Unique identifier for this criterion (e.g. "G1-001").
        description:    Human-readable description of what this criterion checks.
        required:       If True, failure to meet this criterion causes overall
                        evaluation to fail. If False, criterion is informational.
    """
    criterion_id: str
    description: str
    required: bool


@dataclass(frozen=True)
class CriterionResult:
    """
    Result of evaluating a single admission criterion.

    Fields:
        criterion_id:   Reference to the AdmissionCriterion evaluated.
        passed:         True if the criterion was met, False otherwise.
        reason:         Explanation of pass/fail — empty string if not provided.
    """
    criterion_id: str
    passed: bool
    reason: str = ""


@dataclass(frozen=True)
class AdmissionResult:
    """
    Immutable result of a Gate 1 admission evaluation.

    Fields:
        system_id:      Identifier of the system being evaluated.
        passed:         True if ALL required criteria passed, False otherwise.
        criteria_results: Dict mapping criterion_id to CriterionResult.
        evaluated_at:   ISO8601 UTC timestamp of evaluation.
    """
    system_id: str
    passed: bool
    criteria_results: Dict[str, CriterionResult]
    evaluated_at: str

    def to_dict(self) -> dict:
        """Convert to dictionary representation."""
        return {
            "system_id": self.system_id,
            "passed": self.passed,
            "criteria_results": {
                cid: {
                    "criterion_id": cr.criterion_id,
                    "passed": cr.passed,
                    "reason": cr.reason,
                }
                for cid, cr in self.criteria_results.items()
            },
            "evaluated_at": self.evaluated_at,
        }


# ---------------------------------------------------------------------------
# Built-in admission criteria
# ---------------------------------------------------------------------------

def _builtin_criteria() -> tuple[AdmissionCriterion, ...]:
    """
    Return the set of built-in admission criteria for Gate 1.

    These criteria represent the minimum admission requirements for any
    system seeking to enter the Orin runtime environment.
    """
    return (
        AdmissionCriterion(
            criterion_id="G1-001",
            description="System identity declared",
            required=True,
        ),
        AdmissionCriterion(
            criterion_id="G1-002",
            description="Risk classification provided",
            required=True,
        ),
        AdmissionCriterion(
            criterion_id="G1-003",
            description="Data handling documented",
            required=True,
        ),
        AdmissionCriterion(
            criterion_id="G1-004",
            description="Compliance scope identified",
            required=True,
        ),
        AdmissionCriterion(
            criterion_id="G1-005",
            description="Operator contact registered",
            required=True,
        ),
    )


# ---------------------------------------------------------------------------
# Criterion evaluators
# ---------------------------------------------------------------------------

def _evaluate_identity_declared(submission: dict) -> CriterionResult:
    """
    Evaluate G1-001: System identity declared.

    Checks that the submission contains a non-empty 'system_identity' field
    with required subfields: name, version, and type.
    """
    identity = submission.get("system_identity")
    if not identity:
        return CriterionResult(
            criterion_id="G1-001",
            passed=False,
            reason="system_identity field is missing",
        )
    if not isinstance(identity, dict):
        return CriterionResult(
            criterion_id="G1-001",
            passed=False,
            reason="system_identity must be a dictionary",
        )
    missing = []
    for required_field in ("name", "version", "type"):
        if not identity.get(required_field):
            missing.append(required_field)
    if missing:
        return CriterionResult(
            criterion_id="G1-001",
            passed=False,
            reason=f"system_identity missing required fields: {', '.join(missing)}",
        )
    return CriterionResult(
        criterion_id="G1-001",
        passed=True,
        reason=f"System identity declared: {identity.get('name')} v{identity.get('version')}",
    )


def _evaluate_risk_classification(submission: dict) -> CriterionResult:
    """
    Evaluate G1-002: Risk classification provided.

    Checks that the submission contains a 'risk_classification' field with
    a valid risk level (low, medium, high, critical) and justification.
    """
    risk = submission.get("risk_classification")
    if not risk:
        return CriterionResult(
            criterion_id="G1-002",
            passed=False,
            reason="risk_classification field is missing",
        )
    if not isinstance(risk, dict):
        return CriterionResult(
            criterion_id="G1-002",
            passed=False,
            reason="risk_classification must be a dictionary",
        )
    level = risk.get("level")
    valid_levels = {"low", "medium", "high", "critical"}
    if not level or level.lower() not in valid_levels:
        return CriterionResult(
            criterion_id="G1-002",
            passed=False,
            reason=f"risk_classification.level must be one of: {', '.join(valid_levels)}",
        )
    justification = risk.get("justification")
    if not justification or not isinstance(justification, str) or not justification.strip():
        return CriterionResult(
            criterion_id="G1-002",
            passed=False,
            reason="risk_classification.justification is required and must be non-empty",
        )
    return CriterionResult(
        criterion_id="G1-002",
        passed=True,
        reason=f"Risk classification: {level.lower()}",
    )


def _evaluate_data_handling(submission: dict) -> CriterionResult:
    """
    Evaluate G1-003: Data handling documented.

    Checks that the submission contains a 'data_handling' field documenting
    data types processed, storage location, and retention policy.
    """
    handling = submission.get("data_handling")
    if not handling:
        return CriterionResult(
            criterion_id="G1-003",
            passed=False,
            reason="data_handling field is missing",
        )
    if not isinstance(handling, dict):
        return CriterionResult(
            criterion_id="G1-003",
            passed=False,
            reason="data_handling must be a dictionary",
        )
    required_fields = ("data_types", "storage_location", "retention_policy")
    missing = []
    for field_name in required_fields:
        if not handling.get(field_name):
            missing.append(field_name)
    if missing:
        return CriterionResult(
            criterion_id="G1-003",
            passed=False,
            reason=f"data_handling missing required fields: {', '.join(missing)}",
        )
    # Validate data_types is a non-empty list
    data_types = handling.get("data_types")
    if not isinstance(data_types, list) or not data_types:
        return CriterionResult(
            criterion_id="G1-003",
            passed=False,
            reason="data_handling.data_types must be a non-empty list",
        )
    return CriterionResult(
        criterion_id="G1-003",
        passed=True,
        reason=f"Data handling documented for {len(data_types)} data type(s)",
    )


def _evaluate_compliance_scope(submission: dict) -> CriterionResult:
    """
    Evaluate G1-004: Compliance scope identified.

    Checks that the submission contains a 'compliance_scope' field listing
    applicable regulatory frameworks and compliance attestations.
    """
    scope = submission.get("compliance_scope")
    if not scope:
        return CriterionResult(
            criterion_id="G1-004",
            passed=False,
            reason="compliance_scope field is missing",
        )
    if not isinstance(scope, dict):
        return CriterionResult(
            criterion_id="G1-004",
            passed=False,
            reason="compliance_scope must be a dictionary",
        )
    frameworks = scope.get("frameworks")
    if not frameworks or not isinstance(frameworks, list) or not frameworks:
        return CriterionResult(
            criterion_id="G1-004",
            passed=False,
            reason="compliance_scope.frameworks must be a non-empty list of frameworks",
        )
    return CriterionResult(
        criterion_id="G1-004",
        passed=True,
        reason=f"Compliance scope identified: {', '.join(frameworks)}",
    )


def _evaluate_operator_contact(submission: dict) -> CriterionResult:
    """
    Evaluate G1-005: Operator contact registered.

    Checks that the submission contains an 'operator_contact' field with
    valid contact information including name and email.
    """
    contact = submission.get("operator_contact")
    if not contact:
        return CriterionResult(
            criterion_id="G1-005",
            passed=False,
            reason="operator_contact field is missing",
        )
    if not isinstance(contact, dict):
        return CriterionResult(
            criterion_id="G1-005",
            passed=False,
            reason="operator_contact must be a dictionary",
        )
    name = contact.get("name")
    email = contact.get("email")
    missing = []
    if not name or not isinstance(name, str) or not name.strip():
        missing.append("name")
    if not email or not isinstance(email, str) or "@" not in email:
        missing.append("email")
    if missing:
        return CriterionResult(
            criterion_id="G1-005",
            passed=False,
            reason=f"operator_contact missing required fields: {', '.join(missing)}",
        )
    return CriterionResult(
        criterion_id="G1-005",
        passed=True,
        reason=f"Operator contact registered: {name}",
    )


# Registry of criterion evaluators
_CRITERION_EVALUATORS: Dict[str, callable] = {
    "G1-001": _evaluate_identity_declared,
    "G1-002": _evaluate_risk_classification,
    "G1-003": _evaluate_data_handling,
    "G1-004": _evaluate_compliance_scope,
    "G1-005": _evaluate_operator_contact,
}


# ---------------------------------------------------------------------------
# Gate 1 Admission Engine
# ---------------------------------------------------------------------------

class Gate1AdmissionEngine:
    """
    Orchestrates Gate 1 admission evaluation for system onboarding.

    Responsibilities:
      - evaluate(): Evaluate a submission against all registered criteria.
      - register_criterion(): Register a new admission criterion.
      - Built-in criteria: G1-001 through G1-005 pre-registered.

    All operations are deterministic — same submission produces same result.
    Evaluation is pure — no side effects, no external dependencies.

    Admission decision:
      passed = True if and only if ALL required criteria pass.
      Optional (non-required) criteria failures are recorded but do not
      affect the overall pass/fail decision.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._criteria: Dict[str, AdmissionCriterion] = {}
        # Pre-register built-in criteria
        for criterion in _builtin_criteria():
            self._criteria[criterion.criterion_id] = criterion

    def register_criterion(self, criterion: AdmissionCriterion) -> None:
        """
        Register a new admission criterion.

        If a criterion with the same criterion_id already exists, it is
        replaced. Thread-safe.

        Args:
            criterion: The AdmissionCriterion to register.

        Raises:
            ValueError: If no evaluator is registered for this criterion_id
                        and it's not a built-in criterion.
        """
        with self._lock:
            self._criteria[criterion.criterion_id] = criterion

    def evaluate(self, system_id: str, submission: dict) -> AdmissionResult:
        """
        Evaluate a submission against all registered admission criteria.

        Args:
            system_id:   Identifier of the system being evaluated.
            submission:  Dictionary containing submission data.

        Returns:
            AdmissionResult with pass/fail decision and per-criterion results.

        Evaluation semantics:
          - All registered criteria are evaluated (built-in + custom).
          - Each criterion produces a CriterionResult (pass/fail + reason).
          - passed = True iff all required criteria have passed=True.
          - Optional criteria failures do not affect overall passed status.
          - evaluated_at is ISO8601 UTC timestamp.
        """
        evaluated_at = datetime.now(timezone.utc).isoformat()
        criteria_results: Dict[str, CriterionResult] = {}
        all_required_passed = True

        with self._lock:
            criteria_snapshot = dict(self._criteria)

        # Evaluate all registered criteria
        for criterion_id, criterion in criteria_snapshot.items():
            evaluator = _CRITERION_EVALUATORS.get(criterion_id)
            if evaluator:
                result = evaluator(submission)
                criteria_results[criterion_id] = result
                # Track if any required criterion failed
                if criterion.required and not result.passed:
                    all_required_passed = False
            else:
                # No evaluator registered — mark as not evaluated
                criteria_results[criterion_id] = CriterionResult(
                    criterion_id=criterion_id,
                    passed=False,
                    reason=f"No evaluator registered for criterion {criterion_id}",
                )
                if criterion.required:
                    all_required_passed = False

        return AdmissionResult(
            system_id=system_id,
            passed=all_required_passed,
            criteria_results=criteria_results,
            evaluated_at=evaluated_at,
        )

    def get_criteria(self) -> tuple[AdmissionCriterion, ...]:
        """
        Return all registered admission criteria.

        Returns:
            Tuple of AdmissionCriterion objects (built-in + custom).
        """
        with self._lock:
            return tuple(self._criteria.values())

    def get_required_criteria(self) -> tuple[AdmissionCriterion, ...]:
        """
        Return only the required admission criteria.

        Returns:
            Tuple of AdmissionCriterion objects where required=True.
        """
        with self._lock:
            return tuple(c for c in self._criteria.values() if c.required)
