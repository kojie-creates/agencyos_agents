"""Tests for pilot evidence export — WQ-UNI-3514."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from src.protocols.runtime.discovery.pilot_export import (
    PilotExportBundle,
    PilotExportBuilder,
    PilotJSONExporter,
    PilotMarkdownExporter,
)
from src.protocols.runtime.discovery.preflight import PreflightReport, ProbeResult
from src.protocols.runtime.discovery.schema import (
    AgentRiskLevel,
    DiscoveredAgent,
    DiscoverySourceLabel,
    RiskClassification,
    ScanResult,
    ScanSummary,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_preflight():
    """PreflightReport with mixed positive and negative probes."""
    return PreflightReport(
        host_id="test-host",
        checked_at="2026-05-21T00:00:00Z",
        probes=(
            ProbeResult("windows_host", "ready", "OK", "2026-05-21T00:00:00Z"),
            ProbeResult("docker", "not_connected", "Docker not found", "2026-05-21T00:00:00Z"),
            ProbeResult("cloud_aws", "configured", "AWS env set", "2026-05-21T00:00:00Z"),
            ProbeResult("cloud_azure", "not_connected", "Azure CLI not found", "2026-05-21T00:00:00Z"),
            ProbeResult("ollama", "live_local", "Ollama reachable", "2026-05-21T00:00:00Z"),
            ProbeResult("lan_scope", "live_lan", "localhost reachable", "2026-05-21T00:00:00Z"),
            ProbeResult("local_process", "not_scanned", "No SDK processes", "2026-05-21T00:00:00Z"),
            ProbeResult("cloud_gcp", "not_connected", "gcloud not found", "2026-05-21T00:00:00Z"),
        ),
        overall_status="partial",
    )


@pytest.fixture
def sample_scan_result():
    """ScanResult with mixed source labels."""
    agents = [
        DiscoveredAgent(
            agent_id="agent-001",
            agent_name="GPT-4 Assistant",
            agent_type="llm",
            discovered_at="2026-05-21T00:00:00Z",
            source_provider="host_process",
            source_label=DiscoverySourceLabel.LIVE_LOCAL,
        ),
        DiscoveredAgent(
            agent_id="agent-002",
            agent_name="Demo Bot",
            agent_type="chatbot",
            discovered_at="2026-05-21T00:00:00Z",
            source_provider="host_process",
            source_label=DiscoverySourceLabel.DEMO,
        ),
        DiscoveredAgent(
            agent_id="agent-003",
            agent_name="Legacy Scanner",
            agent_type="scanner",
            discovered_at="2026-05-21T00:00:00Z",
            source_provider="host_process",
            source_label=DiscoverySourceLabel.HISTORICAL,
        ),
    ]
    return ScanResult(
        scan_id="scan-001",
        environment_id="env-001",
        scanned_at="2026-05-21T01:00:00Z",
        providers_used=("host_process",),
        discovered_agents=tuple(agents),
        risk_classifications=(
            RiskClassification(
                agent_id="agent-001",
                risk_level=AgentRiskLevel.HIGH,
                risk_score=0.75,
                risk_factors=("ungoverned", "high_privilege"),
                recommended_action="Register in Witness",
            ),
            RiskClassification(
                agent_id="agent-002",
                risk_level=AgentRiskLevel.LOW,
                risk_score=0.1,
                risk_factors=("demo",),
                recommended_action="No action needed",
            ),
        ),
        summary=ScanSummary(
            total_agents_found=3,
            critical_count=0,
            high_count=1,
            medium_count=0,
            low_count=2,
            already_registered_count=0,
            new_ungoverned_count=2,
        ),
    )


@pytest.fixture
def sample_scan_result_demo_only():
    """ScanResult where all agents are demo."""
    agents = [
        DiscoveredAgent(
            agent_id="agent-demo-001",
            agent_name="Demo Assistant",
            agent_type="llm",
            discovered_at="2026-05-21T00:00:00Z",
            source_provider="host_process",
            source_label=DiscoverySourceLabel.DEMO,
        ),
    ]
    return ScanResult(
        scan_id="scan-demo",
        environment_id="env-001",
        scanned_at="2026-05-21T01:00:00Z",
        providers_used=("host_process",),
        discovered_agents=tuple(agents),
        risk_classifications=(
            RiskClassification(
                agent_id="agent-demo-001",
                risk_level=AgentRiskLevel.LOW,
                risk_score=0.1,
                risk_factors=("demo",),
                recommended_action="N/A",
            ),
        ),
        summary=ScanSummary(
            total_agents_found=1,
            critical_count=0,
            high_count=0,
            medium_count=0,
            low_count=1,
            already_registered_count=0,
            new_ungoverned_count=1,
        ),
    )


@pytest.fixture
def builder():
    return PilotExportBuilder()


# ---------------------------------------------------------------------------
# PilotExportBundle tests
# ---------------------------------------------------------------------------

class TestPilotExportBundle:
    def test_to_dict_contains_all_sections(self, builder, sample_preflight, sample_scan_result):
        bundle = builder.build(preflight=sample_preflight, scan_result=sample_scan_result)
        d = bundle.to_dict()
        assert "export_id" in d
        assert "generated_at" in d
        assert "host_id" in d
        assert "mode" in d
        assert d["mode"] == "pilot_evidence_export"
        assert "preflight" in d
        assert "discovery_scan" in d
        assert "findings_summary" in d
        assert "limitations" in d
        assert "provenance" in d
        assert "content_hash" in d

    def test_verify_integrity_valid(self, builder, sample_preflight, sample_scan_result):
        bundle = builder.build(preflight=sample_preflight, scan_result=sample_scan_result)
        assert bundle.verify_integrity()

    def test_hash_is_set(self, builder, sample_preflight, sample_scan_result):
        """Hash is computed and non-empty."""
        b1 = builder.build(preflight=sample_preflight, scan_result=sample_scan_result)
        b2 = builder.build(preflight=sample_preflight, scan_result=sample_scan_result)
        assert len(b1.content_hash) == 64
        assert len(b2.content_hash) == 64
        # Hash includes unique-per-call UUID + timestamp, so they differ
        assert b1.content_hash != b2.content_hash

    def test_hash_differs_on_change(self, builder, sample_preflight, sample_scan_result):
        """Different inputs produce different hash."""
        b1 = builder.build(preflight=sample_preflight, scan_result=sample_scan_result)
        b2 = builder.build(preflight=sample_preflight, scan_result=None)
        assert b1.content_hash != b2.content_hash


# ---------------------------------------------------------------------------
# PilotExportBuilder tests
# ---------------------------------------------------------------------------

class TestPilotExportBuilder:
    def test_build_full_export(self, builder, sample_preflight, sample_scan_result):
        """Preflight + scan data produces complete bundle."""
        bundle = builder.build(preflight=sample_preflight, scan_result=sample_scan_result)
        assert bundle.preflight is not None
        assert bundle.discovery_scan is not None
        assert bundle.findings_summary["preflight_available"] is True
        assert bundle.findings_summary["scan_available"] is True
        assert bundle.findings_summary["total_agents_found"] == 3
        assert bundle.verify_integrity()

    def test_build_preflight_only(self, builder, sample_preflight):
        """Preflight without scan produces honest empty scan section."""
        bundle = builder.build(preflight=sample_preflight, scan_result=None)
        assert bundle.preflight is not None
        assert bundle.discovery_scan is None
        assert bundle.findings_summary["preflight_available"] is True
        assert bundle.findings_summary["scan_available"] is False
        assert bundle.findings_summary["empty_state_reason"] is not None
        assert bundle.verify_integrity()

    def test_build_scan_only(self, builder, sample_scan_result):
        """Scan without preflight produces honest empty preflight section."""
        bundle = builder.build(preflight=None, scan_result=sample_scan_result)
        assert bundle.preflight is None
        assert bundle.discovery_scan is not None
        assert bundle.findings_summary["preflight_available"] is False
        assert bundle.findings_summary["scan_available"] is True
        # limitations should flag missing preflight
        assert any(
            lim["source"] == "preflight" and lim["status"] == "not_scanned"
            for lim in bundle.limitations
        )
        assert bundle.verify_integrity()

    def test_build_no_data(self, builder):
        """Neither preflight nor scan produces full empty-state bundle."""
        bundle = builder.build(preflight=None, scan_result=None)
        assert bundle.preflight is None
        assert bundle.discovery_scan is None
        assert bundle.findings_summary["preflight_available"] is False
        assert bundle.findings_summary["scan_available"] is False
        assert bundle.findings_summary["total_agents_found"] == 0
        # Both missing should be in limitations
        sources = {lim["source"] for lim in bundle.limitations}
        assert "preflight" in sources
        assert "discovery_scan" in sources
        assert bundle.verify_integrity()

    def test_host_id_defaults(self, builder, sample_preflight):
        """host_id defaults to socket.gethostname()."""
        bundle = builder.build(preflight=sample_preflight)
        assert bundle.host_id is not None
        assert len(bundle.host_id) > 0

    def test_host_id_explicit(self, builder):
        """Explicit host_id is used when provided."""
        bundle = builder.build(preflight=None, host_id="custom-host-01")
        assert bundle.host_id == "custom-host-01"


# ---------------------------------------------------------------------------
# Limitations tests
# ---------------------------------------------------------------------------

class TestLimitations:
    def test_not_connected_probes_in_limitations(self, builder, sample_preflight):
        """not_connected probes appear as limitations."""
        bundle = builder.build(preflight=sample_preflight, scan_result=None)
        not_connected_lims = [
            lim for lim in bundle.limitations
            if lim["status"] == "not_connected"
        ]
        assert len(not_connected_lims) == 3  # docker, azure, gcp

    def test_not_authorized_probes(self, builder):
        """not_authorized probes appear as limitations."""
        pf = PreflightReport(
            host_id="test",
            checked_at="now",
            probes=(ProbeResult("docker", "not_authorized", "Permission denied", "now"),),
            overall_status="partial",
        )
        bundle = builder.build(preflight=pf)
        assert any(
            lim["status"] == "not_authorized" for lim in bundle.limitations
        )

    def test_not_scanned_probe_in_limitations(self, builder, sample_preflight):
        """not_scanned probe appears as limitation."""
        bundle = builder.build(preflight=sample_preflight, scan_result=None)
        not_scanned_lims = [
            lim for lim in bundle.limitations
            if lim["status"] == "not_scanned"
        ]
        assert len(not_scanned_lims) == 2  # local_process probe + scan not run

    def test_demo_agents_in_limitations(self, builder, sample_scan_result):
        """Agents with demo source label appear as limitations."""
        bundle = builder.build(scan_result=sample_scan_result)
        demo_lims = [
            lim for lim in bundle.limitations
            if lim.get("agent_name") == "Demo Bot"
        ]
        assert len(demo_lims) == 1
        assert demo_lims[0]["source_label"] == "demo"

    def test_historical_agents_in_limitations(self, builder, sample_scan_result):
        """Agents with historical source label appear as limitations."""
        bundle = builder.build(scan_result=sample_scan_result)
        hist_lims = [
            lim for lim in bundle.limitations
            if lim.get("agent_name") == "Legacy Scanner"
        ]
        assert len(hist_lims) == 1
        assert hist_lims[0]["source_label"] == "historical"

    def test_demo_only_scan_limitation(self, builder, sample_scan_result_demo_only):
        """All-demo scan produces explicit demo_only limitation."""
        bundle = builder.build(scan_result=sample_scan_result_demo_only)
        demo_only_lims = [
            lim for lim in bundle.limitations
            if lim.get("status") == "demo_or_historical_only"
        ]
        assert len(demo_only_lims) == 1
        assert "All discovered agents are demo or historical" in demo_only_lims[0]["detail"]

    def test_no_live_agents(self, builder):
        """Scan with no live agents produces demo/historical limitation."""
        agents = [
            DiscoveredAgent(
                agent_id="a1", agent_name="D1", agent_type="t",
                discovered_at="now", source_provider="p",
                source_label=DiscoverySourceLabel.DEMO,
            ),
            DiscoveredAgent(
                agent_id="a2", agent_name="H1", agent_type="t",
                discovered_at="now", source_provider="p",
                source_label=DiscoverySourceLabel.HISTORICAL,
            ),
        ]
        scan = ScanResult(
            scan_id="s", environment_id="e", scanned_at="now",
            providers_used=("p",), discovered_agents=tuple(agents),
            risk_classifications=(),
            summary=ScanSummary(2, 0, 0, 0, 2, 0, 2),
            )
        bundle = builder.build(scan_result=scan)
        assert any(
            lim.get("status") == "demo_or_historical_only"
            for lim in bundle.limitations
        )

    def test_live_agents_no_demo_limitation(self, builder):
        """Scan with both live and demo agents does NOT flag demo_only."""
        agents = [
            DiscoveredAgent(
                agent_id="a1", agent_name="Live", agent_type="t",
                discovered_at="now", source_provider="p",
                source_label=DiscoverySourceLabel.LIVE_LOCAL,
            ),
            DiscoveredAgent(
                agent_id="a2", agent_name="Demo", agent_type="t",
                discovered_at="now", source_provider="p",
                source_label=DiscoverySourceLabel.DEMO,
            ),
        ]
        scan = ScanResult(
            scan_id="s", environment_id="e", scanned_at="now",
            providers_used=("p",), discovered_agents=tuple(agents),
            risk_classifications=(),
            summary=ScanSummary(2, 0, 1, 0, 1, 0, 1),
            )
        bundle = builder.build(scan_result=scan)
        assert not any(
            lim.get("status") == "demo_or_historical_only"
            for lim in bundle.limitations
        )


# ---------------------------------------------------------------------------
# Provenance tests
# ---------------------------------------------------------------------------

class TestProvenance:
    def test_provenance_includes_observed_labels(self, builder, sample_scan_result):
        """Provenance lists all observed source labels."""
        bundle = builder.build(scan_result=sample_scan_result)
        labels = bundle.provenance["observed_labels"]
        assert "live_local" in labels
        assert "demo" in labels
        assert "historical" in labels

    def test_provenance_no_scan(self, builder):
        """Provenance without scan has empty observed_labels."""
        bundle = builder.build()
        assert bundle.provenance["observed_labels"] == []
        assert bundle.provenance["scan_source"] is None

    def test_provenance_includes_timestamps(self, builder, sample_preflight, sample_scan_result):
        """Provenance includes preflight and scan timestamps."""
        bundle = builder.build(preflight=sample_preflight, scan_result=sample_scan_result)
        assert bundle.provenance["preflight_source"]["checked_at"] == "2026-05-21T00:00:00Z"
        assert bundle.provenance["scan_source"]["scanned_at"] == "2026-05-21T01:00:00Z"


# ---------------------------------------------------------------------------
# No-fabrication tests
# ---------------------------------------------------------------------------

class TestNoFabrication:
    def test_no_fabrication_demo_only(self, builder, sample_scan_result_demo_only):
        """Export with demo-only data does not claim live production evidence."""
        bundle = builder.build(scan_result=sample_scan_result_demo_only)
        # Check that no live labels appear in observed_labels
        assert "live_local" not in bundle.provenance["observed_labels"]
        assert "live_lan" not in bundle.provenance["observed_labels"]
        assert "live_cloud" not in bundle.provenance["observed_labels"]
        # Findings should reflect the demo-only state
        lim_statuses = {lim.get("status") for lim in bundle.limitations}
        assert "demo_or_historical_only" in lim_statuses

    def test_no_fabrication_no_data(self, builder):
        """Export with no data does not fabricate findings."""
        bundle = builder.build()
        d = bundle.to_dict()
        assert d["findings_summary"]["total_agents_found"] == 0
        assert d["findings_summary"]["empty_state_reason"] is not None
        # No records fabricated
        assert d["discovery_scan"] is None

    def test_no_fabrication_not_scanned(self, builder, sample_preflight):
        """Export with only preflight does not claim scan results."""
        bundle = builder.build(preflight=sample_preflight)
        assert bundle.discovery_scan is None
        assert bundle.findings_summary["scan_available"] is False
        assert "empty_state_reason" in bundle.findings_summary


# ---------------------------------------------------------------------------
# Export format tests
# ---------------------------------------------------------------------------

class TestJSONExporter:
    def test_export_valid_json(self, builder, sample_preflight, sample_scan_result):
        """JSONExporter produces valid JSON with expected keys."""
        bundle = builder.build(preflight=sample_preflight, scan_result=sample_scan_result)
        exporter = PilotJSONExporter()
        result = exporter.export(bundle)
        data = json.loads(result)
        assert data["export_id"] == bundle.export_id
        assert data["mode"] == "pilot_evidence_export"
        assert data["preflight"] is not None
        assert data["discovery_scan"] is not None
        assert "limitations" in data

    def test_export_empty_bundle(self, builder):
        """JSONExporter handles empty bundle."""
        bundle = builder.build()
        exporter = PilotJSONExporter()
        result = exporter.export(bundle)
        data = json.loads(result)
        assert data["preflight"] is None
        assert data["discovery_scan"] is None

    def test_export_pretty_printed(self, builder, sample_preflight):
        """JSON is pretty-printed with indentation."""
        bundle = builder.build(preflight=sample_preflight)
        exporter = PilotJSONExporter(indent=2)
        result = exporter.export(bundle)
        assert "  " in result
        lines = result.split("\n")
        assert len(lines) > 5


class TestMarkdownExporter:
    def test_export_includes_sections(self, builder, sample_preflight, sample_scan_result):
        """MarkdownExporter includes all required sections."""
        bundle = builder.build(
            preflight=sample_preflight,
            scan_result=sample_scan_result,
            host_id="test-host",
        )
        exporter = PilotMarkdownExporter()
        result = exporter.export(bundle)
        assert "# OBEXGATE Pilot Evidence Export" in result
        assert "## Preflight Diagnostics" in result
        assert "## Discovery Scan" in result
        assert "## Findings Summary" in result
        assert "## Limitations" in result
        assert "## Provenance" in result
        assert bundle.export_id in result
        assert "test-host" in result

    def test_export_empty_bundle(self, builder):
        """MarkdownExporter handles empty bundle with honest empty states."""
        bundle = builder.build()
        exporter = PilotMarkdownExporter()
        result = exporter.export(bundle)
        assert "No preflight diagnostics have been run" in result
        assert "No discovery scan has been run" in result

    def test_export_agent_table(self, builder, sample_scan_result):
        """Markdown includes agent table with source labels."""
        bundle = builder.build(scan_result=sample_scan_result)
        exporter = PilotMarkdownExporter()
        result = exporter.export(bundle)
        assert "GPT-4 Assistant" in result
        assert "live_local" in result
        assert "Demo Bot" in result
        assert "demo" in result

    def test_export_content_hash_included(self, builder, sample_preflight):
        """Markdown includes content hash."""
        bundle = builder.build(preflight=sample_preflight)
        exporter = PilotMarkdownExporter()
        result = exporter.export(bundle)
        assert bundle.content_hash in result
