"""
WQ-130 — External-Origin Validation in Admissibility Evaluation

Enforces external-origin grounding requirement at runtime during admissibility
evaluation. Implements the invariant defined in:
  context/governance/external_origin_grounding_invariant.md (WQ-129)

Rules enforced:
  - Every admissibility proof must contain at least one dependency path terminating
    in an external_origin source with verifiable=True.
  - Self-grounded proof graphs (all paths terminate in internal_derived or
    unverifiable mixed_origin) fail with SELF_GROUNDED_PROOF_GRAPH.
  - Failure modes: RECURSIVE_GROUNDING, AUTHORITY_SELF_REFERENCE,
    DERIVED_AUTHORITY_ESCALATION.
  - Evaluation occurs at the execution boundary and upstream construction gates.

Authority:
  context/governance/external_origin_grounding_invariant.md (WQ-129)

Usage:
  from src.protocols.runtime.admissibility.external_origin_validator import (
      ExternalOriginValidator,
      OriginValidationResult,
  )

  validator = ExternalOriginValidator()
  result = validator.validate_provenance_chain(provenance_chain)
  if not result.grounding_satisfied:
      # reject candidate_state — SELF_GROUNDED_PROOF_GRAPH or named failure
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------------
# Typed failure constants — WQ-129 §5
# ---------------------------------------------------------------------------

SELF_GROUNDED_PROOF_GRAPH = "SELF_GROUNDED_PROOF_GRAPH"
RECURSIVE_GROUNDING = "RECURSIVE_GROUNDING"
AUTHORITY_SELF_REFERENCE = "AUTHORITY_SELF_REFERENCE"
DERIVED_AUTHORITY_ESCALATION = "DERIVED_AUTHORITY_ESCALATION"
MISSING_ORIGIN_CLASS = "MISSING_ORIGIN_CLASS"
MISSING_EXTERNAL_ENTRY = "MISSING_EXTERNAL_ENTRY"
EMPTY_PROVENANCE_CHAIN = "EMPTY_PROVENANCE_CHAIN"
INVALID_PROVENANCE_CHAIN = "INVALID_PROVENANCE_CHAIN"

# Valid origin_class values — WQ-129 §1
VALID_ORIGIN_CLASSES = {"external_origin", "internal_derived", "mixed_origin"}

# Internal system identifiers — treated as internal_derived regardless of claimed class.
# The InnerLight runtime and all its components are never external_origin. (WQ-129 §5.2)
_INTERNAL_AUTHORITY_PREFIXES = (
    "innerlight",
    "runtime",
    "system",
    "internal",
    "derived",
    "handoff",
    "queue",
    "admissibility",
)


# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class NodeOriginResult:
    """
    Evaluation result for a single provenance chain node.

    Fields:
        node_id:             Identifier of this node.
        origin_class:        Validated origin_class (or claimed, if invalid).
        grounding_satisfied: True if this node is external_origin with verifiable=True.
        failure_type:        Named failure if this node has a violation. None if clean.
        detail:              Human-readable context for failures.
    """

    node_id: str
    origin_class: Optional[str]
    grounding_satisfied: bool
    failure_type: Optional[str] = None
    detail: Optional[str] = None


@dataclass(frozen=True)
class OriginValidationResult:
    """
    Result of external-origin grounding validation for a full provenance chain.

    Fields:
        grounding_satisfied:     True iff at least one node has external_origin
                                 with verifiable=True.
        grounding_terminus:      node_id of the qualifying external_origin node, if found.
        failure_type:            Named failure mode when grounding_satisfied=False.
        node_results:            Per-node validation results.
        detail:                  Summary detail.
    """

    grounding_satisfied: bool
    grounding_terminus: Optional[str]
    failure_type: Optional[str]
    node_results: List[NodeOriginResult]
    detail: str


# ---------------------------------------------------------------------------
# Validator
# ---------------------------------------------------------------------------


class ExternalOriginValidator:
    """
    WQ-130 — Runtime external-origin grounding validator.

    Evaluates provenance chains against the external grounding invariant
    defined in WQ-129. Fails closed: any exception produces SELF_GROUNDED_PROOF_GRAPH.

    Call validate_provenance_chain() with the provenance_chain list from
    a candidate_admissibility, derived_artifact_admissibility, or
    cross-system admissibility_proof structure.
    """

    def validate_provenance_chain(
        self,
        provenance_chain: Any,
    ) -> OriginValidationResult:
        """
        Validate a provenance chain for external-origin grounding.

        Args:
            provenance_chain: The provenance_chain list from an admissibility
                              structure. Each node must be a dict conforming to
                              WQ-129 §6.

        Returns:
            OriginValidationResult with grounding_satisfied=True if at least
            one node is external_origin with verifiable=True, or False with a
            named failure_type otherwise.
        """
        try:
            return self._validate(provenance_chain)
        except Exception as exc:
            return OriginValidationResult(
                grounding_satisfied=False,
                grounding_terminus=None,
                failure_type=SELF_GROUNDED_PROOF_GRAPH,
                node_results=[],
                detail=f"validation_failure: {exc}",
            )

    def _validate(self, provenance_chain: Any) -> OriginValidationResult:
        # Chain must be a non-empty list
        if provenance_chain is None or not isinstance(provenance_chain, list):
            return OriginValidationResult(
                grounding_satisfied=False,
                grounding_terminus=None,
                failure_type=INVALID_PROVENANCE_CHAIN,
                node_results=[],
                detail="provenance_chain is not a list",
            )

        if len(provenance_chain) == 0:
            return OriginValidationResult(
                grounding_satisfied=False,
                grounding_terminus=None,
                failure_type=EMPTY_PROVENANCE_CHAIN,
                node_results=[],
                detail="provenance_chain is empty — no grounding possible",
            )

        node_results: List[NodeOriginResult] = []
        grounding_terminus: Optional[str] = None

        for node in provenance_chain:
            node_result = self._validate_node(node)
            node_results.append(node_result)

            # First valid external_origin terminus wins
            if node_result.grounding_satisfied and grounding_terminus is None:
                grounding_terminus = node_result.node_id

        # Determine overall failure type when grounding is not satisfied
        if grounding_terminus is not None:
            return OriginValidationResult(
                grounding_satisfied=True,
                grounding_terminus=grounding_terminus,
                failure_type=None,
                node_results=node_results,
                detail=f"external grounding satisfied — terminus: {grounding_terminus}",
            )

        # No external_origin terminus found — determine most specific failure
        failure_type = self._classify_chain_failure(node_results)
        return OriginValidationResult(
            grounding_satisfied=False,
            grounding_terminus=None,
            failure_type=failure_type,
            node_results=node_results,
            detail=self._describe_chain_failure(failure_type, node_results),
        )

    def _validate_node(self, node: Any) -> NodeOriginResult:
        """Validate a single provenance chain node."""
        if not isinstance(node, dict):
            return NodeOriginResult(
                node_id="<invalid>",
                origin_class=None,
                grounding_satisfied=False,
                failure_type=INVALID_PROVENANCE_CHAIN,
                detail="node is not a dict",
            )

        node_id = node.get("node_id") or node.get("source_id") or "<unknown>"
        origin_class = node.get("origin_class")

        # origin_class is required — no inference or defaulting
        if not origin_class:
            return NodeOriginResult(
                node_id=str(node_id),
                origin_class=None,
                grounding_satisfied=False,
                failure_type=MISSING_ORIGIN_CLASS,
                detail=f"node '{node_id}' missing origin_class — cannot classify",
            )

        if origin_class not in VALID_ORIGIN_CLASSES:
            return NodeOriginResult(
                node_id=str(node_id),
                origin_class=origin_class,
                grounding_satisfied=False,
                failure_type=MISSING_ORIGIN_CLASS,
                detail=f"node '{node_id}' has unknown origin_class: '{origin_class}'",
            )

        if origin_class == "internal_derived":
            return NodeOriginResult(
                node_id=str(node_id),
                origin_class=origin_class,
                grounding_satisfied=False,
                failure_type=None,
                detail=None,
            )

        if origin_class == "mixed_origin":
            # mixed_origin can only satisfy grounding if external component is
            # explicitly identified and verifiable (WQ-129 §1.3)
            external_entry = node.get("external_entry")
            verifiable = node.get("verifiable", False)
            if external_entry and verifiable:
                # Check for authority self-reference — system cannot be its own external
                if self._is_internal_authority(str(external_entry)):
                    return NodeOriginResult(
                        node_id=str(node_id),
                        origin_class=origin_class,
                        grounding_satisfied=False,
                        failure_type=AUTHORITY_SELF_REFERENCE,
                        detail=(
                            f"node '{node_id}' claims external_entry '{external_entry}' "
                            "but entry resolves to an internal system component"
                        ),
                    )
                return NodeOriginResult(
                    node_id=str(node_id),
                    origin_class=origin_class,
                    grounding_satisfied=True,
                    failure_type=None,
                    detail=None,
                )
            return NodeOriginResult(
                node_id=str(node_id),
                origin_class=origin_class,
                grounding_satisfied=False,
                failure_type=None,
                detail=(
                    f"node '{node_id}' is mixed_origin but external component "
                    "is not identified and verifiable"
                ),
            )

        # origin_class == "external_origin"
        # Requires external_entry populated and verifiable=True (WQ-129 §6)
        external_entry = node.get("external_entry")
        verifiable = node.get("verifiable", False)

        if not external_entry:
            return NodeOriginResult(
                node_id=str(node_id),
                origin_class=origin_class,
                grounding_satisfied=False,
                failure_type=MISSING_EXTERNAL_ENTRY,
                detail=(
                    f"node '{node_id}' claims external_origin but "
                    "external_entry is absent — claim is unverifiable"
                ),
            )

        # Authority self-reference check — InnerLight runtime is never external (WQ-129 §5.2)
        if self._is_internal_authority(str(external_entry)):
            return NodeOriginResult(
                node_id=str(node_id),
                origin_class=origin_class,
                grounding_satisfied=False,
                failure_type=AUTHORITY_SELF_REFERENCE,
                detail=(
                    f"node '{node_id}' claims external_origin but "
                    f"external_entry '{external_entry}' resolves to an internal "
                    "system component — the runtime cannot be its own external source"
                ),
            )

        if not verifiable:
            return NodeOriginResult(
                node_id=str(node_id),
                origin_class=origin_class,
                grounding_satisfied=False,
                failure_type=None,
                detail=(
                    f"node '{node_id}' has external_origin and external_entry "
                    "but verifiable=False — grounding claim cannot be confirmed"
                ),
            )

        return NodeOriginResult(
            node_id=str(node_id),
            origin_class=origin_class,
            grounding_satisfied=True,
            failure_type=None,
            detail=None,
        )

    def _is_internal_authority(self, entry: str) -> bool:
        """
        Return True if the external_entry identifier resolves to an internal
        system component. The InnerLight runtime and all its components are
        never external_origin. (WQ-129 §5.2)
        """
        entry_lower = entry.lower()
        return any(
            entry_lower.startswith(prefix) for prefix in _INTERNAL_AUTHORITY_PREFIXES
        )

    def _classify_chain_failure(
        self,
        node_results: List[NodeOriginResult],
    ) -> str:
        """
        Determine the most specific failure type for a chain with no external terminus.

        Priority:
          AUTHORITY_SELF_REFERENCE — system asserted itself as external
          DERIVED_AUTHORITY_ESCALATION — a node claimed external_origin but had
            no valid external_entry (escalated origin without basis)
          RECURSIVE_GROUNDING — all nodes are internal_derived (fully self-closed)
          SELF_GROUNDED_PROOF_GRAPH — mixed/unverifiable cases
        """
        has_self_reference = any(
            n.failure_type == AUTHORITY_SELF_REFERENCE for n in node_results
        )
        if has_self_reference:
            return AUTHORITY_SELF_REFERENCE

        # Derived authority escalation: node claims external_origin but
        # external_entry is missing — origin claim is stronger than basis warrants
        has_escalation = any(
            n.origin_class == "external_origin"
            and n.failure_type == MISSING_EXTERNAL_ENTRY
            for n in node_results
        )
        if has_escalation:
            return DERIVED_AUTHORITY_ESCALATION

        # Recursive grounding: every node is internal_derived with no failure
        all_internal = all(n.origin_class == "internal_derived" for n in node_results)
        if all_internal:
            return RECURSIVE_GROUNDING

        return SELF_GROUNDED_PROOF_GRAPH

    def _describe_chain_failure(
        self,
        failure_type: str,
        node_results: List[NodeOriginResult],
    ) -> str:
        """Produce a human-readable summary for a failed chain."""
        origin_counts: Dict[str, int] = {}
        for n in node_results:
            key = n.origin_class or "unknown"
            origin_counts[key] = origin_counts.get(key, 0) + 1

        summary = ", ".join(f"{v}x {k}" for k, v in sorted(origin_counts.items()))
        return (
            f"{failure_type} — no external_origin terminus found in chain "
            f"({len(node_results)} nodes: {summary})"
        )

    # ------------------------------------------------------------------
    # Convenience: validate a full candidate_admissibility structure
    # ------------------------------------------------------------------

    def validate_candidate_admissibility(
        self,
        candidate_admissibility: Any,
    ) -> OriginValidationResult:
        """
        Validate external-origin grounding for a candidate_admissibility dict.

        Extracts the provenance_chain from candidate_admissibility.provenance
        and runs full chain validation.

        Args:
            candidate_admissibility: The candidate_admissibility dict from a
                                     candidate_state (WQ-116 §3.1).

        Returns:
            OriginValidationResult.
        """
        try:
            if not isinstance(candidate_admissibility, dict):
                return OriginValidationResult(
                    grounding_satisfied=False,
                    grounding_terminus=None,
                    failure_type=INVALID_PROVENANCE_CHAIN,
                    node_results=[],
                    detail="candidate_admissibility is not a dict",
                )

            provenance = candidate_admissibility.get("provenance")
            if not isinstance(provenance, dict):
                return OriginValidationResult(
                    grounding_satisfied=False,
                    grounding_terminus=None,
                    failure_type=INVALID_PROVENANCE_CHAIN,
                    node_results=[],
                    detail="candidate_admissibility.provenance is missing or not a dict",
                )

            provenance_chain = provenance.get("provenance_chain")
            return self.validate_provenance_chain(provenance_chain)

        except Exception as exc:
            return OriginValidationResult(
                grounding_satisfied=False,
                grounding_terminus=None,
                failure_type=SELF_GROUNDED_PROOF_GRAPH,
                node_results=[],
                detail=f"validation_failure: {exc}",
            )
