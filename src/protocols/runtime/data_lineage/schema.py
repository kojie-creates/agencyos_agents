"""WQ-UNI-075 — Data Lineage & Sovereignty Engine: Schema.

Core types for explicit data flow mapping and sovereignty enforcement.

Design invariants:
- All data flows must be explicitly declared; implicit flows are not permitted.
- Missing lineage for REGULATED or SENSITIVE data → validation failure (never silent pass).
- All types are frozen dataclasses for deterministic, reproducible outputs.
- Cross-border transfers carry their own explicit validation state.
"""
from __future__ import annotations

import enum
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class FlowDirection(str, enum.Enum):
    """Direction of a data flow between nodes."""
    INBOUND = "inbound"
    OUTBOUND = "outbound"
    INTERNAL = "internal"


class TransferValidationStatus(str, enum.Enum):
    """Outcome of a cross-border transfer validation check."""
    ALLOWED = "allowed"
    BLOCKED = "blocked"
    REQUIRES_CONSENT = "requires_consent"
    PROHIBITED = "prohibited"


class LineageFailureReason(str, enum.Enum):
    """Reason a lineage validation failed."""
    MISSING_LINEAGE = "missing_lineage"
    CROSS_BORDER_VIOLATION = "cross_border_violation"
    SCHEMA_CONTRACT_MISMATCH = "schema_contract_mismatch"
    TEMPORAL_VALIDITY_EXPIRED = "temporal_validity_expired"
    UNVERIFIED_UPSTREAM = "unverified_upstream"
    # WQ-UNI-204: per-record jurisdiction boundary enforcement at writer/egress
    JURISDICTION_BOUNDARY_VIOLATION = "jurisdiction_boundary_violation"


# ---------------------------------------------------------------------------
# Flow graph nodes and edges
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DataFlowNode:
    """A named participant in a data flow (system, service, or component).

    Fields:
        node_id:        Unique identifier for this node.
        name:           Human-readable name (e.g. "user-service", "audit-log").
        jurisdiction:   Jurisdiction/region where data resides at this node
                        (e.g. "EU", "US-CA", "SG"). Required for sovereignty checks.
        system_label:   Optional label for the owning system or service category.
    """
    node_id: str
    name: str
    jurisdiction: str
    system_label: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "node_id": self.node_id,
            "name": self.name,
            "jurisdiction": self.jurisdiction,
            "system_label": self.system_label,
        }


@dataclass(frozen=True)
class DataFlowEdge:
    """An explicit, declared data flow between two nodes.

    Every flow that moves REGULATED or SENSITIVE data must be declared
    as a DataFlowEdge. Undeclared flows are treated as missing lineage.

    Fields:
        edge_id:            Unique identifier.
        source_node_id:     Origin node.
        target_node_id:     Destination node.
        data_classification: Classification level of data in this flow.
        direction:          Flow direction from source perspective.
        schema_contract:    Optional schema identifier both sides must conform to.
        valid_from:         ISO8601 UTC — when this flow declaration becomes valid.
        valid_until:        ISO8601 UTC — expiry of this flow declaration (None = indefinite).
        purpose:            Human-readable purpose label (e.g. "audit-export", "analytics").
    """
    edge_id: str
    source_node_id: str
    target_node_id: str
    data_classification: str  # DataClassification.value
    direction: FlowDirection
    purpose: str
    valid_from: str
    valid_until: Optional[str] = None
    schema_contract: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "edge_id": self.edge_id,
            "source_node_id": self.source_node_id,
            "target_node_id": self.target_node_id,
            "data_classification": self.data_classification,
            "direction": self.direction.value,
            "purpose": self.purpose,
            "valid_from": self.valid_from,
            "valid_until": self.valid_until,
            "schema_contract": self.schema_contract,
        }


@dataclass
class DataFlowGraph:
    """Registry of all declared data flow nodes and edges.

    The graph is the authoritative map of data movement. Any flow
    not registered here is treated as undeclared and will fail lineage validation.

    Fields:
        graph_id:   Unique identifier for this graph instance.
        nodes:      Map of node_id → DataFlowNode.
        edges:      Map of edge_id → DataFlowEdge.
        created_at: ISO8601 UTC timestamp.
    """
    graph_id: str = field(default_factory=lambda: f"graph_{uuid.uuid4().hex[:12]}")
    nodes: Dict[str, DataFlowNode] = field(default_factory=dict)
    edges: Dict[str, DataFlowEdge] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def register_node(self, node: DataFlowNode) -> None:
        """Register a node. Idempotent — same node_id overwrites."""
        self.nodes[node.node_id] = node

    def register_edge(self, edge: DataFlowEdge) -> None:
        """Register a flow edge. Idempotent — same edge_id overwrites."""
        self.edges[edge.edge_id] = edge

    def get_node(self, node_id: str) -> Optional[DataFlowNode]:
        return self.nodes.get(node_id)

    def get_edge(self, edge_id: str) -> Optional[DataFlowEdge]:
        return self.edges.get(edge_id)

    def edges_from(self, source_node_id: str) -> List[DataFlowEdge]:
        """Return all declared edges originating from source_node_id."""
        return [e for e in self.edges.values() if e.source_node_id == source_node_id]

    def edges_to(self, target_node_id: str) -> List[DataFlowEdge]:
        """Return all declared edges targeting target_node_id."""
        return [e for e in self.edges.values() if e.target_node_id == target_node_id]

    def to_dict(self) -> dict:
        return {
            "graph_id": self.graph_id,
            "created_at": self.created_at,
            "nodes": {nid: n.to_dict() for nid, n in self.nodes.items()},
            "edges": {eid: e.to_dict() for eid, e in self.edges.items()},
        }


