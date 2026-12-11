"""
Tests for WQ-UNI-005 Decision Explanation Engine.

Runs against runtime/decision_explainer/.
"""

from __future__ import annotations

import pickle
from datetime import datetime, timedelta

import pytest

from src.protocols.runtime.decision_artifact.schema import CanonicalDecisionArtifact
from src.protocols.runtime.decision_explainer.explainer import DecisionExplanation, DecisionExplainer, DecisionExplainerError
from src.protocols.runtime.reasoning.schema import ModelReasoning


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

_MINIMAL_ARTIFACT = CanonicalDecisionArtifact(
    decision_id="550e8400-e29b-41d4-a716-446655440000",
    timestamp="2026-04-17T12:00:00.000000+00:00",
    input_hash="a" * 64,
    rule_set=(
        {"rule_id": "R-001", "version": "1.0"},
        {"rule_id": "R-002", "version": "2.1"},
    ),
    trace_hash="b" * 64,
    decision="pass",
    execution_metadata={"host": "test-host"},
    artifact_metadata={"generator": "test-generator"},
    issuer_id="test-issuer",
    key_id="test-key",
    algorithm="Ed25519",
    signature="c" * 128,
    evaluation_chain_tip="chain_tip_hash_value",
)

_MINIMAL_REASONING = ModelReasoning(
    reasoning_id="reasoning-001",
    decision_id="550e8400-e29b-41d4-a716-446655440000",
    reasoning_summary="All rules evaluated successfully.",
    confidence_score=0.95,
    tool_calls=(
        {"name": "evaluate_rule", "rule_id": "R-001", "result": "PASS"},
        {"name": "evaluate_rule", "rule_id": "R-002", "result": "PASS"},
    ),
    intermediate_outputs=(),
    model_metadata={"model_id": "test-model"},
    redacted=False,
    captured_at="2026-04-17T12:00:01.000000+00:00",
)


def _make_explainer(
    artifact: CanonicalDecisionArtifact | None = None,
    reasoning: ModelReasoning | None = None,
) -> DecisionExplainer:
    return DecisionExplainer(
        artifact=artifact or _MINIMAL_ARTIFACT,
        reasoning=reasoning or _MINIMAL_REASONING,
    )


# ---------------------------------------------------------------------------
# Test 1: determinism — identical inputs → identical output across 3 runs
# ---------------------------------------------------------------------------

def test_determinism() -> None:
    """
    Identical artifact + reasoning produces byte-for-byte identical
    DecisionExplanation across 3 consecutive runs.
    """
    runs = []
    for _ in range(3):
        explanation = _make_explainer().produce()
        # Serialize to bytes (pickle) to catch any internal state differences
        runs.append(pickle.dumps(explanation))

    assert runs[0] == runs[1] == runs[2], (
        "DecisionExplanation must be byte-for-byte reproducible across runs"
    )

    # Also verify dict-level equality
    r1 = _make_explainer().produce()
    r2 = _make_explainer().produce()
    assert r1.to_dict() == r2.to_dict()


# ---------------------------------------------------------------------------
# Test 2: failure_on_missing_data — None field → raises DecisionExplainerError
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "field_path,artifact_patch",
    [
        ("decision_id", {"decision_id": None}),
        ("timestamp", {"timestamp": None}),
        ("decision", {"decision": None}),
        ("rule_set", {"rule_set": None}),
    ],
)
def test_failure_on_missing_data(field_path: str, artifact_patch: dict) -> None:
    """
    Any None field in CanonicalDecisionArtifact raises DecisionExplainerError.
    """
    patched = _MINIMAL_ARTIFACT
    for key, val in artifact_patch.items():
        # Build a new artifact with the patched field
        patched = CanonicalDecisionArtifact(
            **{**patched.__dict__, key: val}
        )
    with pytest.raises(DecisionExplainerError, match=f"Missing required field.*{field_path}"):
        DecisionExplainer(artifact=patched, reasoning=_MINIMAL_REASONING).produce()


@pytest.mark.parametrize(
    "field_path,reasoning_patch",
    [
        ("reasoning_id", {"reasoning_id": None}),
        ("reasoning_summary", {"reasoning_summary": None}),
        ("captured_at", {"captured_at": None}),
    ],
)
def test_failure_on_missing_reasoning_data(field_path: str, reasoning_patch: dict) -> None:
    """
    Any None field in ModelReasoning raises DecisionExplainerError.
    """
    patched = ModelReasoning(
        **{**_MINIMAL_REASONING.__dict__, **reasoning_patch}
    )
    with pytest.raises(DecisionExplainerError, match=f"Missing required field.*{field_path}"):
        DecisionExplainer(artifact=_MINIMAL_ARTIFACT, reasoning=patched).produce()


