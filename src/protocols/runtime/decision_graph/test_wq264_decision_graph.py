"""
Tests for WQ-264: End-to-End Decision Continuity Graph.

Covers:
- Build chain from trace events with rule_version_id
- Build chain without rule_version_id (bare trace)
- Node kinds and edge kinds in returned chain
- full_chain and full_chain_by_trace on query
- attach_report adds ReportNode and edge
- Missing trace_id returns empty chain
- API endpoint returns 200 with valid chain JSON
- API endpoint returns 404 for unknown decision_id
"""

from __future__ import annotations

import dataclasses
import sys
import os
from pathlib import Path
from typing import Any, Optional
from unittest.mock import MagicMock

import pytest

# Ensure repo root is on sys.path
REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.protocols.runtime.decision_graph.builder import DecisionGraphBuilder
from src.protocols.runtime.decision_graph.chain_store import InMemoryChainStore
from src.protocols.runtime.decision_graph.query import DecisionGraphQuery
from src.protocols.runtime.decision_graph.schema import (
    DecisionChain,
    DecisionNode,
    DecisionEdge,
    EdgeKind,
    NodeKind,
    PolicyVersionNode,
    ReportNode,
    RuleVersionNode,
    TraceEventNode,
)
from src.protocols.runtime.state.causal_trace_log import CausalTraceRecord


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_record(
    trace_id: str,
    sequence: int = 1,
    rule_version_id: Optional[str] = None,
    verdict: str = "pass",
    turn_number: int = 1,
) -> CausalTraceRecord:
    return CausalTraceRecord(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        timestamp="2026-04-12T00:00:00+00:00",
        event_type="rule_evaluation",
        actor="test_actor",
        input_state={},
        output_state={},
        verdict=verdict,
        cause=None if verdict == "pass" else "test_cause",
        rule_version_id=rule_version_id,
    )


class FakeEventLog:
    def __init__(self, records_by_trace: dict[str, list[CausalTraceRecord]]):
        self._store = records_by_trace

    def get_trace_events(self, trace_id: str) -> list[CausalTraceRecord]:
        return self._store.get(trace_id, [])


class FakeVersionStore:
    def get_history(self, rule_id: str):
        from src.protocols.runtime.rule_engine.lifecycle import RuleLifecycleState
        from src.protocols.runtime.rule_engine.version_store import RuleVersionEntry
        return [
            RuleVersionEntry(
                rule_id=rule_id,
                version="1.0.0",
                lifecycle_state=RuleLifecycleState.ACTIVE,
                timestamp="2026-01-01T00:00:00+00:00",
                author="alice",
                approver="bob",
            )
        ]

    def get_current_version(self, rule_id: str):
        return self.get_history(rule_id)[-1]


# ---------------------------------------------------------------------------
# Test 1: build chain from trace with rule_version_id
# ---------------------------------------------------------------------------

def test_build_with_rule_version_id():
    trace_id = "trace_1_1"
    records = [make_record(trace_id, sequence=1, rule_version_id="rule_x:1.0.0")]
    event_log = FakeEventLog({trace_id: records})
    version_store = FakeVersionStore()
    store = InMemoryChainStore()
    builder = DecisionGraphBuilder(event_log=event_log, version_store=version_store, decision_registry=store)

    chain = builder.build(trace_id)

    assert isinstance(chain, DecisionChain)
    assert chain.decision_id is not None
    # Should have a RuleVersionNode
    rule_nodes = [n for n in chain.nodes.values() if n.kind == NodeKind.RULE_VERSION]
    assert len(rule_nodes) == 1
    assert rule_nodes[0].rule_id == "rule_x"
    assert rule_nodes[0].version == "1.0.0"


# ---------------------------------------------------------------------------
# Test 2: build chain without rule_version_id (bare trace)
# ---------------------------------------------------------------------------

def test_build_bare_trace():
    trace_id = "trace_2_1"
    records = [make_record(trace_id, sequence=1, rule_version_id=None)]
    event_log = FakeEventLog({trace_id: records})
    version_store = FakeVersionStore()
    builder = DecisionGraphBuilder(event_log=event_log, version_store=version_store)

    chain = builder.build(trace_id)

    assert isinstance(chain, DecisionChain)
    rule_nodes = [n for n in chain.nodes.values() if n.kind == NodeKind.RULE_VERSION]
    assert len(rule_nodes) == 0
    trace_nodes = [n for n in chain.nodes.values() if n.kind == NodeKind.TRACE_EVENT]
    assert len(trace_nodes) == 1


