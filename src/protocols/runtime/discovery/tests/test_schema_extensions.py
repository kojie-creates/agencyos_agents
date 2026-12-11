"""Unit tests for runtime/discovery/schema_extensions.py (WQ-UNI-3209)."""

from __future__ import annotations

import dataclasses

import pytest

from src.protocols.runtime.discovery.schema import DiscoveredAgent
from src.protocols.runtime.discovery.schema_extensions import (
    ApiKeyObservation,
    HostProcessObservation,
    ReconciliationDiff,
)


def _agent(agent_id: str = "a1") -> DiscoveredAgent:
    return DiscoveredAgent(
        agent_id=agent_id,
        agent_name="x",
        agent_type="host_process",
        discovered_at="2026-05-08T00:00:00+00:00",
        source_provider="host_process",
    )


class TestHostProcessObservation:
    def test_frozen(self):
        obs = HostProcessObservation(
            host_id="h", pid=1, process_name="p", argv_hash="0" * 64,
            detected_sdks=("openai",), user="u",
            first_seen="t", last_seen="t",
        )
        with pytest.raises(dataclasses.FrozenInstanceError):
            obs.pid = 2  # type: ignore[misc]

    def test_to_dict_roundtrip(self):
        obs = HostProcessObservation(
            host_id="h", pid=42, process_name="python",
            argv_hash="ab" * 32,
            detected_sdks=("openai", "anthropic"),
            user="alice",
            first_seen="t1", last_seen="t2",
        )
        d = obs.to_dict()
        assert d["host_id"] == "h"
        assert d["pid"] == 42
        assert d["argv_hash"] == "ab" * 32
        assert d["detected_sdks"] == ["openai", "anthropic"]
        assert d["user"] == "alice"
        assert d["first_seen"] == "t1"
        assert d["last_seen"] == "t2"
        assert d["process_name"] == "python"


class TestApiKeyObservation:
    def test_frozen(self):
        obs = ApiKeyObservation(
            host_id="h", env_var_name="OPENAI_API_KEY",
            key_hash_prefix="abcdef12", provider="openai",
            first_seen="t", last_seen="t",
        )
        with pytest.raises(dataclasses.FrozenInstanceError):
            obs.provider = "x"  # type: ignore[misc]

    def test_to_dict(self):
        obs = ApiKeyObservation(
            host_id="h", env_var_name="OPENAI_API_KEY",
            key_hash_prefix="abcdef12", provider="openai",
            first_seen="t1", last_seen="t2",
        )
        assert obs.to_dict() == {
            "host_id": "h",
            "env_var_name": "OPENAI_API_KEY",
            "key_hash_prefix": "abcdef12",
            "provider": "openai",
            "first_seen": "t1",
            "last_seen": "t2",
        }


class TestReconciliationDiff:
    def test_frozen_and_partition_to_dict(self):
        diff = ReconciliationDiff(
            tenant_id="t1",
            scan_id="s1",
            timestamp="2026-05-08T00:00:00+00:00",
            unregistered=(_agent("u"),),
            drifted=(_agent("d"),),
            clean=(_agent("c"),),
        )
        with pytest.raises(dataclasses.FrozenInstanceError):
            diff.tenant_id = "other"  # type: ignore[misc]
        out = diff.to_dict()
        assert out["tenant_id"] == "t1"
        assert out["scan_id"] == "s1"
        assert len(out["unregistered"]) == 1
        assert out["unregistered"][0]["agent_id"] == "u"
        assert out["drifted"][0]["agent_id"] == "d"
        assert out["clean"][0]["agent_id"] == "c"
