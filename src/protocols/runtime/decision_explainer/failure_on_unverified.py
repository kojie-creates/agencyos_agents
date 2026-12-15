"""
Failure-on-unverified enforcement — WQ-UNI-005.

Provides require_field() and require_traceability() guards that raise
DecisionExplainerError when fields are None or traceability cannot be established.
"""

from __future__ import annotations

from src.protocols.runtime.decision_explainer.exceptions import DecisionExplainerError


def require_field(value: object, field_path: str) -> None:
    """
    Verify that a field is not None.

    Parameters
    ----------
    value : object
        The field value to check.
    field_path : str
        Dot-notation path to the field (e.g. ``"artifact.decision_id"``).

    Raises
    ------
    DecisionExplainerError
        When ``value is None``.
    """
    if value is None:
        raise DecisionExplainerError(
            f"Missing required field: {field_path} is None or unverifiable."
        )


def require_traceability(evaluation_chain_tip: str | None) -> None:
    """
    Verify that evaluation chain traceability can be established.

    Parameters
    ----------
    evaluation_chain_tip : str | None
        The evaluation_chain_tip from CanonicalDecisionArtifact.

    Raises
    ------
    DecisionExplainerError
        When ``evaluation_chain_tip is None`` or empty.
    """
    if evaluation_chain_tip is None:
        raise DecisionExplainerError(
            "Unverifiable traceability: evaluation_chain_tip is None. "
            "Cannot establish causal chain for this decision."
        )
    if not evaluation_chain_tip:
        raise DecisionExplainerError(
            "Unverifiable traceability: evaluation_chain_tip is empty. "
            "Cannot establish causal chain for this decision."
        )