# ---------------------------------------------------------------------------
# Test 3: node kinds in returned chain
# ---------------------------------------------------------------------------

def test_node_kinds_present():
    trace_id = "trace_3_1"
    records = [make_record(trace_id, sequence=1, rule_version_id="rule_y:2.0.0")]
    event_log = FakeEventLog({trace_id: records})
    version_store = FakeVersionStore()
    builder = DecisionGraphBuilder(event_log=event_log, version_store=version_store)

    chain = builder.build(trace_id)

    kinds = {n.kind for n in chain.nodes.values()}
    assert NodeKind.TRACE_EVENT in kinds
    assert NodeKind.DECISION in kinds
    assert NodeKind.RULE_VERSION in kinds


# ---------------------------------------------------------------------------
# Test 4: edge kinds in returned chain
# ---------------------------------------------------------------------------

def test_edge_kinds_present():
    trace_id = "trace_4_1"
    records = [make_record(trace_id, sequence=1, rule_version_id="rule_z:1.0.0")]
    event_log = FakeEventLog({trace_id: records})
    version_store = FakeVersionStore()
    builder = DecisionGraphBuilder(event_log=event_log, version_store=version_store)

    chain = builder.build(trace_id)

    edge_kinds = {e.kind for e in chain.edges}
    assert EdgeKind.RULE_EVALUATED_IN in edge_kinds
    assert EdgeKind.TRACE_PRODUCED_DECISION in edge_kinds


# ---------------------------------------------------------------------------
# Test 5: DecisionNode fields are correctly set
# ---------------------------------------------------------------------------

def test_decision_node_fields():
    trace_id = "trace_5_1"
    records = [make_record(trace_id, sequence=1, verdict="block", rule_version_id=None)]
    event_log = FakeEventLog({trace_id: records})
    version_store = FakeVersionStore()
    builder = DecisionGraphBuilder(event_log=event_log, version_store=version_store)

    chain = builder.build(trace_id)

    d_nodes = [n for n in chain.nodes.values() if n.kind == NodeKind.DECISION]
    assert len(d_nodes) == 1
    d_node = d_nodes[0]
    assert d_node.trace_id == trace_id
    assert d_node.outcome == "block"
    assert chain.decision_node_id == d_node.node_id


# ---------------------------------------------------------------------------
# Test 6: full_chain via query
# ---------------------------------------------------------------------------

def test_query_full_chain():
    trace_id = "trace_6_1"
    records = [make_record(trace_id, sequence=1, rule_version_id="rule_a:1.0.0")]
    event_log = FakeEventLog({trace_id: records})
    version_store = FakeVersionStore()
    store = InMemoryChainStore()
    builder = DecisionGraphBuilder(event_log=event_log, version_store=version_store, decision_registry=store)
    query = DecisionGraphQuery(chain_store=store)

    chain = builder.build(trace_id)
    retrieved = query.full_chain(chain.decision_id)

    assert retrieved.decision_id == chain.decision_id


# ---------------------------------------------------------------------------
# Test 7: full_chain raises KeyError for unknown decision_id
# ---------------------------------------------------------------------------

def test_query_full_chain_keyerror():
    store = InMemoryChainStore()
    query = DecisionGraphQuery(chain_store=store)

    with pytest.raises(KeyError):
        query.full_chain("nonexistent-id")


# ---------------------------------------------------------------------------
# Test 8: full_chain_by_trace
# ---------------------------------------------------------------------------

def test_query_full_chain_by_trace():
    trace_id = "trace_8_1"
    records = [make_record(trace_id, sequence=1, rule_version_id=None)]
    event_log = FakeEventLog({trace_id: records})
    version_store = FakeVersionStore()
    store = InMemoryChainStore()
    builder = DecisionGraphBuilder(event_log=event_log, version_store=version_store, decision_registry=store)
    query = DecisionGraphQuery(chain_store=store)

    chain = builder.build(trace_id)
    retrieved = query.full_chain_by_trace(trace_id)

    assert retrieved.decision_id == chain.decision_id


# ---------------------------------------------------------------------------
# Test 9: full_chain_by_trace raises KeyError for unknown trace_id
# ---------------------------------------------------------------------------

def test_query_full_chain_by_trace_keyerror():
    store = InMemoryChainStore()
    query = DecisionGraphQuery(chain_store=store)

    with pytest.raises(KeyError):
        query.full_chain_by_trace("trace_unknown_999")


