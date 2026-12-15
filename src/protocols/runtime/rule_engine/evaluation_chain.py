"""
Per-rule evaluation chain — WQ-319 Execution Integrity Verification.

Builds a hash-linked chain of rule-evaluation steps for a single governance
decision. Each step records the rule evaluated, the resolved inputs, and the
outcome, linked to the prior step via SHA-256. The tip hash is embedded into
the CanonicalDecisionArtifact, enabling step-by-step reconstruction and
tamper detection of the evaluation order.

Pure module: no I/O, no clocks beyond a single timestamp per step.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from .evaluation import Rule, evaluate_rule


GENESIS_HASH = "0" * 64


# ---------------------------------------------------------------------------
# EvaluationStep
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class EvaluationStep:
    """
    Single link in the per-decision rule-evaluation chain.

    Fields (declaration order is the canonical byte order):
        step_id:       f"{decision_id}:{index:04d}"
        rule_id:       Rule identifier evaluated at this step
        rule_version:  Rule version evaluated at this step
        inputs:        Condition context resolved at evaluation time
                       (shape: {"field", "operator", "expected", "resolved_value"})
        outcome:       Boolean result of evaluate_rule
        timestamp:     ISO8601 UTC string set at step construction
        prev_hash:     step_hash of prior step, or GENESIS_HASH at index 0
        step_hash:     SHA-256 hex over canonical step bytes (excluding step_hash)
    """

    step_id: str
    rule_id: str
    rule_version: str
    inputs: dict[str, Any]
    outcome: bool
    timestamp: str
    prev_hash: str
    step_hash: str


# ---------------------------------------------------------------------------
# Canonical bytes / hash
# ---------------------------------------------------------------------------

def build_canonical_step_bytes(
    step_id: str,
    rule_id: str,
    rule_version: str,
    inputs: dict[str, Any],
    outcome: bool,
    timestamp: str,
    prev_hash: str,
) -> bytes:
    """
    Compute canonical byte string for a single evaluation step.

    Matches the style of build_canonical_artifact_bytes: declaration-order
    fields, each terminated by a single newline, inputs serialized as
    sorted-key JSON.
    """
    inputs_json = json.dumps(
        inputs, sort_keys=True, ensure_ascii=True, separators=(",", ":")
    )
    return (
        f"{step_id}\n"
        f"{rule_id}\n"
        f"{rule_version}\n"
        f"{inputs_json}\n"
        f"{outcome}\n"
        f"{timestamp}\n"
        f"{prev_hash}\n"
    ).encode("utf-8")


def compute_step_hash(
    step_id: str,
    rule_id: str,
    rule_version: str,
    inputs: dict[str, Any],
    outcome: bool,
    timestamp: str,
    prev_hash: str,
) -> str:
    """SHA-256 lowercase hex over the canonical step bytes."""
    return hashlib.sha256(
        build_canonical_step_bytes(
            step_id=step_id,
            rule_id=rule_id,
            rule_version=rule_version,
            inputs=inputs,
            outcome=outcome,
            timestamp=timestamp,
            prev_hash=prev_hash,
        )
    ).hexdigest()


# ---------------------------------------------------------------------------
# Chain construction
# ---------------------------------------------------------------------------

def evaluate_rules_with_chain(
    rules: list[Rule],
    step: Any,
    decision_id: str,
) -> tuple[list[bool], list[EvaluationStep]]:
    """
    Evaluate an ordered list of rules against a workflow step, producing a
    hash-linked chain of EvaluationStep records.

    Pure orchestrator — delegates predicate evaluation to evaluate_rule.
    """
    outcomes: list[bool] = []
    steps: list[EvaluationStep] = []
    prev_hash = GENESIS_HASH

    for i, rule in enumerate(rules):
        outcome = evaluate_rule(rule, step)
        cond = rule.condition
        field_value = getattr(step, cond.field, None)
        inputs: dict[str, Any] = {
            "field": cond.field,
            "operator": cond.operator,
            "expected": cond.value,
            "resolved_value": field_value,
        }
        timestamp = datetime.now(timezone.utc).isoformat()
        step_id = f"{decision_id}:{i:04d}"
        step_hash = compute_step_hash(
            step_id=step_id,
            rule_id=rule.rule_id,
            rule_version=rule.rule_version,
            inputs=inputs,
            outcome=outcome,
            timestamp=timestamp,
            prev_hash=prev_hash,
        )
        steps.append(
            EvaluationStep(
                step_id=step_id,
                rule_id=rule.rule_id,
                rule_version=rule.rule_version,
                inputs=inputs,
                outcome=outcome,
                timestamp=timestamp,
                prev_hash=prev_hash,
                step_hash=step_hash,
            )
        )
        outcomes.append(outcome)
        prev_hash = step_hash

    return outcomes, steps


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ValidationResult:
    """Outcome of validate_chain."""

    valid: bool
    tip_matches: bool
    broken_link_index: int | None
    reason: str


def validate_chain(artifact: Any, steps: list[EvaluationStep]) -> ValidationResult:
    """
    Validate a chain of EvaluationSteps against an artifact's tip hash.

    Rules:
      - Empty chain + tip=None is valid.
      - Empty/non-empty mismatch is invalid.
      - Each step's step_hash is recomputed; first divergence is the broken link.
      - Each step's prev_hash must equal prior step_hash (or GENESIS_HASH at 0).
      - Finally, steps[-1].step_hash must equal artifact.evaluation_chain_tip.
    """
    tip = getattr(artifact, "evaluation_chain_tip", None)

    if tip is None and steps == []:
        return ValidationResult(
            valid=True, tip_matches=True, broken_link_index=None, reason=""
        )
    if tip is None and steps:
        return ValidationResult(
            valid=False,
            tip_matches=False,
            broken_link_index=None,
            reason="artifact has no evaluation_chain_tip but steps were provided",
        )
    if tip is not None and not steps:
        return ValidationResult(
            valid=False,
            tip_matches=False,
            broken_link_index=None,
            reason="artifact has evaluation_chain_tip but no steps were provided",
        )

    expected_prev = GENESIS_HASH
    for i, s in enumerate(steps):
        if s.prev_hash != expected_prev:
            return ValidationResult(
                valid=False,
                tip_matches=False,
                broken_link_index=i,
                reason=f"prev_hash mismatch at index {i}",
            )
        recomputed = compute_step_hash(
            step_id=s.step_id,
            rule_id=s.rule_id,
            rule_version=s.rule_version,
            inputs=s.inputs,
            outcome=s.outcome,
            timestamp=s.timestamp,
            prev_hash=s.prev_hash,
        )
        if recomputed != s.step_hash:
            return ValidationResult(
                valid=False,
                tip_matches=False,
                broken_link_index=i,
                reason=f"step_hash mismatch at index {i}",
            )
        expected_prev = s.step_hash

    tip_matches = steps[-1].step_hash == tip
    if not tip_matches:
        return ValidationResult(
            valid=False,
            tip_matches=False,
            broken_link_index=None,
            reason="final step_hash does not match artifact.evaluation_chain_tip",
        )

    return ValidationResult(
        valid=True, tip_matches=True, broken_link_index=None, reason=""
    )
