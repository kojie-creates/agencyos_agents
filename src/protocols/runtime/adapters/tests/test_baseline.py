"""Tests for baseline adapter set + idempotent seeder — WQ-UI-113."""
from __future__ import annotations

from src.protocols.runtime.adapters import (
    AdapterContract,
    AdapterRegistry,
    BASELINE_ADAPTERS,
    ensure_baseline_seeded,
)


def test_baseline_non_empty_and_well_formed():
    assert len(BASELINE_ADAPTERS) >= 3
    ids = [c.adapter_id for c in BASELINE_ADAPTERS]
    assert len(set(ids)) == len(ids), "baseline adapter_ids must be unique"
    for c in BASELINE_ADAPTERS:
        assert isinstance(c, AdapterContract)
        assert c.adapter_id
        assert c.name
        assert c.version
        assert c.industry
        assert c.source_system_type
        assert c.runtime_enforcement_mode
        assert c.input_event_schema
        assert c.supported_action_types


def test_baseline_manifests_serialize():
    r = AdapterRegistry()
    ensure_baseline_seeded(r)
    summaries = [s.to_dict() for s in r.list_summaries()]
    assert len(summaries) == len(BASELINE_ADAPTERS)
    for s in summaries:
        assert set(s.keys()) >= {
            "adapter_id",
            "name",
            "version",
            "industry",
            "source_system_type",
            "runtime_enforcement_mode",
        }


def test_ensure_baseline_seeded_populates_empty_registry():
    r = AdapterRegistry()
    assert len(r.list_all()) == 0
    ensure_baseline_seeded(r)
    assert len(r.list_all()) == len(BASELINE_ADAPTERS)


def test_ensure_baseline_seeded_is_idempotent():
    r = AdapterRegistry()
    ensure_baseline_seeded(r)
    ensure_baseline_seeded(r)  # second call must not raise
    ensure_baseline_seeded(r)  # third call must not raise
    assert len(r.list_all()) == len(BASELINE_ADAPTERS)


def test_ensure_baseline_skips_pre_existing_ids():
    r = AdapterRegistry()
    # pre-register one baseline contract
    r.register(BASELINE_ADAPTERS[0])
    ensure_baseline_seeded(r)
    # all baseline IDs present exactly once
    ids = [c.adapter_id for c in r.list_all()]
    assert sorted(ids) == sorted(c.adapter_id for c in BASELINE_ADAPTERS)