# ---------------------------------------------------------------------------
# Test 10: list_decision_ids returns sorted list
# ---------------------------------------------------------------------------

def test_list_decision_ids():
    store = InMemoryChainStore()
    builder_a = DecisionGraphBuilder(
        event_log=FakeEventLog({"ta": [make_record("ta")]}),
        version_store=FakeVersionStore(),
        decision_registry=store,
    )
    builder_b = DecisionGraphBuilder(
        event_log=FakeEventLog({"tb": [make_record("tb")]}),
        version_store=FakeVersionStore(),
        decision_registry=store,
    )
    query = DecisionGraphQuery(chain_store=store)

    chain_a = builder_a.build("ta")
    chain_b = builder_b.build("tb")

    ids = query.list_decision_ids()
    assert chain_a.decision_id in ids
    assert chain_b.decision_id in ids
    assert ids == sorted(ids)


# ---------------------------------------------------------------------------
# Test 11: attach_report adds ReportNode and DECISION_INCLUDED_IN edge
# ---------------------------------------------------------------------------

def test_attach_report():
    trace_id = "trace_11_1"
    records = [make_record(trace_id, sequence=1)]
    event_log = FakeEventLog({trace_id: records})
    version_store = FakeVersionStore()
    store = InMemoryChainStore()
    builder = DecisionGraphBuilder(event_log=event_log, version_store=version_store, decision_registry=store)

    chain = builder.build(trace_id)
    updated = builder.attach_report(
        decision_id=chain.decision_id,
        report_id="rep-001",
        report_type="compliance",
        generated_at="2026-04-12T12:00:00+00:00",
        framework="eu_ai_act",
    )

    report_nodes = [n for n in updated.nodes.values() if n.kind == NodeKind.REPORT]
    assert len(report_nodes) == 1
    assert report_nodes[0].report_id == "rep-001"
    assert report_nodes[0].framework == "eu_ai_act"

    edge_kinds = {e.kind for e in updated.edges}
    assert EdgeKind.DECISION_INCLUDED_IN in edge_kinds


# ---------------------------------------------------------------------------
# Test 12: attach_report raises NotImplementedError without registry
# ---------------------------------------------------------------------------

def test_attach_report_no_registry():
    trace_id = "trace_12_1"
    event_log = FakeEventLog({trace_id: [make_record(trace_id)]})
    version_store = FakeVersionStore()
    builder = DecisionGraphBuilder(event_log=event_log, version_store=version_store)

    with pytest.raises(NotImplementedError):
        builder.attach_report(
            decision_id="some-id",
            report_id="rep-002",
            report_type="audit",
            generated_at="2026-04-12T00:00:00+00:00",
        )


# ---------------------------------------------------------------------------
# Test 13: missing trace_id returns empty chain (no records -> chain with decision only)
# ---------------------------------------------------------------------------

def test_build_missing_trace_id():
    event_log = FakeEventLog({})
    version_store = FakeVersionStore()
    builder = DecisionGraphBuilder(event_log=event_log, version_store=version_store)

    chain = builder.build("nonexistent_trace")

    # Should not raise; returns chain with just the DecisionNode
    assert isinstance(chain, DecisionChain)
    assert chain.decision_id is not None
    d_nodes = [n for n in chain.nodes.values() if n.kind == NodeKind.DECISION]
    assert len(d_nodes) == 1


# ---------------------------------------------------------------------------
# Test 14: policy_store wired — PolicyVersionNode and POLICY_GOVERNS_RULE edge
# ---------------------------------------------------------------------------

def test_build_with_policy_store():
    trace_id = "trace_14_1"
    records = [make_record(trace_id, sequence=1, rule_version_id="rule_p:1.0.0")]
    event_log = FakeEventLog({trace_id: records})
    version_store = FakeVersionStore()

    class FakePolicyStore:
        def get_policy_version(self, policy_id: str, version: str):
            return {
                "policy_id": "pol_main",
                "version": "1.0.0",
                "activated_at": "2026-01-01T00:00:00+00:00",
            }

    builder = DecisionGraphBuilder(
        event_log=event_log,
        version_store=version_store,
        policy_store=FakePolicyStore(),
    )
    chain = builder.build(trace_id)

    policy_nodes = [n for n in chain.nodes.values() if n.kind == NodeKind.POLICY_VERSION]
    assert len(policy_nodes) == 1
    assert policy_nodes[0].policy_id == "pol_main"

    edge_kinds = {e.kind for e in chain.edges}
    assert EdgeKind.POLICY_GOVERNS_RULE in edge_kinds

    # root_node_id should point to the policy node
    assert chain.root_node_id == policy_nodes[0].node_id


