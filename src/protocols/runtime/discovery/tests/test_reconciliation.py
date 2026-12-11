"""Unit tests for runtime/discovery/reconciliation.py (WQ-UNI-3209)."""

from __future__ import annotations

import json

from src.protocols.runtime.discovery.agent_registry import AgentRegistry
from src.protocols.runtime.discovery.reconciliation import Reconciler
from src.protocols.runtime.discovery.schema import (
    DiscoveredAgent,
    ScanResult,
    ScanSummary,
)


def _agent(agent_id, **md):
    return DiscoveredAgent(
        agent_id=agent_id,
        agent_name=agent_id,
        agent_type="host_process",
        discovered_at="2026-05-08T00:00:00+00:00",
        source_provider="host_process",
        metadata=md,
    )


def _scan(env_id, agents):
    return ScanResult(
        scan_id="s1",
        environment_id=env_id,
        scanned_at="2026-05-08T00:00:00+00:00",
        providers_used=("host_process",),
        discovered_agents=tuple(agents),
        risk_classifications=(),
        summary=ScanSummary(
            total_agents_found=len(agents),
            critical_count=0, high_count=0, medium_count=0, low_count=0,
        ),
    )


def _registry(tmp_path, events):
    log = tmp_path / "witness.jsonl"
    with open(log, "w", encoding="utf-8") as fh:
        for e in events:
            fh.write(json.dumps(e) + "\n")
    return AgentRegistry(log)


class TestReconciler:
    def test_unregistered_partition(self, tmp_path):
        registry = _registry(tmp_path, [])
        scan = _scan("t1", [_agent("a1")])
        diff = Reconciler(registry).reconcile(scan)
        assert [a.agent_id for a in diff.unregistered] == ["a1"]
        assert diff.drifted == ()
        assert diff.clean == ()
        assert diff.tenant_id == "t1"
        assert diff.scan_id == "s1"

    def test_clean_partition(self, tmp_path):
        registry = _registry(tmp_path, [{
            "event_type": "agent.registered", "agent_id": "a1",
            "tenant_id": "t1", "emitted_at": "x",
            "fingerprint": {"host_id": "h", "user": "u",
                             "detected_sdks": "openai"},
        }])
        scan = _scan("t1", [_agent(
            "a1", host_id="h", user="u", detected_sdks=["openai"],
        )])
        diff = Reconciler(registry).reconcile(scan)
        assert [a.agent_id for a in diff.clean] == ["a1"]
        assert diff.unregistered == () and diff.drifted == ()

    def test_drifted_partition_on_sdk_change(self, tmp_path):
        registry = _registry(tmp_path, [{
            "event_type": "agent.registered", "agent_id": "a1",
            "tenant_id": "t1", "emitted_at": "x",
            "fingerprint": {"host_id": "h", "user": "u",
                             "detected_sdks": "openai"},
        }])
        scan = _scan("t1", [_agent(
            "a1", host_id="h", user="u", detected_sdks=["openai", "anthropic"],
        )])
        diff = Reconciler(registry).reconcile(scan)
        assert [a.agent_id for a in diff.drifted] == ["a1"]

    def test_drifted_when_field_missing_on_discovered(self, tmp_path):
        registry = _registry(tmp_path, [{
            "event_type": "agent.registered", "agent_id": "a1",
            "tenant_id": "t1", "emitted_at": "x",
            "fingerprint": {"host_id": "h", "user": "u",
                             "detected_sdks": "openai"},
        }])
        # Missing host_id in metadata → mismatch
        scan = _scan("t1", [_agent(
            "a1", user="u", detected_sdks=["openai"],
        )])
        diff = Reconciler(registry).reconcile(scan)
        assert [a.agent_id for a in diff.drifted] == ["a1"]

    def test_drifted_when_field_missing_on_registered(self, tmp_path):
        registry = _registry(tmp_path, [{
            "event_type": "agent.registered", "agent_id": "a1",
            "tenant_id": "t1", "emitted_at": "x",
            "fingerprint": {"host_id": "h"},
        }])
        scan = _scan("t1", [_agent(
            "a1", host_id="h", user="u", detected_sdks=["openai"],
        )])
        diff = Reconciler(registry).reconcile(scan)
        assert [a.agent_id for a in diff.drifted] == ["a1"]

    def test_mixed_partitions(self, tmp_path):
        registry = _registry(tmp_path, [
            {"event_type": "agent.registered", "agent_id": "clean1",
             "tenant_id": "t1", "emitted_at": "x",
             "fingerprint": {"host_id": "h", "user": "u",
                              "detected_sdks": "openai"}},
            {"event_type": "agent.registered", "agent_id": "drift1",
             "tenant_id": "t1", "emitted_at": "x",
             "fingerprint": {"host_id": "h", "user": "u",
                              "detected_sdks": "openai"}},
        ])
        scan = _scan("t1", [
            _agent("clean1", host_id="h", user="u", detected_sdks=["openai"]),
            _agent("drift1", host_id="h", user="u",
                   detected_sdks=["openai", "anthropic"]),
            _agent("new1"),
        ])
        diff = Reconciler(registry).reconcile(scan)
        assert {a.agent_id for a in diff.clean} == {"clean1"}
        assert {a.agent_id for a in diff.drifted} == {"drift1"}
        assert {a.agent_id for a in diff.unregistered} == {"new1"}

    def test_string_sdk_field_normalises(self, tmp_path):
        # Both sides expressed as bare strings rather than lists
        registry = _registry(tmp_path, [{
            "event_type": "agent.registered", "agent_id": "a1",
            "tenant_id": "t1", "emitted_at": "x",
            "fingerprint": {"host_id": "h", "user": "u",
                             "detected_sdks": "openai"},
        }])
        scan = _scan("t1", [_agent(
            "a1", host_id="h", user="u", detected_sdks="openai",
        )])
        diff = Reconciler(registry).reconcile(scan)
        assert [a.agent_id for a in diff.clean] == ["a1"]
