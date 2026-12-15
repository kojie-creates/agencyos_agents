"""
runtime/user_class/classifier.py -- WQ-UNI-054

User Class Sensitivity Engine.

Classifies a subject (user) into a UserClass sensitivity tier based on
validated, explicit input. Raises UserClassificationError on any missing,
ambiguous, or unverifiable input — there is no implicit fallback to STANDARD.

Design decisions:
- ClassificationInput is the sole input contract. All fields are Optional;
  the engine validates presence and coherence before proceeding.
- ClassificationRule is a frozen dataclass injected at construction time.
  No classification logic is hardcoded — rules are always supplied by the
  caller, making the engine fully testable and auditable.
- Priority: when multiple rules match, the rule with the highest .priority
  value wins. Ties (two rules with equal priority both matching) are
  ambiguous and raise UserClassificationError(REASON_AMBIGUOUS_CLASS).
- Confidence: the engine always emits confidence=1.0 for a clean single-rule
  match. Ambiguous matches do not produce output — they raise.
- Temporal: classified_at is supplied by the caller (UTC ISO 8601 string) so
  the engine has no implicit clock dependency and is fully deterministic in
  tests.
- No I/O, no side effects. The engine is a pure function object.

Usage:
    rules = [
        ClassificationRule(
            rule_id="UCR-001",
            field="is_minor",
            expected_value=True,
            assigns_class=UserClass.MINOR,
            priority=100,
        ),
        ClassificationRule(
            rule_id="UCR-002",
            field="is_vulnerable",
            expected_value=True,
            assigns_class=UserClass.VULNERABLE,
            priority=90,
        ),
        ClassificationRule(
            rule_id="UCR-003",
            field="account_type",
            expected_value="enterprise",
            assigns_class=UserClass.ENTERPRISE,
            priority=80,
        ),
        ClassificationRule(
            rule_id="UCR-004",
            field="account_type",
            expected_value="standard",
            assigns_class=UserClass.STANDARD,
            priority=10,
        ),
    ]
    engine = UserClassSensitivityEngine(rules=rules)
    classification = engine.classify(
        subject_id="user-001",
        inputs=ClassificationInput(is_minor=False, is_vulnerable=False, account_type="enterprise"),
        classified_at="2026-04-14T00:00:00Z",
    )
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from src.protocols.runtime.user_class.schema import (
    UserClass,
    UserClassification,
    UserClassificationError,
)


# ---------------------------------------------------------------------------
# Classification rule
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ClassificationRule:
    """
    A single rule that maps an input field value to a UserClass tier.

    Fields:
      rule_id        -- Unique identifier for this rule (for audit traces).
      field          -- Name of the field on ClassificationInput to inspect.
      expected_value -- The value that, when matched, triggers this rule.
      assigns_class  -- The UserClass tier this rule assigns on match.
      priority       -- Higher value wins when multiple rules match.
                        Ties between matching rules cause classification to
                        raise UserClassificationError(REASON_AMBIGUOUS_CLASS).
    """

    rule_id: str
    field: str
    expected_value: Any
    assigns_class: UserClass
    priority: int


# ---------------------------------------------------------------------------
# Classification input
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ClassificationInput:
    """
    Explicit, validated input bundle for a single classification request.

    All fields are Optional at the type level. The engine treats any field
    referenced by a ClassificationRule as required: if that field is None
    when a rule checks it, classification raises
    UserClassificationError(REASON_MISSING_INPUT).

    Fields:
      is_minor        -- True if the subject is under 18.
      is_vulnerable   -- True if the subject is declared a vulnerable user.
      account_type    -- String account type tag (e.g. "standard", "enterprise").
    """

    is_minor: Optional[bool] = None
    is_vulnerable: Optional[bool] = None
    account_type: Optional[str] = None


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


class UserClassSensitivityEngine:
    """
    Classifies a user subject into a UserClass sensitivity tier.

    Construction:
      rules -- sequence of ClassificationRule objects. Must be non-empty.
               Rules are evaluated in descending priority order.

    Raises ValueError if rules is empty (misconfiguration guard).
    """

    def __init__(self, rules: list[ClassificationRule]) -> None:
        if not rules:
            raise ValueError(
                "UserClassSensitivityEngine: rules must be a non-empty list."
            )
        # Store sorted by priority descending for deterministic evaluation order.
        self._rules: tuple[ClassificationRule, ...] = tuple(
            sorted(rules, key=lambda r: r.priority, reverse=True)
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def classify(
        self,
        subject_id: str,
        inputs: ClassificationInput,
        classified_at: str,
    ) -> UserClassification:
        """
        Classify a subject and return an immutable UserClassification.

        Parameters:
          subject_id    -- Canonical user identifier. Must be a non-empty string.
          inputs        -- ClassificationInput carrying all relevant attributes.
          classified_at -- ISO 8601 UTC timestamp of this classification run.

        Returns:
          UserClassification with confidence=1.0.

        Raises:
          UserClassificationError -- on missing subject_id, missing required
                                     input fields, ambiguous matching, or
                                     unverifiable input values.
        """
        # Guard: subject_id must be present.
        if not subject_id or not subject_id.strip():
            raise UserClassificationError(
                subject_id="",
                reason=UserClassificationError.REASON_MISSING_SUBJECT,
                detail="subject_id is absent or empty; classification cannot proceed.",
            )

        # Guard: classified_at must be present.
        if not classified_at or not classified_at.strip():
            raise UserClassificationError(
                subject_id=subject_id,
                reason=UserClassificationError.REASON_MISSING_INPUT,
                detail="classified_at timestamp is absent; temporal validity cannot be established.",
            )

        matched: list[ClassificationRule] = self._evaluate_rules(subject_id, inputs)

        if not matched:
            raise UserClassificationError(
                subject_id=subject_id,
                reason=UserClassificationError.REASON_MISSING_INPUT,
                detail=(
                    "No classification rule matched. All relevant input fields must "
                    "be explicitly provided and match a configured rule. "
                    "No implicit fallback to STANDARD is permitted."
                ),
            )

        # Resolve ties: find the highest priority among matched rules.
        top_priority = matched[0].priority  # list is sorted descending by priority
        top_matches = [r for r in matched if r.priority == top_priority]

        if len(top_matches) > 1:
            conflicting_ids = [r.rule_id for r in top_matches]
            raise UserClassificationError(
                subject_id=subject_id,
                reason=UserClassificationError.REASON_AMBIGUOUS_CLASS,
                detail=(
                    f"Multiple rules matched at equal priority {top_priority}: "
                    f"{conflicting_ids}. Classification is ambiguous; "
                    "resolve rule priorities to remove the tie."
                ),
            )

        winning_rule = top_matches[0]
        return UserClassification(
            subject_id=subject_id,
            user_class=winning_rule.assigns_class,
            classified_at=classified_at,
            basis=f"rule:{winning_rule.rule_id} field:{winning_rule.field}={winning_rule.expected_value!r}",
            confidence=1.0,
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _evaluate_rules(
        self,
        subject_id: str,
        inputs: ClassificationInput,
    ) -> list[ClassificationRule]:
        """
        Evaluate all rules against inputs. Returns list of matching rules,
        sorted by priority descending.

        Raises UserClassificationError(REASON_MISSING_INPUT) if a rule
        references a field whose value is None.
        """
        matched: list[ClassificationRule] = []
        for rule in self._rules:
            field_value = self._get_field(subject_id, inputs, rule.field)
            if field_value == rule.expected_value:
                matched.append(rule)
        return matched  # already in descending priority order (rules were sorted)

    @staticmethod
    def _get_field(
        subject_id: str,
        inputs: ClassificationInput,
        field: str,
    ) -> Any:
        """
        Retrieve a field value from ClassificationInput.

        Raises:
          UserClassificationError(REASON_UNVERIFIABLE_INPUT) -- if the field
              name is not a recognised attribute on ClassificationInput.
          UserClassificationError(REASON_MISSING_INPUT) -- if the field is
              recognised but its value is None.
        """
        if not hasattr(inputs, field):
            raise UserClassificationError(
                subject_id=subject_id,
                reason=UserClassificationError.REASON_UNVERIFIABLE_INPUT,
                detail=(
                    f"Classification rule references unknown input field '{field}'. "
                    "This is a rule configuration error; the field does not exist "
                    "on ClassificationInput."
                ),
            )
        value = getattr(inputs, field)
        if value is None:
            raise UserClassificationError(
                subject_id=subject_id,
                reason=UserClassificationError.REASON_MISSING_INPUT,
                detail=(
                    f"Required input field '{field}' is None. "
                    "All fields referenced by classification rules must be "
                    "explicitly provided. No inferred or assumed values are permitted."
                ),
            )
        return value