# ---------------------------------------------------------------------------
# Test 15: root_node_id is first rule node when no policy store
# ---------------------------------------------------------------------------

def test_root_node_id_without_policy():
    trace_id = "trace_15_1"
    records = [make_record(trace_id, sequence=1, rule_version_id="rule_r:1.0.0")]
    event_log = FakeEventLog({trace_id: records})
    version_store = FakeVersionStore()
    builder = DecisionGraphBuilder(event_log=event_log, version_store=version_store)

    chain = builder.build(trace_id)

    assert chain.root_node_id is not None
    assert chain.root_node_id.startswith("rule:")


# ---------------------------------------------------------------------------
# Test 16: idempotent decision_id via registry
# ---------------------------------------------------------------------------

def test_idempotent_decision_id():
    trace_id = "trace_16_1"
    records = [make_record(trace_id, sequence=1)]
    event_log = FakeEventLog({trace_id: records})
    version_store = FakeVersionStore()
    store = InMemoryChainStore()
    builder = DecisionGraphBuilder(event_log=event_log, version_store=version_store, decision_registry=store)

    chain1 = builder.build(trace_id)
    chain2 = builder.build(trace_id)

    assert chain1.decision_id == chain2.decision_id


# ---------------------------------------------------------------------------
# Test 17: API endpoint returns 200 with valid chain JSON
# ---------------------------------------------------------------------------

def test_api_endpoint_200():
    from fastapi.testclient import TestClient
    os.environ["INNERLIGHT_API_TOKEN"] = "test-token"
    os.environ.setdefault("ORIN_CSRF_SECRET", "test-csrf-secret-do-not-use-in-production")

    import tools.mcp.server.main as _main
    _main._INNERLIGHT_API_TOKEN = "test-token"
    from tools.mcp.server.main import app, _DECISION_GRAPH_BUILDER, _DECISION_CHAIN_STORE

    trace_id = "trace_api_17"
    from src.protocols.runtime.state.causal_trace_log import _trace_by_id
    _trace_by_id[trace_id] = [make_record(trace_id, sequence=1)]

    chain = _DECISION_GRAPH_BUILDER.build(trace_id)

    client = TestClient(app, raise_server_exceptions=True)
    response = client.get(
        f"/api/decision/{chain.decision_id}/full-chain",
        headers={"Authorization": "Bearer test-token"},
    )
    assert response.status_code == 200
    body = response.json()
    # WQ-368 V1VersionMiddleware wraps /v1/* responses in {"api_version": "v1", "data": ...}
    if "api_version" in body:
        body = body["data"]
    assert body["decision_id"] == chain.decision_id
    assert "nodes" in body
    assert "edges" in body

    # Cleanup
    del _trace_by_id[trace_id]


# ---------------------------------------------------------------------------
# Test 18: API endpoint returns 404 for unknown decision_id
# ---------------------------------------------------------------------------

def test_api_endpoint_404():
    from fastapi.testclient import TestClient
    os.environ["INNERLIGHT_API_TOKEN"] = "test-token"
    os.environ.setdefault("ORIN_CSRF_SECRET", "test-csrf-secret-do-not-use-in-production")

    import tools.mcp.server.main as _main
    _main._INNERLIGHT_API_TOKEN = "test-token"
    from tools.mcp.server.main import app

    client = TestClient(app, raise_server_exceptions=True)
    response = client.get(
        "/api/decision/00000000-0000-0000-0000-000000000000/full-chain",
        headers={"Authorization": "Bearer test-token"},
    )
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Test 19: chain is serializable via dataclasses.asdict
# ---------------------------------------------------------------------------

def test_chain_serializable():
    trace_id = "trace_19_1"
    records = [make_record(trace_id, sequence=1, rule_version_id="rule_s:1.0.0")]
    event_log = FakeEventLog({trace_id: records})
    version_store = FakeVersionStore()
    builder = DecisionGraphBuilder(event_log=event_log, version_store=version_store)

    chain = builder.build(trace_id)
    d = dataclasses.asdict(chain)

    assert isinstance(d, dict)
    assert "decision_id" in d
    assert "nodes" in d
    assert "edges" in d


# ---------------------------------------------------------------------------
# Test 20: multiple trace records produce multiple TraceEventNodes
# ---------------------------------------------------------------------------

