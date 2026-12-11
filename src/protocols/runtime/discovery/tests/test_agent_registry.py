"""Unit tests for runtime/discovery/agent_registry.py (WQ-UNI-3209)."""

from __future__ import annotations

import json

import pytest

from src.protocols.runtime.discovery.agent_registry import AgentRegistry, RegisteredAgent


def _write_log(path, events):
    with open(path, "w", encoding="utf-8") as fh:
        for event in events:
            fh.write(json.dumps(event) + "\n")


class TestAgentRegistry:
    def test_missing_log_returns_empty(self, tmp_path):
        registry = AgentRegistry(tmp_path / "absent.jsonl")
        assert registry.list_registered("t1") == ()

    def test_requires_tenant_id(self, tmp_path):
        registry = AgentRegistry(tmp_path / "absent.jsonl")
        with pytest.raises(ValueError):
            registry.list_registered("")

    def test_filters_by_event_type_and_tenant(self, tmp_path):
        log = tmp_path / "w.jsonl"
        _write_log(log, [
            {"event_type": "agent.registered", "agent_id": "a1",
             "tenant_id": "t1", "agent_name": "n1", "agent_type": "llm",
             "emitted_at": "2026-01-01T00:00:00Z",
             "fingerprint": {"host_id": "h", "user": "u",
                              "detected_sdks": "openai"}},
            {"event_type": "agent.registered", "agent_id": "a2",
             "tenant_id": "t2", "agent_name": "n2", "agent_type": "llm",
             "emitted_at": "2026-01-01T00:00:00Z"},
            {"event_type": "shadow_agent.discovered", "agent_id": "a3",
             "tenant_id": "t1"},
        ])
        registry = AgentRegistry(log)
        result = registry.list_registered("t1")
        assert len(result) == 1
        assert result[0].agent_id == "a1"
        assert isinstance(result[0], RegisteredAgent)
        assert result[0].fingerprint_dict()["host_id"] == "h"

    def test_dedupe_keeps_latest(self, tmp_path):
        log = tmp_path / "w.jsonl"
        _write_log(log, [
            {"event_type": "agent.registered", "agent_id": "a1",
             "tenant_id": "t1", "emitted_at": "2026-01-01T00:00:00Z",
             "fingerprint": {"host_id": "old"}},
            {"event_type": "agent.registered", "agent_id": "a1",
             "tenant_id": "t1", "emitted_at": "2026-02-01T00:00:00Z",
             "fingerprint": {"host_id": "new"}},
        ])
        registry = AgentRegistry(log)
        result = registry.list_registered("t1")
        assert len(result) == 1
        assert result[0].fingerprint_dict()["host_id"] == "new"

    def test_default_tenant_when_missing(self, tmp_path):
        log = tmp_path / "w.jsonl"
        _write_log(log, [
            {"event_type": "agent.registered", "agent_id": "a1",
             "emitted_at": "2026-01-01T00:00:00Z"},
        ])
        registry = AgentRegistry(log)
        assert registry.list_registered("default")[0].agent_id == "a1"
        assert registry.list_registered("other") == ()

    def test_kind_alias_and_skip_no_agent_id(self, tmp_path):
        log = tmp_path / "w.jsonl"
        _write_log(log, [
            {"kind": "agent.registered", "agent_id": "a1",
             "tenant_id": "t1", "emitted_at": "x"},
            {"kind": "agent.registered", "tenant_id": "t1"},
        ])
        registry = AgentRegistry(log)
        ids = [r.agent_id for r in registry.list_registered("t1")]
        assert ids == ["a1"]

    def test_malformed_lines_skipped(self, tmp_path):
        log = tmp_path / "w.jsonl"
        log.write_text(
            "\n"
            "not-json\n"
            "[\"not-a-dict\"]\n"
            + json.dumps({"event_type": "agent.registered",
                          "agent_id": "a1", "tenant_id": "t1",
                          "emitted_at": "x"}) + "\n",
            encoding="utf-8",
        )
        registry = AgentRegistry(log)
        result = registry.list_registered("t1")
        assert len(result) == 1
        assert registry.malformed_lines == 2

    def test_non_dict_fingerprint_ignored(self, tmp_path):
        log = tmp_path / "w.jsonl"
        _write_log(log, [
            {"event_type": "agent.registered", "agent_id": "a1",
             "tenant_id": "t1", "emitted_at": "x",
             "fingerprint": "not-a-dict"},
        ])
        registry = AgentRegistry(log)
        result = registry.list_registered("t1")
        assert result[0].fingerprint == ()
