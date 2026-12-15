"""WQ-UNI-075 — Data Lineage & Sovereignty Engine.

The DataLineageSovereigntyEngine is the enforcement core for WQ-UNI-075.
It validates data flows against:
  1. Explicit lineage registration (missing lineage = failure, never silent pass)
  2. Temporal validity of declared flow edges
  3. Schema contract presence for regulated/sensitive flows
  4. Cross-border sovereignty rules (GDPR/EU Data Act)

All validation is deterministic: same inputs → same result.
No implicit movement is ever permitted.

Dependencies:
  - runtime/data_lineage/schema.py       (DataFlowGraph, LineageValidationResult, ...)
  - runtime/data_lineage/cross_border_rules.py (CrossBorderRuleRegistry)
  - runtime/governance/data_lineage.py   (DataLineageRecord — consumed as input evidence)
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from .cross_border_rules import CrossBorderRuleRegistry
from .schema import (
    CrossBorderTransfer,
    DataFlowEdge,
    DataFlowGraph,
    LineageFailureReason,
    LineageValidationResult,
    SovereigntyViolation,
    TransferValidationStatus,
)

# Classifications that require explicit lineage enforcement
_ENFORCED_CLASSIFICATIONS = {"sensitive", "regulated"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class DataLineageSovereigntyEngine:
    """Validates data flows and enforces sovereignty constraints.

    Usage:
        graph = DataFlowGraph()
        graph.register_node(DataFlowNode(...))
        graph.register_edge(DataFlowEdge(...))

        engine = DataLineageSovereigntyEngine(graph)
        results = engine.validate_all()

    All results are LineageValidationResult instances. A result with
    valid=False MUST halt downstream processing for that flow.
    """

    def __init__(
        self,
        graph: DataFlowGraph,
        rule_registry: Optional[CrossBorderRuleRegistry] = None,
        reference_time: Optional[str] = None,
    ) -> None:
        """
        Args:
            graph:          The declared data flow graph to validate.
            rule_registry:  Cross-border rule registry. Defaults to built-in rules.
            reference_time: ISO8601 UTC timestamp used as "now" for temporal checks.
                            Defaults to current UTC time. Provide for deterministic replay.
        """
        self._graph = graph
        self._rules = rule_registry or CrossBorderRuleRegistry()
        self._reference_time = reference_time or _now_iso()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def validate_edge(self, edge_id: str) -> LineageValidationResult:
        """Validate a single declared flow edge.

        Checks:
          1. Edge exists in graph (else missing_lineage failure).
          2. Source and target nodes are registered.
          3. Temporal validity (valid_from ≤ now; valid_until not expired).
          4. Schema contract present for regulated/sensitive flows.
          5. Cross-border sovereignty if jurisdictions differ.

        Returns a LineageValidationResult with valid=False on any failure.
        """
        edge = self._graph.get_edge(edge_id)
        if edge is None:
            return self._fail(
                edge_id=edge_id,
                reason=LineageFailureReason.MISSING_LINEAGE,
                detail=f"Edge '{edge_id}' is not registered in the data flow graph.",
            )

        # Node registration check
        source_node = self._graph.get_node(edge.source_node_id)
        target_node = self._graph.get_node(edge.target_node_id)

        if source_node is None:
            return self._fail(
                edge_id=edge_id,
                reason=LineageFailureReason.MISSING_LINEAGE,
                detail=f"Source node '{edge.source_node_id}' is not registered.",
            )
        if target_node is None:
            return self._fail(
                edge_id=edge_id,
                reason=LineageFailureReason.MISSING_LINEAGE,
                detail=f"Target node '{edge.target_node_id}' is not registered.",
            )

        # Temporal validity
        temporal_result = self._check_temporal_validity(edge)
        if temporal_result is not None:
            return temporal_result

        # Schema contract enforcement for regulated/sensitive
        if edge.data_classification in _ENFORCED_CLASSIFICATIONS:
            if not edge.schema_contract:
                return self._fail(
                    edge_id=edge_id,
                    reason=LineageFailureReason.SCHEMA_CONTRACT_MISMATCH,
                    detail=(
                        f"Edge '{edge_id}' carries '{edge.data_classification}' data "
                        f"but declares no schema_contract. All regulated/sensitive flows "
                        f"must specify a schema contract."
                    ),
                )

        # Cross-border sovereignty check
        if source_node.jurisdiction != target_node.jurisdiction:
            sovereignty_result = self._check_cross_border(edge, source_node.jurisdiction, target_node.jurisdiction)
            if sovereignty_result is not None:
                return sovereignty_result

        # All checks passed
        return LineageValidationResult(
            result_id=f"lvr_{uuid.uuid4().hex[:16]}",
            edge_id=edge_id,
            valid=True,
            checked_at=self._reference_time,
        )

    def validate_all(self) -> List[LineageValidationResult]:
        """Validate all edges in the graph.

        Returns one LineageValidationResult per edge.
        Results with valid=False indicate enforcement failures.
        """
        return [self.validate_edge(eid) for eid in self._graph.edges]

    def validate_flow_exists(
        self,
        source_node_id: str,
        target_node_id: str,
        data_classification: str,
    ) -> LineageValidationResult:
        """Assert that at least one declared edge exists between source and target
        for the given classification level.

        This enforces the rule: no implicit flows. If no matching declared edge
        is found, a missing_lineage failure is returned.
        """
        matching = [
            e for e in self._graph.edges_from(source_node_id)
            if e.target_node_id == target_node_id
            and e.data_classification == data_classification
        ]
        if not matching:
            return self._fail(
                edge_id=None,
                reason=LineageFailureReason.MISSING_LINEAGE,
                detail=(
                    f"No declared flow edge found from '{source_node_id}' to "
                    f"'{target_node_id}' for classification '{data_classification}'. "
                    f"All data movement must be explicitly declared."
                ),
            )
        # Validate the first matching edge (any valid edge satisfies the assertion)
        for edge in matching:
            result = self.validate_edge(edge.edge_id)
            if result.valid:
                return result
        # All matching edges failed — return last failure
        return self.validate_edge(matching[-1].edge_id)

    def build_cross_border_transfer(
        self,
        edge: DataFlowEdge,
        origin_jurisdiction: str,
        destination_jurisdiction: str,
    ) -> CrossBorderTransfer:
        """Evaluate and construct a CrossBorderTransfer record for an edge.

        This records the sovereignty evaluation outcome for audit purposes,
        regardless of whether the transfer is allowed or blocked.
        """
        status, rule = self._rules.evaluate(
            origin_jurisdiction,
            destination_jurisdiction,
            edge.data_classification,
        )
        return CrossBorderTransfer(
            transfer_id=f"cbt_{uuid.uuid4().hex[:16]}",
            edge_id=edge.edge_id,
            origin_jurisdiction=origin_jurisdiction,
            destination_jurisdiction=destination_jurisdiction,
            data_classification=edge.data_classification,
            regulatory_basis=rule.regulatory_basis if rule else None,
            initiated_at=self._reference_time,
            validation_status=status,
            validated_by=rule.rule_id if rule else "no_matching_rule",
            blocking_reason=rule.blocking_reason if rule else (
                "No matching cross-border rule found. Transfer blocked by default."
            ),
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _check_temporal_validity(self, edge: DataFlowEdge) -> Optional[LineageValidationResult]:
        """Return a failure result if the edge's temporal declaration is invalid."""
        try:
            valid_from = datetime.fromisoformat(edge.valid_from)
        except (ValueError, TypeError):
            return self._fail(
                edge_id=edge.edge_id,
                reason=LineageFailureReason.TEMPORAL_VALIDITY_EXPIRED,
                detail=f"Edge '{edge.edge_id}' has invalid valid_from timestamp: '{edge.valid_from}'.",
            )

        try:
            ref = datetime.fromisoformat(self._reference_time)
        except (ValueError, TypeError):
            ref = datetime.now(timezone.utc)

        # Normalise to offset-aware if needed
        if valid_from.tzinfo is None:
            valid_from = valid_from.replace(tzinfo=timezone.utc)
        if ref.tzinfo is None:
            ref = ref.replace(tzinfo=timezone.utc)

        if ref < valid_from:
            return self._fail(
                edge_id=edge.edge_id,
                reason=LineageFailureReason.TEMPORAL_VALIDITY_EXPIRED,
                detail=(
                    f"Edge '{edge.edge_id}' is not yet valid: valid_from is '{edge.valid_from}', "
                    f"reference time is '{self._reference_time}'."
                ),
            )

        if edge.valid_until is not None:
            try:
                valid_until = datetime.fromisoformat(edge.valid_until)
                if valid_until.tzinfo is None:
                    valid_until = valid_until.replace(tzinfo=timezone.utc)
                if ref > valid_until:
                    return self._fail(
                        edge_id=edge.edge_id,
                        reason=LineageFailureReason.TEMPORAL_VALIDITY_EXPIRED,
                        detail=(
                            f"Edge '{edge.edge_id}' has expired: valid_until was '{edge.valid_until}', "
                            f"reference time is '{self._reference_time}'."
                        ),
                    )
            except (ValueError, TypeError):
                return self._fail(
                    edge_id=edge.edge_id,
                    reason=LineageFailureReason.TEMPORAL_VALIDITY_EXPIRED,
                    detail=f"Edge '{edge.edge_id}' has invalid valid_until timestamp: '{edge.valid_until}'.",
                )

        return None  # Temporal check passed

    def _check_cross_border(
        self,
        edge: DataFlowEdge,
        origin: str,
        destination: str,
    ) -> Optional[LineageValidationResult]:
        """Return a failure result if cross-border sovereignty rules block this edge."""
        status, rule = self._rules.evaluate(origin, destination, edge.data_classification)

        if status in (TransferValidationStatus.BLOCKED, TransferValidationStatus.PROHIBITED):
            blocking_reason = (
                rule.blocking_reason if rule and rule.blocking_reason
                else f"No matching cross-border rule permits transfer from '{origin}' to '{destination}'."
            )
            violation = SovereigntyViolation(
                violation_id=f"sv_{uuid.uuid4().hex[:16]}",
                transfer_id=f"cbt_{uuid.uuid4().hex[:16]}",
                edge_id=edge.edge_id,
                origin_jurisdiction=origin,
                destination_jurisdiction=destination,
                data_classification=edge.data_classification,
                reason=blocking_reason,
                detected_at=self._reference_time,
                rule_id=rule.rule_id if rule else "no_rule",
            )
            return LineageValidationResult(
                result_id=f"lvr_{uuid.uuid4().hex[:16]}",
                edge_id=edge.edge_id,
                valid=False,
                failure_reason=LineageFailureReason.CROSS_BORDER_VIOLATION,
                violations=[violation],
                checked_at=self._reference_time,
                detail=blocking_reason,
            )

        return None  # Cross-border check passed (ALLOWED or REQUIRES_CONSENT)

    @staticmethod
    def _fail(
        edge_id: Optional[str],
        reason: LineageFailureReason,
        detail: str,
        violations: Optional[List[SovereigntyViolation]] = None,
    ) -> LineageValidationResult:
        return LineageValidationResult(
            result_id=f"lvr_{uuid.uuid4().hex[:16]}",
            edge_id=edge_id,
            valid=False,
            failure_reason=reason,
            violations=violations or [],
            checked_at=_now_iso(),
            detail=detail,
        )