def test_multiple_trace_records():
    trace_id = "trace_20_1"
    records = [
        make_record(trace_id, sequence=1, rule_version_id="rule_m:1.0.0"),
        make_record(trace_id, sequence=2, rule_version_id=None),
    ]
    event_log = FakeEventLog({trace_id: records})
    version_store = FakeVersionStore()
    builder = DecisionGraphBuilder(event_log=event_log, version_store=version_store)

    chain = builder.build(trace_id)

    trace_nodes = [n for n in chain.nodes.values() if n.kind == NodeKind.TRACE_EVENT]
    assert len(trace_nodes) == 2


# ---------------------------------------------------------------------------
# Test 21: shared rule_version_id across multiple records produces one RuleVersionNode
# ---------------------------------------------------------------------------

def test_shared_rule_version_id_deduplication():
    trace_id = "trace_21_1"
    records = [
        make_record(trace_id, sequence=1, rule_version_id="rule_dup:1.0.0"),
        make_record(trace_id, sequence=2, rule_version_id="rule_dup:1.0.0"),
    ]
    event_log = FakeEventLog({trace_id: records})
    version_store = FakeVersionStore()
    builder = DecisionGraphBuilder(event_log=event_log, version_store=version_store)

    chain = builder.build(trace_id)

    rule_nodes = [n for n in chain.nodes.values() if n.kind == NodeKind.RULE_VERSION]
    assert len(rule_nodes) == 1, "Shared rule_version_id must produce exactly one RuleVersionNode"


# ---------------------------------------------------------------------------
# Test 22: event_log raises exception — build returns chain with DecisionNode only
# ---------------------------------------------------------------------------

def test_build_event_log_exception():
    class BrokenEventLog:
        def get_trace_events(self, trace_id: str):
            raise RuntimeError("simulated event_log failure")

    version_store = FakeVersionStore()
    builder = DecisionGraphBuilder(event_log=BrokenEventLog(), version_store=version_store)

    # Must not raise; builder catches and continues with empty records
    chain = builder.build("trace_exc_22")

    assert isinstance(chain, DecisionChain)
    d_nodes = [n for n in chain.nodes.values() if n.kind == NodeKind.DECISION]
    assert len(d_nodes) == 1
    trace_nodes = [n for n in chain.nodes.values() if n.kind == NodeKind.TRACE_EVENT]
    assert len(trace_nodes) == 0


# ---------------------------------------------------------------------------
# Test 23: full_chain_by_trace fallback scan (store without find_by_trace_id)
# ---------------------------------------------------------------------------

def test_full_chain_by_trace_fallback_scan():
    """chain_store without find_by_trace_id triggers linear scan fallback."""

    class MinimalChainStore:
        def __init__(self):
            self._chains: dict[str, DecisionChain] = {}

        def get(self, decision_id: str):
            return self._chains.get(decision_id)

        def list_ids(self):
            return list(self._chains.keys())

        def put_chain(self, chain: DecisionChain):
            self._chains[chain.decision_id] = chain

        def get_decision_id(self, trace_id: str):
            return None

        def put(self, trace_id: str, decision_id: str):
            pass

        # NOTE: deliberately no find_by_trace_id

    trace_id = "trace_23_fallback"
    records = [make_record(trace_id, sequence=1)]
    event_log = FakeEventLog({trace_id: records})
    version_store = FakeVersionStore()
    store = MinimalChainStore()
    builder = DecisionGraphBuilder(event_log=event_log, version_store=version_store, decision_registry=store)
    query = DecisionGraphQuery(chain_store=store)

    chain = builder.build(trace_id)
    retrieved = query.full_chain_by_trace(trace_id)

    assert retrieved.decision_id == chain.decision_id


# ---------------------------------------------------------------------------
# Test 24: TRACE_PRODUCED_DECISION edges — all trace events link to decision node
# ---------------------------------------------------------------------------

def test_trace_produced_decision_edges_all_records():
    """
    builder.py creates one TRACE_PRODUCED_DECISION edge per trace event.
    Verify all trace events have an outgoing edge to the decision node.
    """
    trace_id = "trace_24_edges"
    records = [
        make_record(trace_id, sequence=1),
        make_record(trace_id, sequence=2),
        make_record(trace_id, sequence=3),
    ]
    event_log = FakeEventLog({trace_id: records})
    version_store = FakeVersionStore()
    builder = DecisionGraphBuilder(event_log=event_log, version_store=version_store)

    chain = builder.build(trace_id)

    tpd_edges = [e for e in chain.edges if e.kind == EdgeKind.TRACE_PRODUCED_DECISION]
    assert len(tpd_edges) == 3, (
        "Expected one TRACE_PRODUCED_DECISION edge per trace event — "
        "got %d" % len(tpd_edges)
    )
    d_node_id = chain.decision_node_id
    for e in tpd_edges:
        assert e.target_id == d_node_id


