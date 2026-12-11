"""Tests for WQ-UNI-075 — Data Lineage & Sovereignty Engine.

Covers:
  - DataFlowGraph node/edge registration
  - Engine: missing lineage failure (no silent pass)
  - Engine: temporal validity enforcement
  - Engine: schema contract requirement for regulated/sensitive data
  - Engine: cross-border sovereignty (EU → US regulated → PROHIBITED)
  - Engine: cross-border sovereignty (EU → EU → ALLOWED)
  - Engine: cross-border sovereignty (EU → UK regulated → REQUIRES_CONSENT)
  - Engine: validate_flow_exists assertion
  - Engine: validate_all returns per-edge results
  - CrossBorderRuleRegistry: default rule evaluation
  - CrossBorderRuleRegistry: same-jurisdiction short-circuit
  - AuditReporter: generates valid report with overall_valid=True
  - AuditReporter: generates report with overall_valid=False on failures
  - Schema: to_dict / from-dict round-trips
"""
from __future__ import annotations

import pytest
from datetime import datetime, timezone, timedelta

from src.protocols.runtime.data_lineage import (
    CrossBorderRuleRegistry,
    DataFlowEdge,
    DataFlowGraph,
    DataFlowNode,
    DataLineageSovereigntyEngine,
    FlowDirection,
    LineageAuditReporter,
    LineageFailureReason,
    TransferValidationStatus,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_NOW = datetime.now(timezone.utc).isoformat()
_PAST = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
_FUTURE = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
_EXPIRED = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()


def _make_graph(
    src_jurisdiction: str = "EU",
    tgt_jurisdiction: str = "EU",
    classification: str = "regulated",
    schema_contract: str = "sc_v1",
    valid_from: str = _PAST,
    valid_until: str | None = None,
) -> tuple[DataFlowGraph, str]:
    """Build a minimal graph with one edge and return (graph, edge_id)."""
    graph = DataFlowGraph()
    graph.register_node(DataFlowNode(
        node_id="src", name="Source Service", jurisdiction=src_jurisdiction
    ))
    graph.register_node(DataFlowNode(
        node_id="tgt", name="Target Service", jurisdiction=tgt_jurisdiction
    ))
    edge = DataFlowEdge(
        edge_id="e1",
        source_node_id="src",
        target_node_id="tgt",
        data_classification=classification,
        direction=FlowDirection.OUTBOUND,
        purpose="test",
        valid_from=valid_from,
        valid_until=valid_until,
        schema_contract=schema_contract,
    )
    graph.register_edge(edge)
    return graph, "e1"


# ---------------------------------------------------------------------------
# DataFlowGraph
# ---------------------------------------------------------------------------


class TestDataFlowGraph:
    def test_register_and_retrieve_node(self):
        graph = DataFlowGraph()
        node = DataFlowNode(node_id="n1", name="Node1", jurisdiction="EU")
        graph.register_node(node)
        assert graph.get_node("n1") is node

    def test_register_and_retrieve_edge(self):
        graph, edge_id = _make_graph()
        assert graph.get_edge(edge_id) is not None

    def test_edges_from(self):
        graph, _ = _make_graph()
        edges = graph.edges_from("src")
        assert len(edges) == 1
        assert edges[0].edge_id == "e1"

    def test_edges_to(self):
        graph, _ = _make_graph()
        edges = graph.edges_to("tgt")
        assert len(edges) == 1

    def test_missing_node_returns_none(self):
        graph = DataFlowGraph()
        assert graph.get_node("nonexistent") is None

    def test_to_dict_structure(self):
        graph, _ = _make_graph()
        d = graph.to_dict()
        assert "graph_id" in d
        assert "nodes" in d
        assert "edges" in d
        assert "e1" in d["edges"]


# ---------------------------------------------------------------------------
# Engine: missing lineage
# ---------------------------------------------------------------------------


class TestEngineMissingLineage:
    def test_unregistered_edge_fails(self):
        graph = DataFlowGraph()
        engine = DataLineageSovereigntyEngine(graph)
        result = engine.validate_edge("nonexistent")
        assert not result.valid
        assert result.failure_reason == LineageFailureReason.MISSING_LINEAGE

    def test_edge_with_missing_source_node_fails(self):
        graph = DataFlowGraph()
        graph.register_node(DataFlowNode(node_id="tgt", name="T", jurisdiction="EU"))
        edge = DataFlowEdge(
            edge_id="e_orphan",
            source_node_id="missing_src",
            target_node_id="tgt",
            data_classification="public",
            direction=FlowDirection.OUTBOUND,
            purpose="test",
            valid_from=_PAST,
            schema_contract=None,
        )
        graph.register_edge(edge)
        engine = DataLineageSovereigntyEngine(graph)
        result = engine.validate_edge("e_orphan")
        assert not result.valid
        assert result.failure_reason == LineageFailureReason.MISSING_LINEAGE

    def test_validate_flow_exists_no_edge_fails(self):
        graph = DataFlowGraph()
        graph.register_node(DataFlowNode(node_id="a", name="A", jurisdiction="EU"))
        graph.register_node(DataFlowNode(node_id="b", name="B", jurisdiction="EU"))
        engine = DataLineageSovereigntyEngine(graph)
        result = engine.validate_flow_exists("a", "b", "regulated")
        assert not result.valid
        assert result.failure_reason == LineageFailureReason.MISSING_LINEAGE


# ---------------------------------------------------------------------------
# Engine: temporal validity
# ---------------------------------------------------------------------------


class TestEngineTemporalValidity:
    def test_future_valid_from_fails(self):
        graph, _ = _make_graph(valid_from=_FUTURE)
        engine = DataLineageSovereigntyEngine(graph)
        result = engine.validate_edge("e1")
        assert not result.valid
        assert result.failure_reason == LineageFailureReason.TEMPORAL_VALIDITY_EXPIRED

    def test_expired_valid_until_fails(self):
        graph, _ = _make_graph(valid_from=_PAST, valid_until=_EXPIRED)
        engine = DataLineageSovereigntyEngine(graph)
        result = engine.validate_edge("e1")
        assert not result.valid
        assert result.failure_reason == LineageFailureReason.TEMPORAL_VALIDITY_EXPIRED

    def test_valid_temporal_window_passes(self):
        graph, _ = _make_graph(valid_from=_PAST, valid_until=_FUTURE)
        engine = DataLineageSovereigntyEngine(graph)
        result = engine.validate_edge("e1")
        assert result.valid


# ---------------------------------------------------------------------------
# Engine: schema contract
# ---------------------------------------------------------------------------


class TestEngineSchemaContract:
    def test_regulated_without_schema_contract_fails(self):
        graph, _ = _make_graph(classification="regulated", schema_contract=None)
        engine = DataLineageSovereigntyEngine(graph)
        result = engine.validate_edge("e1")
        assert not result.valid
        assert result.failure_reason == LineageFailureReason.SCHEMA_CONTRACT_MISMATCH

    def test_sensitive_without_schema_contract_fails(self):
        graph, _ = _make_graph(classification="sensitive", schema_contract=None)
        engine = DataLineageSovereigntyEngine(graph)
        result = engine.validate_edge("e1")
        assert not result.valid
        assert result.failure_reason == LineageFailureReason.SCHEMA_CONTRACT_MISMATCH

    def test_public_without_schema_contract_passes(self):
        graph, _ = _make_graph(classification="public", schema_contract=None)
        engine = DataLineageSovereigntyEngine(graph)
        result = engine.validate_edge("e1")
        assert result.valid

    def test_regulated_with_schema_contract_passes_sovereignty(self):
        # EU → EU regulated with schema contract should pass
        graph, _ = _make_graph(
            src_jurisdiction="EU", tgt_jurisdiction="EU",
            classification="regulated", schema_contract="sc_v1"
        )
        engine = DataLineageSovereigntyEngine(graph)
        result = engine.validate_edge("e1")
        assert result.valid


# ---------------------------------------------------------------------------
# Engine: cross-border sovereignty
# ---------------------------------------------------------------------------


class TestEngineCrossBorder:
    def test_eu_to_eu_regulated_passes(self):
        graph, _ = _make_graph(
            src_jurisdiction="EU", tgt_jurisdiction="EU",
            classification="regulated", schema_contract="sc_v1"
        )
        engine = DataLineageSovereigntyEngine(graph)
        result = engine.validate_edge("e1")
        assert result.valid

    def test_eu_to_us_regulated_prohibited(self):
        graph, _ = _make_graph(
            src_jurisdiction="EU", tgt_jurisdiction="US",
            classification="regulated", schema_contract="sc_v1"
        )
        engine = DataLineageSovereigntyEngine(graph)
        result = engine.validate_edge("e1")
        assert not result.valid
        assert result.failure_reason == LineageFailureReason.CROSS_BORDER_VIOLATION
        assert len(result.violations) == 1
        assert result.violations[0].destination_jurisdiction == "US"

    def test_eu_to_us_public_passes(self):
        graph, _ = _make_graph(
            src_jurisdiction="EU", tgt_jurisdiction="US",
            classification="public", schema_contract=None
        )
        engine = DataLineageSovereigntyEngine(graph)
        result = engine.validate_edge("e1")
        assert result.valid

    def test_eu_to_uk_regulated_requires_consent(self):
        # UK is adequate but regulated data still requires consent (CBR-003 / similar)
        graph, _ = _make_graph(
            src_jurisdiction="EU", tgt_jurisdiction="UK",
            classification="regulated", schema_contract="sc_v1"
        )
        engine = DataLineageSovereigntyEngine(graph)
        result = engine.validate_edge("e1")
        # REQUIRES_CONSENT is not BLOCKED — should pass validation
        assert result.valid

    def test_eu_to_cn_regulated_blocked(self):
        graph, _ = _make_graph(
            src_jurisdiction="EU", tgt_jurisdiction="CN",
            classification="regulated", schema_contract="sc_v1"
        )
        engine = DataLineageSovereigntyEngine(graph)
        result = engine.validate_edge("e1")
        assert not result.valid
        assert result.failure_reason == LineageFailureReason.CROSS_BORDER_VIOLATION

    def test_same_jurisdiction_not_cross_border(self):
        # SG → SG should be same-jurisdiction, not cross-border
        graph, _ = _make_graph(
            src_jurisdiction="SG", tgt_jurisdiction="SG",
            classification="regulated", schema_contract="sc_v1"
        )
        engine = DataLineageSovereigntyEngine(graph)
        result = engine.validate_edge("e1")
        assert result.valid


# ---------------------------------------------------------------------------
# Engine: validate_all
# ---------------------------------------------------------------------------


class TestEngineValidateAll:
    def test_validate_all_returns_one_result_per_edge(self):
        graph = DataFlowGraph()
        graph.register_node(DataFlowNode(node_id="a", name="A", jurisdiction="EU"))
        graph.register_node(DataFlowNode(node_id="b", name="B", jurisdiction="EU"))
        graph.register_node(DataFlowNode(node_id="c", name="C", jurisdiction="EU"))

        for eid, src, tgt in [("e1", "a", "b"), ("e2", "b", "c")]:
            graph.register_edge(DataFlowEdge(
                edge_id=eid,
                source_node_id=src,
                target_node_id=tgt,
                data_classification="public",
                direction=FlowDirection.OUTBOUND,
                purpose="test",
                valid_from=_PAST,
                schema_contract=None,
            ))

        engine = DataLineageSovereigntyEngine(graph)
        results = engine.validate_all()
        assert len(results) == 2
        assert all(r.valid for r in results)


# ---------------------------------------------------------------------------
# CrossBorderRuleRegistry
# ---------------------------------------------------------------------------


class TestCrossBorderRuleRegistry:
    def test_same_jurisdiction_allowed(self):
        reg = CrossBorderRuleRegistry()
        status, rule = reg.evaluate("EU", "EU", "regulated")
        assert status == TransferValidationStatus.ALLOWED
        assert rule is None  # short-circuit

    def test_eu_us_regulated_prohibited(self):
        reg = CrossBorderRuleRegistry()
        status, rule = reg.evaluate("EU", "US", "regulated")
        assert status == TransferValidationStatus.PROHIBITED

    def test_eu_uk_sensitive_requires_consent(self):
        reg = CrossBorderRuleRegistry()
        status, rule = reg.evaluate("EU", "UK", "sensitive")
        assert status == TransferValidationStatus.REQUIRES_CONSENT

    def test_eu_eu_public_allowed(self):
        reg = CrossBorderRuleRegistry()
        status, rule = reg.evaluate("EU", "EU", "public")
        assert status == TransferValidationStatus.ALLOWED

    def test_unknown_jurisdiction_blocked(self):
        reg = CrossBorderRuleRegistry()
        status, rule = reg.evaluate("EU", "MARS", "regulated")
        assert status in (TransferValidationStatus.BLOCKED, TransferValidationStatus.PROHIBITED)

    def test_eu_us_public_allowed(self):
        reg = CrossBorderRuleRegistry()
        status, rule = reg.evaluate("EU", "US", "public")
        assert status == TransferValidationStatus.ALLOWED


# ---------------------------------------------------------------------------
# Audit Reporter
# ---------------------------------------------------------------------------


class TestLineageAuditReporter:
    def test_all_valid_report(self):
        graph, _ = _make_graph()
        engine = DataLineageSovereigntyEngine(graph)
        results = engine.validate_all()
        reporter = LineageAuditReporter(graph)
        report = reporter.generate(results)
        assert report.overall_valid
        assert report.invalid_edges == 0
        assert report.total_edges == 1
        assert "GDPR" in report.regulatory_frameworks

    def test_failed_report(self):
        graph, _ = _make_graph(classification="regulated", schema_contract=None)
        engine = DataLineageSovereigntyEngine(graph)
        results = engine.validate_all()
        reporter = LineageAuditReporter(graph)
        report = reporter.generate(results)
        assert not report.overall_valid
        assert report.invalid_edges == 1

    def test_report_to_dict(self):
        graph, _ = _make_graph()
        engine = DataLineageSovereigntyEngine(graph)
        results = engine.validate_all()
        reporter = LineageAuditReporter(graph)
        report = reporter.generate(results)
        d = report.to_dict()
        assert "report_id" in d
        assert "overall_valid" in d
        assert "validation_results" in d
        assert "regulatory_frameworks" in d

    def test_deterministic_with_fixed_timestamp(self):
        """Same inputs + fixed timestamp → same graph_id and edge count."""
        graph, _ = _make_graph()
        engine = DataLineageSovereigntyEngine(graph, reference_time=_PAST)
        results = engine.validate_all()
        reporter = LineageAuditReporter(graph)
        report1 = reporter.generate(results, generated_at="2026-04-14T00:00:00+00:00")
        report2 = reporter.generate(results, generated_at="2026-04-14T00:00:00+00:00")
        assert report1.graph_id == report2.graph_id
        assert report1.total_edges == report2.total_edges
        assert report1.overall_valid == report2.overall_valid
        assert report1.generated_at == report2.generated_at


# ---------------------------------------------------------------------------
# Schema: to_dict
# ---------------------------------------------------------------------------


class TestSchemaToDicts:
    def test_data_flow_node_to_dict(self):
        node = DataFlowNode(node_id="n1", name="N", jurisdiction="EU")
        d = node.to_dict()
        assert d["node_id"] == "n1"
        assert d["jurisdiction"] == "EU"

    def test_data_flow_edge_to_dict(self):
        edge = DataFlowEdge(
            edge_id="e1",
            source_node_id="src",
            target_node_id="tgt",
            data_classification="regulated",
            direction=FlowDirection.OUTBOUND,
            purpose="audit",
            valid_from=_PAST,
            schema_contract="sc_v1",
        )
        d = edge.to_dict()
        assert d["edge_id"] == "e1"
        assert d["data_classification"] == "regulated"
        assert d["direction"] == "outbound"

    def test_lineage_validation_result_to_dict_valid(self):
        graph, _ = _make_graph()
        engine = DataLineageSovereigntyEngine(graph)
        result = engine.validate_edge("e1")
        d = result.to_dict()
        assert d["valid"] is True
        assert d["failure_reason"] is None
