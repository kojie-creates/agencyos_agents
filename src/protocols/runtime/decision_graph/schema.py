"""
Decision Continuity Graph — node/edge schema — WQ-264.

Design authority: team/handoff_packets/2026-04-12_wq264_decision_continuity_graph.md

Graph model
-----------
Nodes represent discrete lifecycle artifacts. Edges are directed and typed,
flowing strictly from earlier to later in the decision lifecycle:

    policy_version
        └──[policy_governs_rule]──> rule_version
               └──[rule_evaluated_in]──> trace_event
                        └──[trace_produced_decision]──> decision
                                  └──[decision_included_in]──> report

Every node carries a globally unique `node_id` that doubles as the lookup key
in a DecisionChain. The `decision_id` is the stable external identifier for
the full chain and is assigned at trace-record time by DecisionGraphBuilder.

Node ID conventions (enforced by builder, not schema):
    policy_version  — "policy:{policy_id}:{version}"
    rule_version    — "rule:{rule_id}:{version}"
    trace_event     — "trace:{trace_id}:{sequence}"
    decision        — "decision:{decision_id}"
    report          — "report:{report_id}"

Edge ID convention:
    "{source_node_id}→{target_node_id}"

rule_version_id format on CausalTraceRecord: "{rule_id}:{version}"
(matches existing runtime/replay/engine.py convention — do not change).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


# ---------------------------------------------------------------------------
# Node types
# ---------------------------------------------------------------------------

class NodeKind(str, Enum):
    POLICY_VERSION = "policy_version"
    RULE_VERSION   = "rule_version"
    TRACE_EVENT    = "trace_event"
    DECISION       = "decision"
    REPORT         = "report"


class EdgeKind(str, Enum):
    POLICY_GOVERNS_RULE      = "policy_governs_rule"
    RULE_EVALUATED_IN        = "rule_evaluated_in"
    TRACE_PRODUCED_DECISION  = "trace_produced_decision"
    DECISION_INCLUDED_IN     = "decision_included_in"


# ---------------------------------------------------------------------------
# Node definitions
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PolicyVersionNode:
    """
    A specific version of a governance policy.

    Fields
    ------
    node_id:      "policy:{policy_id}:{version}"
    policy_id:    stable policy identifier
    version:      semver or monotonic string
    activated_at: ISO 8601 UTC — when this version became active
    metadata:     arbitrary extra fields (title, author, etc.)
    """
    node_id: str
    kind: NodeKind = field(default=NodeKind.POLICY_VERSION, init=False)
    policy_id: str = ""
    version: str = ""
    activated_at: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RuleVersionNode:
    """
    A specific version of a governance rule, as stored in RuleVersionStore.

    Fields
    ------
    node_id:         "rule:{rule_id}:{version}"
    rule_id:         stable rule identifier
    version:         semver string
    lifecycle_state: value from RuleLifecycleState enum (string projection)
    timestamp:       ISO 8601 UTC — entry creation timestamp
    author:          actor who authored this version (optional)
    approver:        actor who approved this version (optional)
    """
    node_id: str
    kind: NodeKind = field(default=NodeKind.RULE_VERSION, init=False)
    rule_id: str = ""
    version: str = ""
    lifecycle_state: str = ""
    timestamp: str = ""
    author: Optional[str] = None
    approver: Optional[str] = None


@dataclass(frozen=True)
class TraceEventNode:
    """
    A single CausalTraceRecord projected as a graph node.

    Fields
    ------
    node_id:         "trace:{trace_id}:{sequence}"
    trace_id:        matches CausalTraceRecord.trace_id
    sequence:        monotonic within turn (1-indexed)
    turn_number:     turn this trace belongs to
    event_type:      from EVENT_TYPES in causal_trace.py
    actor:           component that produced the transition
    verdict:         pass | block | error | degrade
    cause:           failure cause label, null when verdict=pass
    rule_version_id: "{rule_id}:{version}" or None
    timestamp:       ISO 8601 UTC
    """
    node_id: str
    kind: NodeKind = field(default=NodeKind.TRACE_EVENT, init=False)
    trace_id: str = ""
    sequence: int = 0
    turn_number: int = 0
    event_type: str = ""
    actor: str = ""
    verdict: str = ""
    cause: Optional[str] = None
    rule_version_id: Optional[str] = None
    timestamp: str = ""


@dataclass(frozen=True)
class DecisionNode:
    """
    The final outcome of a governance decision turn.

    Fields
    ------
    node_id:     "decision:{decision_id}"
    decision_id: globally unique identifier (UUID assigned by builder)
    trace_id:    the authoritative trace_id this decision was derived from
    turn_number: execution turn
    outcome:     final verdict (pass | block | error | degrade)
    decided_at:  ISO 8601 UTC
    summary:     human-readable outcome summary (optional)
    """
    node_id: str
    kind: NodeKind = field(default=NodeKind.DECISION, init=False)
    decision_id: str = ""
    trace_id: str = ""
    turn_number: int = 0
    outcome: str = ""
    decided_at: str = ""
    summary: Optional[str] = None


@dataclass(frozen=True)
class ReportNode:
    """
    A compliance or audit report that includes this decision.

    Fields
    ------
    node_id:     "report:{report_id}"
    report_id:   stable report identifier
    report_type: e.g. "compliance", "audit_bundle", "sla_metrics"
    generated_at: ISO 8601 UTC
    framework:   regulatory framework label (optional, e.g. "eu_ai_act")
    """
    node_id: str
    kind: NodeKind = field(default=NodeKind.REPORT, init=False)
    report_id: str = ""
    report_type: str = ""
    generated_at: str = ""
    framework: Optional[str] = None


# ---------------------------------------------------------------------------
# Edge definition
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DecisionEdge:
    """
    Directed edge between two nodes in the decision chain.

    Fields
    ------
    edge_id:     "{source_node_id}→{target_node_id}"
    kind:        EdgeKind
    source_id:   node_id of the source node
    target_id:   node_id of the target node
    metadata:    arbitrary extra fields (timestamps, confidence, etc.)
    """
    edge_id: str
    kind: EdgeKind
    source_id: str
    target_id: str
    metadata: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# DecisionChain — the envelope returned by query
# ---------------------------------------------------------------------------

# Union of all node types — used in type annotations only.
AnyNode = PolicyVersionNode | RuleVersionNode | TraceEventNode | DecisionNode | ReportNode


@dataclass
class DecisionChain:
    """
    Full lifecycle chain for a single decision_id.

    Returned by DecisionGraphQuery.full_chain(decision_id).

    Fields
    ------
    decision_id: the queried identifier
    nodes:       dict of node_id → AnyNode, all nodes reachable in the chain
    edges:       list of all edges, ordered source→target
    root_node_id: node_id of the PolicyVersionNode (chain entry point)
    decision_node_id: node_id of the DecisionNode (chain exit point before report)

    An auditor reconstructs the full lifecycle by walking:
        nodes[root_node_id]
            → follow edges of kind POLICY_GOVERNS_RULE
            → RuleVersionNode(s)
            → edges RULE_EVALUATED_IN
            → TraceEventNode(s)
            → edge TRACE_PRODUCED_DECISION
            → DecisionNode
            → edges DECISION_INCLUDED_IN (if any)
            → ReportNode(s)
    """
    decision_id: str
    nodes: dict[str, AnyNode] = field(default_factory=dict)
    edges: list[DecisionEdge] = field(default_factory=list)
    root_node_id: Optional[str] = None
    decision_node_id: Optional[str] = None
