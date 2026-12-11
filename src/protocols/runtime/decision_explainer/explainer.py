"""
Decision Explainer — WQ-UNI-005.

Produces explainable, deterministic output from CanonicalDecisionArtifact +
ModelReasoning. Missing or unverifiable fields raise DecisionExplainerError.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.decision_artifact.schema import CanonicalDecisionArtifact
from src.protocols.runtime.decision_explainer.failure_on_unverified import (
    require_traceability,
    require_field,
)
from src.protocols.runtime.reasoning.schema import ModelReasoning


from src.protocols.runtime.decision_explainer.exceptions import DecisionExplainerError


# ---------------------------------------------------------------------------
# Output schema — frozen dataclass (mirrors ModelRecord pattern)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DecisionExplanation:
    """
    Immutable, deterministic explanation of a governance decision.

    Produced by DecisionExplainer.produce(). Serializable to dict via
    to_dict(). Conforms to upstream schema contracts from
    CanonicalDecisionArtifact and ModelReasoning.

    Fields
    -------
    decision_id : str
        Links to the CanonicalDecisionArtifact.decision_id.
    timestamp : str
        ISO8601 UTC timestamp of when the explanation was generated.
    temporal_validity : dict
        Contains ``valid_from``, ``valid_until`` bounds.
    artifact_summary : dict
        Key fields extracted from CanonicalDecisionArtifact.
    reasoning_summary : dict
        Key fields extracted from ModelReasoning.
    traceability_summary : dict
        Chains decision -> rule_set -> evaluation_chain (when available).
    schema_version : str
        Explainer output schema version.
    """

    decision_id: str
    timestamp: str
    temporal_validity: dict[str, str]
    artifact_summary: dict[str, Any]
    reasoning_summary: dict[str, Any]
    traceability_summary: dict[str, Any]
    schema_version: str = "1.0"

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict representation."""
        return {
            "decision_id": self.decision_id,
            "timestamp": self.timestamp,
            "temporal_validity": dict(self.temporal_validity),
            "artifact_summary": dict(self.artifact_summary),
            "reasoning_summary": dict(self.reasoning_summary),
            "traceability_summary": dict(self.traceability_summary),
            "schema_version": self.schema_version,
        }


# ---------------------------------------------------------------------------
# Explainer
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DecisionExplainer:
    """
    Produces deterministic DecisionExplanation output from a
    CanonicalDecisionArtifact + ModelReasoning pair.

    Parameters
    ----------
    artifact : CanonicalDecisionArtifact
        The canonical decision artifact (source of truth).
    reasoning : ModelReasoning
        The captured model reasoning for the decision.

    Raises
    ------
    DecisionExplainerError
        When any required field is None or traceability cannot be established.
    """

    artifact: CanonicalDecisionArtifact
    reasoning: ModelReasoning

    def produce(self) -> DecisionExplanation:
        """
        Generate a deterministic DecisionExplanation.

        All fields from artifact and reasoning are extracted; missing or
        unverifiable fields raise DecisionExplainerError. Output includes
        temporal validity context.

        Returns
        -------
        DecisionExplanation
            Frozen dataclass with full explanation.
        """
        # Require traceability first — evaluation_chain_tip must be present;
        # require_field would emit a generic missing-field message before the
        # more specific traceability check could run.
        require_traceability(self.artifact.evaluation_chain_tip)

        # Require all critical artifact fields are non-None
        require_field(self.artifact.decision_id, "artifact.decision_id")
        require_field(self.artifact.timestamp, "artifact.timestamp")
        require_field(self.artifact.decision, "artifact.decision")
        require_field(self.artifact.rule_set, "artifact.rule_set")

        # Require reasoning fields
        require_field(self.reasoning.reasoning_id, "reasoning.reasoning_id")
        require_field(self.reasoning.reasoning_summary, "reasoning.reasoning_summary")
        require_field(self.reasoning.captured_at, "reasoning.captured_at")

        temporal_validity = {
            "valid_from": self.artifact.timestamp,
            "valid_until": self._compute_valid_until(self.artifact.timestamp),
        }

        artifact_summary = {
            "decision_id": self.artifact.decision_id,
            "decision": self.artifact.decision,
            "rule_set": list(self.artifact.rule_set),
            "trace_hash": self.artifact.trace_hash,
            "input_hash": self.artifact.input_hash,
        }

        reasoning_summary = {
            "reasoning_id": self.reasoning.reasoning_id,
            "reasoning_summary": self.reasoning.reasoning_summary,
            "confidence_score": self.reasoning.confidence_score,
            "model_metadata": dict(self.reasoning.model_metadata),
            "tool_calls_count": len(self.reasoning.tool_calls),
            "captured_at": self.reasoning.captured_at,
        }

        traceability_summary = {
            "evaluation_chain_tip": self.artifact.evaluation_chain_tip,
            "rule_count": len(self.artifact.rule_set),
            "framework_mapping_reference": (
                dict(self.artifact.framework_mapping_reference)
                if self.artifact.framework_mapping_reference is not None
                else None
            ),
        }

        return DecisionExplanation(
            decision_id=self.artifact.decision_id,
            timestamp=self.artifact.timestamp,  # deterministic — from immutable artifact
            temporal_validity=temporal_validity,
            artifact_summary=artifact_summary,
            reasoning_summary=reasoning_summary,
            traceability_summary=traceability_summary,
        )

    @staticmethod
    def _compute_valid_until(decision_timestamp: str) -> str:
        """
        Compute a valid_until timestamp from decision_timestamp.

        Uses a fixed 24-hour validity window for temporal context.
        Subclasses or callers may override with policy-driven windows.
        """
        try:
            dt = datetime.fromisoformat(decision_timestamp)
        except ValueError:
            # If parsing fails, use a far-future sentinel
            return "9999-12-31T23:59:59.999999+00:00"

        from datetime import timedelta

        valid_until = dt + timedelta(hours=24)
        return valid_until.isoformat()
