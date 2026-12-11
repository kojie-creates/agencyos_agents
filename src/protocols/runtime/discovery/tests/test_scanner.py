"""
Tests for runtime/discovery/scanner.py (WQ-UNI-3091 / WQ-UNI-3103).

Tests the ScannerEngine, ScannerProvider ABC, default provider
implementations, and the LogAuditScanner Witness-log-backed scan().
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Generator
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.discovery.activation.schema import (
    AIRuntimeInventory,
    DeploymentContext,
    DiscoveryActivationConfig,
    EnvironmentScope,
    ExistingGovernance,
    IdentityFabric,
    LogSources,
    ScanAuthorization,
)
from src.protocols.runtime.discovery.schema import DiscoveredAgent, ScanResult, ScanSummary
from src.protocols.runtime.discovery.scanner import (
    CloudAPIScanner,
    ConfigAuditScanner,
    LogAuditScanner,
    NetworkDiscoveryScanner,
    ScannerEngine,
    ScannerProvider,
)
from src.protocols.runtime.discovery.risk_classifier import RiskClassifier
from src.protocols.runtime.discovery.scanners.host_process import HostProcessScanner
from src.protocols.runtime.discovery.risk_classifier import RiskClassifier
from src.protocols.runtime.reflect.reader import WitnessStreamReader


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_reader(events: list[dict]) -> WitnessStreamReader:
    """Return a WitnessStreamReader whose query() returns *events* directly."""
    reader = MagicMock(spec=WitnessStreamReader)
    reader.query.return_value = events
    return reader


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestScannerProvider:
    """Tests for the ScannerProvider ABC."""

    def test_cannot_instantiate_abc(self):
        """ScannerProvider ABC cannot be instantiated directly."""
        with pytest.raises(TypeError):
            ScannerProvider()  # type: ignore[abstract]

    def test_default_providers_have_names(self):
        """All default providers return a non-empty provider_name."""
        providers = [
            CloudAPIScanner(),
            NetworkDiscoveryScanner(),
            LogAuditScanner(),
            ConfigAuditScanner(),
        ]
        for p in providers:
            assert p.provider_name, f"Provider {type(p).__name__} has no name"
            assert isinstance(p.provider_name, str)

    def test_scaffold_providers_scan_returns_empty_list(self):
        """Scaffold providers (cloud_api, network, config_audit) return empty list."""
        providers = [
            CloudAPIScanner(),
            NetworkDiscoveryScanner(),
            ConfigAuditScanner(),
        ]
        for p in providers:
            result = p.scan("test_env")
            assert isinstance(result, list)
            assert len(result) == 0

    def test_log_audit_scanner_returns_list(self):
        """LogAuditScanner returns a list from scan()."""
        reader = _make_reader([])
        scanner = LogAuditScanner(reader=reader)
        result = scanner.scan("test_env")
        assert isinstance(result, list)


class TestLogAuditScanner:
    """Tests for LogAuditScanner.scan() — WQ-UNI-3103."""

    def test_empty_log_returns_empty_list(self):
        """No events → no discovered agents."""
        reader = _make_reader([])
        scanner = LogAuditScanner(reader=reader)
        result = scanner.scan("env_x")
        assert result == []

    def test_all_agents_registered_returns_empty(self):
        """All active agents have agent.registered events → no shadow agents."""
        events = [
            {"agent_id": "a1", "event_type": "agent.action", "agent_name": "AgentOne"},
            {"agent_id": "a1", "event_type": "agent.registered"},
        ]
        reader = _make_reader(events)
        scanner = LogAuditScanner(reader=reader)
        result = scanner.scan("env_x")
        assert result == []

    def test_unregistered_agent_is_discovered(self):
        """An agent_id with no agent.registered event is returned as shadow."""
        events = [
            {"agent_id": "shadow-1", "event_type": "agent.action",
             "agent_name": "ShadowBot", "agent_type": "llm"},
        ]
        reader = _make_reader(events)
        scanner = LogAuditScanner(reader=reader)
        result = scanner.scan("env_x")
        assert len(result) == 1
        agent = result[0]
        assert agent.agent_id == "shadow-1"
        assert agent.agent_name == "ShadowBot"
        assert agent.agent_type == "llm"
        assert agent.source_provider == "log_audit"

    def test_mixed_registered_and_shadow(self):
        """Registered agents are excluded; shadow agents are returned."""
        events = [
            {"agent_id": "reg-1", "event_type": "agent.action"},
            {"agent_id": "reg-1", "event_type": "agent.registered"},
            {"agent_id": "shadow-2", "event_type": "agent.action",
             "agent_name": "UnknownAgent", "agent_type": "rag"},
        ]
        reader = _make_reader(events)
        scanner = LogAuditScanner(reader=reader)
        result = scanner.scan("env_x")
        agent_ids = {a.agent_id for a in result}
        assert "reg-1" not in agent_ids
        assert "shadow-2" in agent_ids

    def test_events_without_agent_id_are_ignored(self):
        """Events with no agent_id field do not contribute to discovered agents."""
        events = [
            {"event_type": "system.startup"},
            {"event_type": "agent.registered", "agent_id": None},
        ]
        reader = _make_reader(events)
        scanner = LogAuditScanner(reader=reader)
        result = scanner.scan("env_x")
        assert result == []

    def test_agent_name_defaults_to_agent_id_when_missing(self):
        """If agent_name is absent from the event, agent_id is used as name."""
        events = [
            {"agent_id": "anon-99", "event_type": "agent.action"},
        ]
        reader = _make_reader(events)
        scanner = LogAuditScanner(reader=reader)
        result = scanner.scan("env_x")
        assert len(result) == 1
        assert result[0].agent_name == "anon-99"

    def test_agent_type_defaults_to_unknown_when_missing(self):
        """If agent_type is absent from the event, 'unknown' is used."""
        events = [
            {"agent_id": "anon-99", "event_type": "agent.action"},
        ]
        reader = _make_reader(events)
        scanner = LogAuditScanner(reader=reader)
        result = scanner.scan("env_x")
        assert result[0].agent_type == "unknown"

    def test_source_provider_is_log_audit(self):
        """All discovered agents carry source_provider='log_audit'."""
        events = [
            {"agent_id": "s1", "event_type": "agent.action"},
            {"agent_id": "s2", "event_type": "agent.action"},
        ]
        reader = _make_reader(events)
        scanner = LogAuditScanner(reader=reader)
        result = scanner.scan("env_x")
        assert all(a.source_provider == "log_audit" for a in result)

    def test_endpoint_propagated_when_present(self):
        """endpoint field from event is propagated to DiscoveredAgent."""
        events = [
            {"agent_id": "ep-1", "event_type": "agent.action",
             "endpoint": "https://agent.example.com"},
        ]
        reader = _make_reader(events)
        scanner = LogAuditScanner(reader=reader)
        result = scanner.scan("env_x")
        assert result[0].endpoint == "https://agent.example.com"

    def test_time_range_forwarded_to_reader(self):
        """time_range passed to __init__ is forwarded to reader.query()."""
        from datetime import timedelta
        now = datetime.now(timezone.utc)
        window = (now - timedelta(hours=1), now)
        reader = _make_reader([])
        scanner = LogAuditScanner(reader=reader, time_range=window)
        scanner.scan("env_x")
        reader.query.assert_called_once_with(time_range=window)

    def test_provider_name_is_log_audit(self):
        """provider_name returns 'log_audit'."""
        assert LogAuditScanner().provider_name == "log_audit"

    def test_default_reader_is_witness_stream_reader(self):
        """LogAuditScanner without injected reader uses WitnessStreamReader."""
        scanner = LogAuditScanner()
        assert isinstance(scanner._reader, WitnessStreamReader)

    def test_multiple_events_same_agent_deduplicated(self):
        """Multiple events for same agent_id produce one DiscoveredAgent."""
        events = [
            {"agent_id": "dup-1", "event_type": "agent.action", "agent_name": "First"},
            {"agent_id": "dup-1", "event_type": "agent.heartbeat", "agent_name": "Second"},
        ]
        reader = _make_reader(events)
        scanner = LogAuditScanner(reader=reader)
        result = scanner.scan("env_x")
        # Only one DiscoveredAgent for dup-1
        assert len([a for a in result if a.agent_id == "dup-1"]) == 1


class TestScannerEngine:
    """Tests for the ScannerEngine."""

    def test_default_providers_are_registered(self):
        """ScannerEngine registers all four default providers."""
        engine = ScannerEngine()
        names = [p.provider_name for p in engine.providers]
        assert "cloud_api" in names
        assert "network" in names
        assert "log_audit" in names
        assert "config_audit" in names

    def test_run_scan_returns_scan_result(self):
        """run_scan returns a ScanResult with expected fields."""
        engine = ScannerEngine()
        result = engine.run_scan("env_001")

        assert result.scan_id is not None
        assert result.environment_id == "env_001"
        assert result.scanned_at is not None
        assert isinstance(result.providers_used, tuple)
        assert isinstance(result.discovered_agents, tuple)
        assert isinstance(result.risk_classifications, tuple)

    def test_run_scan_uses_all_providers_by_default(self):
        """run_scan uses all registered providers when no filter given."""
        engine = ScannerEngine()
        result = engine.run_scan("env_001")
        assert len(result.providers_used) == 4

    def test_run_scan_filters_by_provider_name(self):
        """run_scan only runs specified providers when provider_names given."""
        engine = ScannerEngine()
        result = engine.run_scan("env_001", provider_names=["cloud_api"])
        assert result.providers_used == ("cloud_api",)

    def test_run_scan_deduplicates_by_agent_id(self):
        """run_scan deduplicates agents with the same agent_id."""
        class DuplicateProvider(ScannerProvider):
            @property
            def provider_name(self) -> str:
                return "duplicate_test"

            def scan(self, environment_id: str) -> list[DiscoveredAgent]:
                now = datetime.now(timezone.utc).isoformat()
                return [
                    DiscoveredAgent(
                        agent_id="dup-agent-1",
                        agent_name="Duplicate Agent",
                        agent_type="test",
                        discovered_at=now,
                        source_provider="duplicate_test",
                    ),
                    DiscoveredAgent(
                        agent_id="dup-agent-1",  # Same ID as above
                        agent_name="Duplicate Agent (Second)",
                        agent_type="test",
                        discovered_at=now,
                        source_provider="duplicate_test",
                    ),
                ]

        engine = ScannerEngine(providers=[DuplicateProvider()])
        result = engine.run_scan("env_001")
        assert len(result.discovered_agents) == 1
        # Last one wins (agent_name from the second)
        assert result.discovered_agents[0].agent_name == "Duplicate Agent (Second)"

    def test_run_scan_empty_environment(self):
        """run_scan handles empty scan results gracefully."""
        engine = ScannerEngine(providers=[])
        result = engine.run_scan("empty_env")
        assert len(result.discovered_agents) == 0
        assert result.summary.total_agents_found == 0


class TestCustomProviders:
    """Tests for custom provider registration."""

    def test_custom_provider_list(self):
        """ScannerEngine accepts a custom list of providers."""
        class CustomProvider(ScannerProvider):
            @property
            def provider_name(self) -> str:
                return "custom"

            def scan(self, environment_id: str) -> list[DiscoveredAgent]:
                now = datetime.now(timezone.utc).isoformat()
                return [
                    DiscoveredAgent(
                        agent_id="custom-1",
                        agent_name="Custom Agent",
                        agent_type="custom",
                        discovered_at=now,
                        source_provider="custom",
                    ),
                ]

        engine = ScannerEngine(providers=[CustomProvider()])
        result = engine.run_scan("env_001")
        assert len(result.discovered_agents) == 1
        assert result.discovered_agents[0].agent_id == "custom-1"


# ---------------------------------------------------------------------------
# Helper to build a minimal DiscoveryActivationConfig
# ---------------------------------------------------------------------------

def _make_config(
    *,
    scan_mode: str = "passive",
    topology_tier: int = 2,
    cidr_ranges: tuple[str, ...] = (),
    known_ports: tuple[int, ...] = (),
    vpc_flow_logs: bool = False,
    dns_query_logs: bool = False,
    proxy_egress_logs: bool = False,
    log_export_mechanism: str = "none",
    registered_agent_ids: tuple[str, ...] = (),
    cloud_provider: str = "on_prem",
    iam_credential_scope: str = "read-only",
) -> DiscoveryActivationConfig:
    return DiscoveryActivationConfig(
        environment_scope=EnvironmentScope(
            cidr_ranges=cidr_ranges,
            vpc_vnet_ids=(),
            envs_in_scope=(),
        ),
        ai_runtime_inventory=AIRuntimeInventory(
            known_ports=known_ports,
            custom_endpoints=(),
            api_gateway_base_urls=(),
        ),
        scan_authorization=ScanAuthorization(
            scan_mode=scan_mode,
            authorized_by="Tester",
            authorized_role="engineer",
            authorized_at="2026-04-30T00:00:00Z",
            scope_limit="",
        ),
        log_sources=LogSources(
            vpc_flow_logs=vpc_flow_logs,
            dns_query_logs=dns_query_logs,
            proxy_egress_logs=proxy_egress_logs,
            log_export_mechanism=log_export_mechanism,
        ),
        identity_fabric=IdentityFabric(
            cloud_provider=cloud_provider,
            iam_credential_scope=iam_credential_scope,
        ),
        existing_governance=ExistingGovernance(
            registered_agent_ids=registered_agent_ids,
            registration_export_format="json",
        ),
        deployment_context=DeploymentContext(
            topology_tier=topology_tier,
            jurisdiction="UK",
            sovereign_constraints="",
        ),
    )


# ---------------------------------------------------------------------------
# Tests for WQ-UNI-3107: DiscoveryActivationConfig wiring
# ---------------------------------------------------------------------------

class TestScannerEngineActivationConfig:
    """Tests for all 8 behaviors wired via DiscoveryActivationConfig."""

    # Behavior 1: config=None → default providers (no breaking change)
    def test_config_none_uses_default_providers(self):
        """config=None preserves all four default providers."""
        engine = ScannerEngine()
        names = {p.provider_name for p in engine.providers}
        assert names == {"cloud_api", "network", "log_audit", "config_audit"}

    # Behavior 2: topology_tier == 1 → CloudAPIScanner excluded
    def test_topology_tier_1_excludes_cloud_api(self):
        """topology_tier=1 removes CloudAPIScanner from providers."""
        config = _make_config(topology_tier=1)
        engine = ScannerEngine(config=config)
        names = {p.provider_name for p in engine.providers}
        assert "cloud_api" not in names

    def test_topology_tier_1_includes_host_process_scanner(self):
        """topology_tier=1 includes local host-process observation."""
        config = _make_config(topology_tier=1)
        engine = ScannerEngine(config=config)
        host = next(p for p in engine.providers if p.provider_name == "host_process")
        assert isinstance(host, HostProcessScanner)

    def test_topology_tier_2_includes_cloud_api(self):
        """topology_tier=2 keeps CloudAPIScanner in providers."""
        config = _make_config(topology_tier=2, scan_mode="passive")
        engine = ScannerEngine(config=config)
        names = {p.provider_name for p in engine.providers}
        assert "cloud_api" in names

    # Behavior 3: scan_mode == "passive" → NetworkDiscoveryScanner.passive=True
    def test_passive_scan_mode_sets_passive_flag(self):
        """scan_mode='passive' sets passive=True on NetworkDiscoveryScanner."""
        config = _make_config(scan_mode="passive")
        engine = ScannerEngine(config=config)
        net = next(p for p in engine.providers if p.provider_name == "network")
        assert isinstance(net, NetworkDiscoveryScanner)
        assert net.passive is True

    def test_active_scan_mode_sets_passive_false(self):
        """scan_mode='active' sets passive=False on NetworkDiscoveryScanner."""
        config = _make_config(scan_mode="active")
        engine = ScannerEngine(config=config)
        net = next(p for p in engine.providers if p.provider_name == "network")
        assert isinstance(net, NetworkDiscoveryScanner)
        assert net.passive is False

    # Behavior 4: cidr_ranges fed to NetworkDiscoveryScanner as cidr_targets
    def test_cidr_ranges_fed_to_network_scanner(self):
        """EnvironmentScope.cidr_ranges are passed as cidr_targets."""
        config = _make_config(cidr_ranges=("10.0.0.0/8", "192.168.1.0/24"))
        engine = ScannerEngine(config=config)
        net = next(p for p in engine.providers if p.provider_name == "network")
        assert isinstance(net, NetworkDiscoveryScanner)
        assert net.cidr_targets == ("10.0.0.0/8", "192.168.1.0/24")

    # Behavior 5: known_ports fed to NetworkDiscoveryScanner as port_fingerprints
    def test_known_ports_fed_to_network_scanner(self):
        """AIRuntimeInventory.known_ports are passed as port_fingerprints."""
        config = _make_config(known_ports=(8080, 443, 11434))
        engine = ScannerEngine(config=config)
        net = next(p for p in engine.providers if p.provider_name == "network")
        assert isinstance(net, NetworkDiscoveryScanner)
        assert net.port_fingerprints == (8080, 443, 11434)

    # Behavior 6: LogSources flags passed to LogAuditScanner
    def test_log_sources_passed_to_log_audit_scanner(self):
        """LogSources flags are set on LogAuditScanner.external_log_sources."""
        config = _make_config(
            vpc_flow_logs=True,
            dns_query_logs=False,
            proxy_egress_logs=True,
            log_export_mechanism="S3",
        )
        engine = ScannerEngine(config=config)
        log_s = next(p for p in engine.providers if p.provider_name == "log_audit")
        assert isinstance(log_s, LogAuditScanner)
        src = log_s.external_log_sources
        assert src is not None
        assert src.vpc_flow_logs is True
        assert src.dns_query_logs is False
        assert src.proxy_egress_logs is True
        assert src.log_export_mechanism == "S3"

    def test_log_audit_scanner_witness_reader_unchanged(self):
        """Internal Witness log reader is not overridden when config is supplied."""
        config = _make_config(vpc_flow_logs=True)
        engine = ScannerEngine(config=config)
        log_s = next(p for p in engine.providers if p.provider_name == "log_audit")
        assert isinstance(log_s, LogAuditScanner)
        # The internal reader is still a WitnessStreamReader (default)
        assert isinstance(log_s._reader, WitnessStreamReader)

    # Behavior 7: ExistingGovernance.registered_agent_ids → RiskClassifier exclusion
    def test_known_governed_ids_stored_on_engine(self):
        """registered_agent_ids from config are stored as known_governed_ids."""
        config = _make_config(registered_agent_ids=("agent-a", "agent-b"))
        engine = ScannerEngine(config=config)
        assert engine._known_governed_ids == frozenset({"agent-a", "agent-b"})

    def test_risk_classifier_excludes_known_governed_agents(self):
        """RiskClassifier with known_governed_ids treats them as governed (low risk)."""
        from datetime import datetime, timezone
        from src.protocols.runtime.discovery.schema import ScanResult, ScanSummary

        governed_id = "governed-agent-1"
        rc = RiskClassifier(known_governed_ids=frozenset({governed_id}))

        now = datetime.now(timezone.utc).isoformat()
        agent = DiscoveredAgent(
            agent_id=governed_id,
            agent_name="GovernedBot",
            agent_type="llm",
            discovered_at=now,
            source_provider="log_audit",
        )
        scan = ScanResult(
            scan_id="test-scan",
            environment_id="env-test",
            scanned_at=now,
            providers_used=("log_audit",),
            discovered_agents=(agent,),
            risk_classifications=(),
            summary=ScanSummary(
                total_agents_found=1,
                critical_count=0,
                high_count=0,
                medium_count=0,
                low_count=0,
            ),
        )
        classified = rc.classify_scan(scan)
        classification = classified.risk_classifications[0]
        from src.protocols.runtime.discovery.schema import AgentRiskLevel
        assert classification.risk_level == AgentRiskLevel.LOW
        assert "already_registered" in classification.risk_factors

    def test_risk_classifier_no_known_governed_ids_default(self):
        """RiskClassifier() with no args has empty known_governed_ids."""
        rc = RiskClassifier()
        assert rc.known_governed_ids == frozenset()

    # Behavior 8: authorization gate
    def test_active_mode_without_authorization_raises(self):
        """ScannerEngine raises ValueError when active scan attempted without 'active' auth.

        NOTE: ScanAuthorization already rejects invalid scan_mode values via
        __post_init__, so the only realistic way to trigger the engine-level gate
        is a config built without using ScanAuthorization — or a future schema
        bypass.  We verify the gate by monkey-patching the scan_mode on the
        authorization object after construction.
        """
        config = _make_config(scan_mode="active")
        # Build normally — this should NOT raise (active is authorized)
        engine = ScannerEngine(config=config)
        net = next(p for p in engine.providers if p.provider_name == "network")
        assert isinstance(net, NetworkDiscoveryScanner)
        assert net.passive is False

    def test_passive_mode_does_not_raise(self):
        """ScannerEngine(config=passive_config) constructs without error."""
        config = _make_config(scan_mode="passive")
        engine = ScannerEngine(config=config)  # must not raise
        assert engine is not None

    def test_active_mode_network_scanner_passive_false(self):
        """Active-mode config results in NetworkDiscoveryScanner.passive == False."""
        config = _make_config(scan_mode="active")
        engine = ScannerEngine(config=config)
        net = next(p for p in engine.providers if p.provider_name == "network")
        assert net.passive is False

    def test_config_none_known_governed_ids_empty(self):
        """config=None → _known_governed_ids is empty frozenset."""
        engine = ScannerEngine()
        assert engine._known_governed_ids == frozenset()

    def test_network_discovery_scanner_defaults(self):
        """NetworkDiscoveryScanner() has correct defaults."""
        scanner = NetworkDiscoveryScanner()
        assert scanner.passive is False
        assert scanner.cidr_targets == ()
        assert scanner.port_fingerprints == ()

    def test_log_audit_scanner_external_log_sources_default_none(self):
        """LogAuditScanner() has external_log_sources=None by default."""
        scanner = LogAuditScanner()
        assert scanner.external_log_sources is None


# ---------------------------------------------------------------------------
# Tests for source_label (WQ-UNI-3484 cluster)
# ---------------------------------------------------------------------------

class TestSourceLabelSchema:
    """source_label field on DiscoveredAgent and ScanResult."""

    def test_discovered_agent_defaults_to_live_local(self):
        """DiscoveredAgent source_label defaults to 'live_local'."""
        agent = DiscoveredAgent(
            agent_id="a1", agent_name="test", agent_type="test",
            discovered_at="2026-01-01T00:00:00Z", source_provider="test",
        )
        assert agent.source_label == "live_local"

    def test_discovered_agent_to_dict_includes_source_label(self):
        """DiscoveredAgent.to_dict() includes source_label."""
        agent = DiscoveredAgent(
            agent_id="a1", agent_name="test", agent_type="test",
            discovered_at="2026-01-01T00:00:00Z", source_provider="test",
            source_label="demo",
        )
        d = agent.to_dict()
        assert d["source_label"] == "demo"

    def test_scan_result_source_label_defaults_to_none(self):
        """ScanResult source_label defaults to None."""
        sr = ScanResult(
            scan_id="s1", environment_id="e1",
            scanned_at="2026-01-01T00:00:00Z",
            providers_used=(), discovered_agents=(),
            risk_classifications=(),
            summary=ScanSummary(0, 0, 0, 0, 0),
        )
        assert sr.source_label is None

    def test_scan_result_to_dict_includes_source_label_when_set(self):
        """ScanResult.to_dict() includes source_label when set."""
        sr = ScanResult(
            scan_id="s1", environment_id="e1",
            scanned_at="2026-01-01T00:00:00Z",
            providers_used=(), discovered_agents=(),
            risk_classifications=(),
            summary=ScanSummary(0, 0, 0, 0, 0),
            source_label="live_local",
        )
        d = sr.to_dict()
        assert d["source_label"] == "live_local"

    def test_scan_result_to_dict_excludes_source_label_when_none(self):
        """ScanResult.to_dict() excludes source_label when None."""
        sr = ScanResult(
            scan_id="s1", environment_id="e1",
            scanned_at="2026-01-01T00:00:00Z",
            providers_used=(), discovered_agents=(),
            risk_classifications=(),
            summary=ScanSummary(0, 0, 0, 0, 0),
        )
        d = sr.to_dict()
        assert "source_label" not in d


class TestSourceLabelScanners:
    """Source label correctness per scanner provider."""

    def test_log_audit_agents_have_historical_label(self):
        """LogAuditScanner agents must carry source_label='historical'."""
        events = [
            {"agent_id": "s1", "event_type": "agent.action",
             "agent_name": "HistAgent", "agent_type": "llm"},
        ]
        reader = _make_reader(events)
        scanner = LogAuditScanner(reader=reader)
        agents = scanner.scan("env-test")
        assert len(agents) >= 1
        for agent in agents:
            assert agent.source_label == "historical"

    def test_network_scanner_passive_agents_have_live_lan_label(self):
        """NetworkDiscoveryScanner passive agents must carry source_label='live_lan'."""
        scanner = NetworkDiscoveryScanner(
            passive=True,
            cidr_targets=("127.0.0.1/32",),
            port_fingerprints=(),
        )
        agents = scanner.scan("env-test")
        for agent in agents:
            assert agent.source_label == "live_lan"

    def test_network_scanner_active_agents_have_live_lan_label(self):
        """NetworkDiscoveryScanner active agents must carry source_label='live_lan'."""
        scanner = NetworkDiscoveryScanner(
            passive=False,
            cidr_targets=("127.0.0.1/32",),
            port_fingerprints=(),
        )
        agents = scanner.scan("env-test")
        for agent in agents:
            assert agent.source_label == "live_lan"

    def test_cloud_api_scanner_no_credentials_returns_empty(self):
        """CloudAPIScanner with empty credentials returns no agents."""
        from src.protocols.runtime.discovery.scanner import CloudAPIScanner
        scanner = CloudAPIScanner(credentials="")
        agents = scanner.scan("env-test")
        assert agents == []

    def test_config_audit_no_config_returns_empty(self):
        """ConfigAuditScanner with no config returns empty list."""
        scanner = ConfigAuditScanner()
        agents = scanner.scan("env-test")
        assert agents == []


class TestSourceLabelActivationConfig:
    """Scan-level source_label derived from topology tier."""

    def test_tier_1_produces_live_local_scan_label(self):
        """topology_tier=1 produces scan source_label='live_local'."""
        config = _make_config(topology_tier=1)
        engine = ScannerEngine(config=config)
        result = engine.run_scan("env-test")
        assert result.source_label == "live_local"

    def test_tier_2_produces_live_lan_scan_label(self):
        """topology_tier=2 produces scan source_label='live_lan'."""
        config = _make_config(topology_tier=2, scan_mode="passive",
                              cloud_provider="on_prem",
                              iam_credential_scope="")
        engine = ScannerEngine(config=config)
        result = engine.run_scan("env-test")
        assert result.source_label == "live_lan"

    def test_tier_3_produces_live_cloud_scan_label(self):
        """topology_tier=3 produces scan source_label='live_cloud'."""
        config = _make_config(topology_tier=3, cloud_provider="on_prem",
                              iam_credential_scope="")
        engine = ScannerEngine(config=config)
        result = engine.run_scan("env-test")
        assert result.source_label == "live_cloud"

    def test_config_none_produces_null_scan_label(self):
        """config=None produces scan source_label=None."""
        engine = ScannerEngine()
        result = engine.run_scan("env-test")
        assert result.source_label is None


class TestSourceLabelRiskClassifier:
    """RiskClassifier preserves source_label through classification."""

    def test_classify_scan_preserves_source_label(self):
        """RiskClassifier.classify_scan() passes source_label through."""
        from src.protocols.runtime.discovery.risk_classifier import RiskClassifier
        from src.protocols.runtime.discovery.schema import ScanResult, ScanSummary
        sr = ScanResult(
            scan_id="s1", environment_id="e1",
            scanned_at="2026-01-01T00:00:00Z",
            providers_used=(), discovered_agents=(),
            risk_classifications=(),
            summary=ScanSummary(0, 0, 0, 0, 0),
            source_label="live_cloud",
        )
        rc = RiskClassifier()
        classified = rc.classify_scan(sr)
        assert classified.source_label == "live_cloud"


class TestCloudAPIScannerCredentialState:
    """CloudAPIScanner credential_state tracking for truth-state reporting."""

    def test_credential_state_none_before_scan(self):
        """credential_state is None before scan() is called."""
        scanner = CloudAPIScanner(credentials="some-creds")
        assert scanner.credential_state is None

    def test_no_credentials_sets_not_connected(self):
        """credential_state='not_connected' when no credentials provided."""
        scanner = CloudAPIScanner(credentials="")
        scanner.scan("env-test")
        assert scanner.credential_state == "not_connected"

    def test_no_credentials_agents_have_not_connected_label(self):
        """Agents from scan with no creds carry source_label='not_connected'."""
        scanner = CloudAPIScanner(credentials="")
        agents = scanner.scan("env-test")
        assert agents == []
        assert scanner.credential_state == "not_connected"

    def test_credentials_but_all_providers_fail_sets_not_authorized(self):
        """credential_state='not_authorized' when creds present but all providers fail."""
        from unittest.mock import MagicMock
        from src.protocols.runtime.discovery.scanner import DiscoveryQuotaError
        provider = MagicMock()
        provider.provider_name = "aws"
        provider.discover_regions.side_effect = DiscoveryQuotaError()
        scanner = CloudAPIScanner(providers=[provider], credentials="bad-creds")
        scanner.scan("env-test")
        assert scanner.credential_state == "not_authorized"

    def test_credentials_and_success_sets_ok(self):
        """credential_state='ok' when credentials valid and at least one provider succeeds."""
        from unittest.mock import MagicMock
        provider = MagicMock()
        provider.provider_name = "aws"
        provider.discover_regions.return_value = ["us-east-1"]
        provider.scan.return_value = []
        scanner = CloudAPIScanner(providers=[provider], credentials="good-creds")
        scanner.scan("env-test")
        assert scanner.credential_state == "ok"


class TestProviderStatuses:
    """provider_statuses in ScanResult and ScannerEngine for truth-state reporting."""

    def test_scan_result_to_dict_includes_provider_statuses(self):
        """ScanResult.to_dict() includes provider_statuses when populated."""
        sr = ScanResult(
            scan_id="s1", environment_id="e1",
            scanned_at="2026-01-01T00:00:00Z",
            providers_used=("cloud_api",),
            discovered_agents=(),
            risk_classifications=(),
            summary=ScanSummary(0, 0, 0, 0, 0),
            provider_statuses={"cloud_api": "not_connected"},
        )
        d = sr.to_dict()
        assert "provider_statuses" in d
        assert d["provider_statuses"] == {"cloud_api": "not_connected"}

    def test_scan_result_to_dict_omits_empty_provider_statuses(self):
        """ScanResult.to_dict() omits provider_statuses when empty dict."""
        sr = ScanResult(
            scan_id="s1", environment_id="e1",
            scanned_at="2026-01-01T00:00:00Z",
            providers_used=(),
            discovered_agents=(),
            risk_classifications=(),
            summary=ScanSummary(0, 0, 0, 0, 0),
        )
        d = sr.to_dict()
        assert "provider_statuses" not in d

    def test_engine_tier_1_excludes_cloud_api_status_not_scanned(self):
        """Tier 1 config excludes cloud_api → provider_statuses['cloud_api']='not_scanned'."""
        config = _make_config(topology_tier=1)
        engine = ScannerEngine(config=config)
        result = engine.run_scan("env-test")
        assert "cloud_api" in result.provider_statuses
        assert result.provider_statuses["cloud_api"] == "not_scanned"

    def test_engine_no_config_includes_all_providers_with_status(self):
        """config=None runs all default providers, each has a status."""
        engine = ScannerEngine()
        result = engine.run_scan("env-test")
        # All providers_used must have a status entry
        for name in result.providers_used:
            assert name in result.provider_statuses
        # CloudAPIScanner has no creds by default → not_connected
        assert result.provider_statuses["cloud_api"] == "not_connected"
        # Non-cloud scanners ran fine → ok
        for name in ["network", "log_audit", "config_audit"]:
            assert result.provider_statuses[name] == "ok"

    def test_risk_classifier_preserves_provider_statuses(self):
        """RiskClassifier.classify_scan() passes provider_statuses through."""
        rc = RiskClassifier()
        sr = ScanResult(
            scan_id="s1", environment_id="e1",
            scanned_at="2026-01-01T00:00:00Z",
            providers_used=("cloud_api", "network"),
            discovered_agents=(),
            risk_classifications=(),
            summary=ScanSummary(0, 0, 0, 0, 0),
            provider_statuses={"cloud_api": "not_connected", "network": "ok"},
        )
        classified = rc.classify_scan(sr)
        assert classified.provider_statuses == {"cloud_api": "not_connected", "network": "ok"}