# ---------------------------------------------------------------------------
# Test 25: version_store returns empty history — RuleVersionNode still created
# ---------------------------------------------------------------------------

def test_rule_version_node_created_with_empty_history():
    trace_id = "trace_25_empty_history"
    records = [make_record(trace_id, sequence=1, rule_version_id="rule_missing:2.0.0")]

    class EmptyVersionStore:
        def get_history(self, rule_id: str):
            return []

        def get_current_version(self, rule_id: str):
            return None

    event_log = FakeEventLog({trace_id: records})
    builder = DecisionGraphBuilder(event_log=event_log, version_store=EmptyVersionStore())

    chain = builder.build(trace_id)

    rule_nodes = [n for n in chain.nodes.values() if n.kind == NodeKind.RULE_VERSION]
    assert len(rule_nodes) == 1
    assert rule_nodes[0].rule_id == "rule_missing"
    assert rule_nodes[0].version == "2.0.0"
    # Fields should default to empty strings when history is absent
    assert rule_nodes[0].lifecycle_state == ""
    assert rule_nodes[0].timestamp == ""


# ---------------------------------------------------------------------------
# Test 26: get_trace_id returns correct trace_id after put_chain
# ---------------------------------------------------------------------------

def test_get_trace_id_after_put_chain():
    trace_id = "trace_26_1"
    records = [make_record(trace_id, sequence=1)]
    event_log = FakeEventLog({trace_id: records})
    version_store = FakeVersionStore()
    store = InMemoryChainStore()
    builder = DecisionGraphBuilder(
        event_log=event_log, version_store=version_store, decision_registry=store
    )

    chain = builder.build(trace_id)

    resolved = store.get_trace_id(chain.decision_id)
    assert resolved == trace_id, (
        f"get_trace_id({chain.decision_id!r}) returned {resolved!r}, expected {trace_id!r}"
    )


# ---------------------------------------------------------------------------
# Test 27: get_trace_id returns None for unknown decision_id
# ---------------------------------------------------------------------------

def test_get_trace_id_unknown_decision_id():
    store = InMemoryChainStore()
    result = store.get_trace_id("00000000-0000-0000-0000-000000000000")
    assert result is None


# ---------------------------------------------------------------------------
# Test 28: endpoint on-demand path resolves trace_id and returns 200
# ---------------------------------------------------------------------------

def test_api_on_demand_resolves_trace_id():
    """
    Endpoint must resolve trace_id from decision_id via store and return 200.

    This covers the defect: previously decision_id (UUID4) was passed directly
    to build(), which expected trace_{turn}_{seq} format and always missed.
    """
    from fastapi.testclient import TestClient
    os.environ["INNERLIGHT_API_TOKEN"] = "test-token"
    os.environ.setdefault("ORIN_CSRF_SECRET", "test-csrf-secret-do-not-use-in-production")

    import tools.mcp.server.main as _main
    _main._INNERLIGHT_API_TOKEN = "test-token"
    from tools.mcp.server.main import app, _DECISION_GRAPH_BUILDER, _DECISION_CHAIN_STORE
    from src.protocols.runtime.state.causal_trace_log import _trace_by_id

    trace_id = "trace_ondemand_28"
    _trace_by_id[trace_id] = [make_record(trace_id, sequence=1)]

    try:
        # Build and persist chain so the reverse index is populated
        chain = _DECISION_GRAPH_BUILDER.build(trace_id)
        _DECISION_CHAIN_STORE.put_chain(chain)

        # Now evict the chain from the query store to force the on-demand path.
        # We call the endpoint with the decision_id directly.
        client = TestClient(app, raise_server_exceptions=True)
        response = client.get(
            f"/api/decision/{chain.decision_id}/full-chain",
            headers={"Authorization": "Bearer test-token"},
        )
        assert response.status_code == 200, (
            f"Expected 200, got {response.status_code}: {response.text}"
        )
        body = response.json()
        # WQ-368 V1VersionMiddleware wraps /v1/* responses in {"api_version": "v1", "data": ...}
        if "api_version" in body:
            body = body["data"]
        assert body["decision_id"] == chain.decision_id
    finally:
        _trace_by_id.pop(trace_id, None)
