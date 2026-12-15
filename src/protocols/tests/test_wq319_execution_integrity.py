"""
QA tests for WQ-319 Execution Integrity Verification.

Validates:
  - Hash-linked chain construction via evaluate_rules_with_chain
  - Tamper detection in validate_chain (outcome, prev_hash, tip)
  - Degenerate / mismatch cases
  - Genesis hash at index 0
  - Determinism of step hashing
  - Signature binding of evaluation_chain_tip in canonical bytes
  - Backward compat: tip=None path for CanonicalDecisionArtifact
"""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import pytest

from src.protocols.runtime.decision_artifact.schema import (
    CanonicalDecisionArtifact,
    build_canonical_artifact_bytes,
)
from src.protocols.runtime.rule_engine.evaluation import Rule, RuleCondition
from src.protocols.runtime.rule_engine.evaluation_chain import (
    GENESIS_HASH,
    EvaluationStep,
    compute_step_hash,
    evaluate_rules_with_chain,
    validate_chain,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_rule(rule_id: str, field_name: str, operator: str, value) -> Rule:
    return Rule(
        rule_id=rule_id,
        rule_version="v1",
        rule_name=f"name-{rule_id}",
        definition=f"def-{rule_id}",
        condition=RuleCondition(field=field_name, operator=operator, value=value),
        source_governance="test",
        created_date="2026-01-01",
        updated_date="2026-01-01",
    )


def _make_step_ctx():
    # SimpleNamespace acts like a WorkflowStep exposing attributes
    return SimpleNamespace(status="active", count=5, tag="alpha")


def _three_rules():
    return [
        _make_rule("R1", "status", "equals", "active"),
        _make_rule("R2", "count", "greater_than", 3),
        _make_rule("R3", "tag", "equals", "alpha"),
    ]


def _make_artifact(tip: str | None) -> CanonicalDecisionArtifact:
    return CanonicalDecisionArtifact(
        decision_id="d-1",
        timestamp="2026-04-12T00:00:00+00:00",
        input_hash="0" * 64,
        rule_set=({"rule_id": "R1", "version": "v1"},),
        trace_hash="0" * 64,
        decision="pass",
        execution_metadata={},
        artifact_metadata={},
        issuer_id="orin-system",
        key_id="k1",
        algorithm="Ed25519",
        signature="",
        evaluation_chain_tip=tip,
    )


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------

def test_happy_path_three_step_chain_validates():
    rules = _three_rules()
    outcomes, steps = evaluate_rules_with_chain(rules, _make_step_ctx(), "d-1")

    assert outcomes == [True, True, True]
    assert len(steps) == 3

    artifact = _make_artifact(tip=steps[-1].step_hash)
    result = validate_chain(artifact, steps)

    assert result.valid is True
    assert result.tip_matches is True
    assert result.broken_link_index is None


def test_step_zero_prev_hash_is_genesis():
    rules = _three_rules()
    _, steps = evaluate_rules_with_chain(rules, _make_step_ctx(), "d-1")
    assert steps[0].prev_hash == GENESIS_HASH
    assert GENESIS_HASH == "0" * 64


def test_prev_hash_chains_across_steps():
    rules = _three_rules()
    _, steps = evaluate_rules_with_chain(rules, _make_step_ctx(), "d-1")
    for i in range(1, len(steps)):
        assert steps[i].prev_hash == steps[i - 1].step_hash


# ---------------------------------------------------------------------------
# Tampering detection
# ---------------------------------------------------------------------------

def test_tampering_outcome_in_step_one_detected():
    rules = _three_rules()
    _, steps = evaluate_rules_with_chain(rules, _make_step_ctx(), "d-1")
    artifact = _make_artifact(tip=steps[-1].step_hash)

    tampered = list(steps)
    tampered[1] = replace(tampered[1], outcome=False)

    result = validate_chain(artifact, tampered)
    assert result.valid is False
    assert result.broken_link_index == 1


def test_tampering_prev_hash_in_step_two_detected():
    rules = _three_rules()
    _, steps = evaluate_rules_with_chain(rules, _make_step_ctx(), "d-1")
    artifact = _make_artifact(tip=steps[-1].step_hash)

    tampered = list(steps)
    tampered[2] = replace(tampered[2], prev_hash="f" * 64)

    result = validate_chain(artifact, tampered)
    assert result.valid is False
    assert result.broken_link_index == 2


def test_tampering_artifact_tip_detected():
    rules = _three_rules()
    _, steps = evaluate_rules_with_chain(rules, _make_step_ctx(), "d-1")
    artifact = _make_artifact(tip="f" * 64)  # wrong tip

    result = validate_chain(artifact, steps)
    assert result.valid is False
    assert result.tip_matches is False


# ---------------------------------------------------------------------------
# Degenerate / mismatch
# ---------------------------------------------------------------------------

def test_empty_steps_tip_none_is_valid():
    artifact = _make_artifact(tip=None)
    result = validate_chain(artifact, [])
    assert result.valid is True
    assert result.tip_matches is True
    assert result.broken_link_index is None


def test_nonempty_steps_tip_none_invalid():
    rules = _three_rules()
    _, steps = evaluate_rules_with_chain(rules, _make_step_ctx(), "d-1")
    artifact = _make_artifact(tip=None)
    result = validate_chain(artifact, steps)
    assert result.valid is False


def test_empty_steps_tip_nonnone_invalid():
    artifact = _make_artifact(tip="a" * 64)
    result = validate_chain(artifact, [])
    assert result.valid is False


# ---------------------------------------------------------------------------
# Determinism
# ---------------------------------------------------------------------------

def test_compute_step_hash_deterministic():
    inputs = {"field": "status", "operator": "equals", "expected": "active",
              "resolved_value": "active"}
    h1 = compute_step_hash(
        step_id="d-1:0000", rule_id="R1", rule_version="v1",
        inputs=inputs, outcome=True, timestamp="2026-04-12T00:00:00+00:00",
        prev_hash=GENESIS_HASH,
    )
    h2 = compute_step_hash(
        step_id="d-1:0000", rule_id="R1", rule_version="v1",
        inputs=dict(reversed(list(inputs.items()))),  # different key insertion order
        outcome=True, timestamp="2026-04-12T00:00:00+00:00",
        prev_hash=GENESIS_HASH,
    )
    assert h1 == h2
    assert len(h1) == 64


# ---------------------------------------------------------------------------
# Signature binding (canonical bytes include tip)
# ---------------------------------------------------------------------------

def test_canonical_bytes_differ_when_tip_differs():
    common = dict(
        decision_id="d-1",
        timestamp="2026-04-12T00:00:00+00:00",
        input_hash="0" * 64,
        rule_set=({"rule_id": "R1", "version": "v1"},),
        trace_hash="0" * 64,
        decision="pass",
        execution_metadata={},
        artifact_metadata={},
        issuer_id="orin-system",
        key_id="k1",
        algorithm="Ed25519",
    )
    b_none = build_canonical_artifact_bytes(**common, evaluation_chain_tip=None)
    b_tipA = build_canonical_artifact_bytes(**common, evaluation_chain_tip="a" * 64)
    b_tipB = build_canonical_artifact_bytes(**common, evaluation_chain_tip="b" * 64)

    assert b_none != b_tipA
    assert b_tipA != b_tipB


# ---------------------------------------------------------------------------
# Backward compat
# ---------------------------------------------------------------------------

def test_backward_compat_artifact_without_tip():
    artifact = CanonicalDecisionArtifact(
        decision_id="d-legacy",
        timestamp="2026-04-12T00:00:00+00:00",
        input_hash="0" * 64,
        rule_set=({"rule_id": "R1", "version": "v1"},),
        trace_hash="0" * 64,
        decision="pass",
        execution_metadata={"host": "h"},
        artifact_metadata={"gen": "t"},
        issuer_id="orin-system",
        key_id="k1",
        algorithm="Ed25519",
        signature="",
    )
    assert artifact.evaluation_chain_tip is None
    d = artifact.to_dict()
    assert d["evaluation_chain_tip"] is None

    # default tip path in canonical bytes is callable
    b = build_canonical_artifact_bytes(
        decision_id=artifact.decision_id,
        timestamp=artifact.timestamp,
        input_hash=artifact.input_hash,
        rule_set=artifact.rule_set,
        trace_hash=artifact.trace_hash,
        decision=artifact.decision,
        execution_metadata=artifact.execution_metadata,
        artifact_metadata=artifact.artifact_metadata,
        issuer_id=artifact.issuer_id,
        key_id=artifact.key_id,
        algorithm=artifact.algorithm,
    )
    assert isinstance(b, bytes)
    # trailing empty-tip line present
    assert b.endswith(b"Ed25519\n\n")