# ---------------------------------------------------------------------------
# Cross-border transfer
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CrossBorderTransfer:
    """A declared cross-border data movement requiring sovereignty validation.

    Fields:
        transfer_id:        Unique identifier.
        edge_id:            The DataFlowEdge this transfer corresponds to.
        origin_jurisdiction:    Source jurisdiction.
        destination_jurisdiction: Target jurisdiction.
        data_classification: Classification of data being transferred.
        regulatory_basis:   Legal basis for transfer (e.g. "SCCs", "adequacy_decision", "consent").
        initiated_at:       ISO8601 UTC timestamp.
        validation_status:  Outcome of sovereignty rule evaluation.
        validated_by:       Rule or actor that validated this transfer.
        blocking_reason:    Populated if validation_status is BLOCKED or PROHIBITED.
    """
    transfer_id: str
    edge_id: str
    origin_jurisdiction: str
    destination_jurisdiction: str
    data_classification: str
    regulatory_basis: Optional[str]
    initiated_at: str
    validation_status: TransferValidationStatus
    validated_by: str
    blocking_reason: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "transfer_id": self.transfer_id,
            "edge_id": self.edge_id,
            "origin_jurisdiction": self.origin_jurisdiction,
            "destination_jurisdiction": self.destination_jurisdiction,
            "data_classification": self.data_classification,
            "regulatory_basis": self.regulatory_basis,
            "initiated_at": self.initiated_at,
            "validation_status": self.validation_status.value,
            "validated_by": self.validated_by,
            "blocking_reason": self.blocking_reason,
        }


# ---------------------------------------------------------------------------
# Sovereignty violation
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SovereigntyViolation:
    """A sovereignty violation detected during lineage validation.

    Fields:
        violation_id:           Unique identifier.
        transfer_id:            Cross-border transfer that triggered the violation.
        edge_id:                Associated flow edge.
        origin_jurisdiction:    Source jurisdiction.
        destination_jurisdiction: Target jurisdiction.
        data_classification:    Classification of violating data.
        reason:                 Human-readable violation reason.
        detected_at:            ISO8601 UTC timestamp.
        rule_id:                The sovereignty rule that was violated.
    """
    violation_id: str
    transfer_id: str
    edge_id: str
    origin_jurisdiction: str
    destination_jurisdiction: str
    data_classification: str
    reason: str
    detected_at: str
    rule_id: str

    def to_dict(self) -> dict:
        return {
            "violation_id": self.violation_id,
            "transfer_id": self.transfer_id,
            "edge_id": self.edge_id,
            "origin_jurisdiction": self.origin_jurisdiction,
            "destination_jurisdiction": self.destination_jurisdiction,
            "data_classification": self.data_classification,
            "reason": self.reason,
            "detected_at": self.detected_at,
            "rule_id": self.rule_id,
        }


# ---------------------------------------------------------------------------
# Lineage validation result
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LineageValidationResult:
    """The outcome of a lineage validation pass over a data flow or edge.

    Fields:
        result_id:          Unique identifier.
        edge_id:            The edge validated (or None for graph-level results).
        valid:              True only if ALL checks passed.
        failure_reason:     Populated if valid is False.
        violations:         List of SovereigntyViolation records if applicable.
        checked_at:         ISO8601 UTC timestamp.
        detail:             Optional human-readable detail.
    """
    result_id: str
    valid: bool
    checked_at: str
    edge_id: Optional[str] = None
    failure_reason: Optional[LineageFailureReason] = None
    violations: List[SovereigntyViolation] = field(default_factory=list)
    detail: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "result_id": self.result_id,
            "edge_id": self.edge_id,
            "valid": self.valid,
            "failure_reason": self.failure_reason.value if self.failure_reason else None,
            "violations": [v.to_dict() for v in self.violations],
            "checked_at": self.checked_at,
            "detail": self.detail,
        }