# ---------------------------------------------------------------------------
# Test 3: failure_on_unverifiable_traceability — no evaluation_chain_tip
# ---------------------------------------------------------------------------

def test_failure_on_unverifiable_traceability() -> None:
    """
    Missing evaluation_chain_tip raises DecisionExplainerError.
    """
    artifact_no_chain = CanonicalDecisionArtifact(
        **{**_MINIMAL_ARTIFACT.__dict__, "evaluation_chain_tip": None}
    )
    with pytest.raises(DecisionExplainerError, match="Unverifiable traceability"):
        DecisionExplainer(artifact=artifact_no_chain, reasoning=_MINIMAL_REASONING).produce()


def test_failure_on_empty_evaluation_chain_tip() -> None:
    """
    Empty-string evaluation_chain_tip raises DecisionExplainerError.
    """
    artifact_empty_chain = CanonicalDecisionArtifact(
        **{**_MINIMAL_ARTIFACT.__dict__, "evaluation_chain_tip": ""}
    )
    with pytest.raises(DecisionExplainerError, match="Unverifiable traceability"):
        DecisionExplainer(artifact=artifact_empty_chain, reasoning=_MINIMAL_REASONING).produce()


# ---------------------------------------------------------------------------
# Test 4: temporal_validity_context — output includes timestamp bounds
# ---------------------------------------------------------------------------

def test_temporal_validity_context() -> None:
    """
    DecisionExplanation.temporal_validity contains valid_from, valid_until;
    valid_from matches artifact.timestamp; valid_until is exactly 24h later.
    """
    explanation = _make_explainer().produce()

    tv = explanation.temporal_validity
    assert "valid_from" in tv
    assert "valid_until" in tv

    # valid_from must equal artifact timestamp
    assert tv["valid_from"] == _MINIMAL_ARTIFACT.timestamp

    # valid_until must be exactly 24h after valid_from
    valid_from_dt = datetime.fromisoformat(tv["valid_from"])
    valid_until_dt = datetime.fromisoformat(tv["valid_until"])
    assert valid_until_dt == valid_from_dt + timedelta(hours=24)


# ---------------------------------------------------------------------------
# Test 5: schema_contract_conformance — output conforms to upstream schemas
# ---------------------------------------------------------------------------

def test_schema_contract_conformance() -> None:
    """
    DecisionExplanation.to_dict() returns a dict whose required top-level
    keys are present and non-None, matching the declared output schema.
    """
    explanation = _make_explainer().produce()
    d = explanation.to_dict()

    # Required top-level keys per DecisionExplanation schema
    required_keys = [
        "decision_id",
        "timestamp",
        "temporal_validity",
        "artifact_summary",
        "reasoning_summary",
        "traceability_summary",
        "schema_version",
    ]
    for key in required_keys:
        assert key in d, f"Missing required output key: {key}"
        assert d[key] is not None, f"Output key {key} must not be None"

    # artifact_summary sub-keys
    assert "decision_id" in d["artifact_summary"]
    assert "decision" in d["artifact_summary"]
    assert "rule_set" in d["artifact_summary"]

    # traceability_summary must include evaluation_chain_tip
    assert "evaluation_chain_tip" in d["traceability_summary"]
    assert d["traceability_summary"]["evaluation_chain_tip"] == "chain_tip_hash_value"


# ---------------------------------------------------------------------------
# Test 6: all_decisions_explainable — CanonicalDecisionArtifact → valid output
# ---------------------------------------------------------------------------

def test_all_decisions_explainable() -> None:
    """
    Given a fully-populated CanonicalDecisionArtifact + ModelReasoning pair,
    explainer always produces a valid DecisionExplanation.
    """
    # Vary decision types to ensure explainability is not decision-type dependent
    for decision in ("pass", "block", "error", "degrade"):
        artifact = CanonicalDecisionArtifact(
            **{**_MINIMAL_ARTIFACT.__dict__, "decision": decision}
        )
        explanation = DecisionExplainer(artifact=artifact, reasoning=_MINIMAL_REASONING).produce()
        assert explanation is not None
        assert isinstance(explanation, DecisionExplanation)
        assert explanation.artifact_summary["decision"] == decision
        assert explanation.decision_id == _MINIMAL_ARTIFACT.decision_id

    # With framework_mapping_reference present
    artifact_with_framework = CanonicalDecisionArtifact(
        **{**_MINIMAL_ARTIFACT.__dict__, "framework_mapping_reference": {"EU-AI-Act": "high"}}
    )
    explanation = DecisionExplainer(
        artifact=artifact_with_framework, reasoning=_MINIMAL_REASONING
    ).produce()
    assert (
        explanation.traceability_summary["framework_mapping_reference"]
        == {"EU-AI-Act": "high"}
    )
