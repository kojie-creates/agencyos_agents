"""
Decision Continuity Graph — DecisionGraphBuilder — WQ-264.

Assigns a global decision_id and assembles the node/edge graph from existing
runtime artifacts.

Design constraints
------------------
- Constructor injection only. No internal construction of heavy dependencies.
- The builder does NOT modify any existing runtime module.
- rule_version_id format: "{rule_id}:{version}" (per runtime/replay/engine.py).
- decision_id is a UUID4 string assigned once per unique (trace_id, outcome) pair.
- Idempotent: calling build() twice for the same trace produces the same decision_id
  if a persistence layer is wired; without it, a new UUID is generated each call.

Dependencies injected at construction time
------------------------------------------
event_log:
    Object with .get_trace_events(trace_id: str) -> list[CausalTraceRecord].

version_store:
    Object with .get_history(rule_id: str) -> list[RuleVersionEntry]
    and .get_current_version(rule_id: str) -> RuleVersionEntry | None.

policy_store (optional):
    Object with .get_policy_version(policy_id: str, version: str) -> dict | None.

decision_registry (optional):
    Object with .get(trace_id: str) -> str | None and .put(trace_id, decision_id).
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from src.protocols.runtime.decision_graph.schema import (
    DecisionChain,
    DecisionEdge,
    DecisionNode,
    EdgeKind,
    NodeKind,
    PolicyVersionNode,
    ReportNode,
    RuleVersionNode,
    TraceEventNode,
)

logger = logging.getLogger(__name__)


class DecisionGraphBuilder:
    """
    Assembles a DecisionChain from existing runtime artifacts.
    """

    def __init__(
        self,
        event_log: Any,
        version_store: Any,
        policy_store: Optional[Any] = None,
        decision_registry: Optional[Any] = None,
    ) -> None:
        self._event_log = event_log
        self._version_store = version_store
        self._policy_store = policy_store
        self._decision_registry = decision_registry

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def build(self, trace_id: str) -> DecisionChain:
        """
        Build and return a DecisionChain for the given trace_id.
        """
        # 1. Fetch trace events
        try:
            records = self._event_log.get_trace_events(trace_id)
        except Exception:
            logger.exception("Failed to fetch trace events for trace_id=%s", trace_id)
            records = []

        nodes: dict[str, Any] = {}
        edges: list[DecisionEdge] = []

        # 2. Assign or retrieve decision_id
        decision_id: Optional[str] = None
        if self._decision_registry is not None:
            try:
                # Prefer get_decision_id(trace_id) -> str | None if available;
                # fall back to get(trace_id) for generic registry adapters.
                if hasattr(self._decision_registry, "get_decision_id"):
                    decision_id = self._decision_registry.get_decision_id(trace_id)
                else:
                    decision_id = self._decision_registry.get(trace_id)
                # Ensure we got a string, not some other object
                if decision_id is not None and not isinstance(decision_id, str):
                    decision_id = None
            except Exception:
                logger.exception("decision_registry.get failed for trace_id=%s", trace_id)

        if decision_id is None:
            decision_id = str(uuid.uuid4())
            if self._decision_registry is not None:
                try:
                    self._decision_registry.put(trace_id, decision_id)
                except Exception:
                    logger.exception("decision_registry.put failed for trace_id=%s", trace_id)

        # 3. Build rule version nodes from records that carry rule_version_id
        # Maps rule_version_id -> RuleVersionNode for edge wiring
        rule_node_by_rvid: dict[str, RuleVersionNode] = {}

        for rec in records:
            if not rec.rule_version_id:
                continue
            rvid = rec.rule_version_id
            if rvid in rule_node_by_rvid:
                continue

            # Parse "{rule_id}:{version}"
            try:
                rule_id, version = rvid.split(":", 1)
            except Exception:
                logger.warning("Malformed rule_version_id=%r — skipping RuleVersionNode", rvid)
                continue

            node_id = f"rule:{rule_id}:{version}"
            lifecycle_state = ""
            timestamp = ""
            author = None
            approver = None

            try:
                history = self._version_store.get_history(rule_id)
                matched = [e for e in history if e.version == version]
                if matched:
                    entry = matched[-1]
                    lifecycle_state = str(entry.lifecycle_state.value) if hasattr(entry.lifecycle_state, "value") else str(entry.lifecycle_state)
                    timestamp = entry.timestamp
                    author = entry.author
                    approver = entry.approver
            except Exception:
                logger.exception("version_store lookup failed for rule_id=%s version=%s", rule_id, version)

            rule_node = RuleVersionNode(
                node_id=node_id,
                rule_id=rule_id,
                version=version,
                lifecycle_state=lifecycle_state,
                timestamp=timestamp,
                author=author,
                approver=approver,
            )
            nodes[node_id] = rule_node
            rule_node_by_rvid[rvid] = rule_node

        # 4. Policy store — create PolicyVersionNode and POLICY_GOVERNS_RULE edges
        first_policy_node_id: Optional[str] = None
        if self._policy_store is not None:
            for rule_node in list(rule_node_by_rvid.values()):
                try:
                    policy_data = self._policy_store.get_policy_version(rule_node.rule_id, rule_node.version)
                    if policy_data:
                        policy_id = policy_data.get("policy_id", "unknown")
                        p_version = policy_data.get("version", "unknown")
                        activated_at = policy_data.get("activated_at", "")
                        metadata = {k: v for k, v in policy_data.items() if k not in ("policy_id", "version", "activated_at")}
                        p_node_id = f"policy:{policy_id}:{p_version}"
                        if p_node_id not in nodes:
                            p_node = PolicyVersionNode(
                                node_id=p_node_id,
                                policy_id=policy_id,
                                version=p_version,
                                activated_at=activated_at,
                                metadata=metadata,
                            )
                            nodes[p_node_id] = p_node
                            if first_policy_node_id is None:
                                first_policy_node_id = p_node_id

                        # POLICY_GOVERNS_RULE edge
                        edge_id = f"{p_node_id}\u2192{rule_node.node_id}"
                        edges.append(DecisionEdge(
                            edge_id=edge_id,
                            kind=EdgeKind.POLICY_GOVERNS_RULE,
                            source_id=p_node_id,
                            target_id=rule_node.node_id,
                        ))
                except Exception:
                    logger.exception("policy_store lookup failed for rule_id=%s", rule_node.rule_id)

        # 5. Build TraceEventNode for each record
        trace_event_nodes: list[TraceEventNode] = []
        for i, rec in enumerate(records, start=1):
            te_node_id = f"trace:{rec.trace_id}:{rec.sequence}"
            te_node = TraceEventNode(
                node_id=te_node_id,
                trace_id=rec.trace_id,
                sequence=rec.sequence,
                turn_number=rec.turn_number,
                event_type=rec.event_type,
                actor=rec.actor,
                verdict=rec.verdict,
                cause=rec.cause,
                rule_version_id=rec.rule_version_id,
                timestamp=rec.timestamp,
            )
            nodes[te_node_id] = te_node
            trace_event_nodes.append(te_node)

        # 6. RULE_EVALUATED_IN edges: rule_node -> trace_event_node
        for te_node in trace_event_nodes:
            if te_node.rule_version_id and te_node.rule_version_id in rule_node_by_rvid:
                rule_node = rule_node_by_rvid[te_node.rule_version_id]
                edge_id = f"{rule_node.node_id}\u2192{te_node.node_id}"
                edges.append(DecisionEdge(
                    edge_id=edge_id,
                    kind=EdgeKind.RULE_EVALUATED_IN,
                    source_id=rule_node.node_id,
                    target_id=te_node.node_id,
                ))

        # 7. Determine final outcome from last trace event
        outcome = ""
        last_turn = 0
        if records:
            try:
                last_rec = max(records, key=lambda r: (r.turn_number, r.sequence))
                outcome = last_rec.verdict
                last_turn = last_rec.turn_number
            except Exception:
                pass

        decided_at = datetime.now(timezone.utc).isoformat()

        # 8. Build DecisionNode
        d_node_id = f"decision:{decision_id}"
        d_node = DecisionNode(
            node_id=d_node_id,
            decision_id=decision_id,
            trace_id=trace_id,
            turn_number=last_turn,
            outcome=outcome,
            decided_at=decided_at,
        )
        nodes[d_node_id] = d_node

        # 9. TRACE_PRODUCED_DECISION edges: last trace event -> decision
        # Use all trace event nodes (or just last one) -> decision
        for te_node in trace_event_nodes:
            edge_id = f"{te_node.node_id}\u2192{d_node_id}"
            edges.append(DecisionEdge(
                edge_id=edge_id,
                kind=EdgeKind.TRACE_PRODUCED_DECISION,
                source_id=te_node.node_id,
                target_id=d_node_id,
            ))

        # Determine root_node_id
        first_rule_node_id: Optional[str] = None
        if rule_node_by_rvid:
            first_rule_node_id = next(iter(rule_node_by_rvid.values())).node_id

        root_node_id = first_policy_node_id or first_rule_node_id

        chain = DecisionChain(
            decision_id=decision_id,
            nodes=nodes,
            edges=edges,
            root_node_id=root_node_id,
            decision_node_id=d_node_id,
        )

        # Store in registry if available
        if self._decision_registry is not None:
            try:
                self._decision_registry.put_chain(chain)
            except Exception:
                pass  # registry may not support put_chain

        return chain

    def attach_report(
        self,
        decision_id: str,
        report_id: str,
        report_type: str,
        generated_at: str,
        framework: Optional[str] = None,
    ) -> DecisionChain:
        """
        Attach a ReportNode to an existing DecisionChain and emit a
        DECISION_INCLUDED_IN edge.

        Requires decision_registry to be injected.

        Raises
        ------
        NotImplementedError:
            No decision_registry was injected.
        KeyError:
            decision_id not found in registry.
        """
        if self._decision_registry is None:
            raise NotImplementedError(
                "attach_report requires a decision_registry — none was injected"
            )

        chain: DecisionChain = self._decision_registry.get_chain(decision_id)
        if chain is None:
            raise KeyError(f"decision_id={decision_id!r} not found in registry")

        r_node_id = f"report:{report_id}"
        r_node = ReportNode(
            node_id=r_node_id,
            report_id=report_id,
            report_type=report_type,
            generated_at=generated_at,
            framework=framework,
        )

        d_node_id = f"decision:{decision_id}"
        edge_id = f"{d_node_id}\u2192{r_node_id}"
        edge = DecisionEdge(
            edge_id=edge_id,
            kind=EdgeKind.DECISION_INCLUDED_IN,
            source_id=d_node_id,
            target_id=r_node_id,
        )

        # DecisionChain.nodes is a dict — not frozen; mutate safely
        chain.nodes[r_node_id] = r_node
        chain.edges.append(edge)

        # Persist updated chain
        try:
            self._decision_registry.put_chain(chain)
        except Exception:
            logger.exception("Failed to persist updated chain after attach_report")

        return chain
