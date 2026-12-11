"""Back-compat tests for inventory ``source`` field (WQ-UNI-3211).

3209 readers MUST still work after the field is added; missing values
default to "host_process".
"""

from __future__ import annotations

import json

from src.protocols.runtime.discovery.persistence import (
    _derive_source,
    read_inventory,
    write_inventory,
)
from src.protocols.runtime.discovery.schema import DiscoveredAgent


def _agent(source_provider: str = "host_process") -> DiscoveredAgent:
    return DiscoveredAgent(
        agent_id="a1",
        agent_name="a1",
        agent_type="t",
        discovered_at="2026-05-08T00:00:00+00:00",
        source_provider=source_provider,
    )


def test_write_inventory_attaches_source(tmp_path):
    write_inventory("t1", [_agent("sbom"), _agent("container_image")], root=tmp_path)
    records = read_inventory("t1", root=tmp_path)
    sources = [r["source"] for r in records]
    assert sources == ["sbom", "container_image"]


def test_write_inventory_unknown_source_defaults(tmp_path):
    write_inventory("t1", [_agent("custom_provider")], root=tmp_path)
    records = read_inventory("t1", root=tmp_path)
    assert records[0]["source"] == "host_process"


def test_read_inventory_defaults_legacy_records(tmp_path):
    # Simulate a 3209-era inventory.jsonl with no "source" field
    from src.protocols.runtime.discovery.persistence import tenant_dir
    target = tenant_dir("t1", root=tmp_path)
    legacy = {"agent_id": "legacy", "agent_name": "x", "agent_type": "t",
              "discovered_at": "2026-05-08T00:00:00+00:00", "source_provider": "host_process"}
    (target / "inventory.jsonl").write_text(json.dumps(legacy) + "\n", encoding="utf-8")
    records = read_inventory("t1", root=tmp_path)
    assert records == [{**legacy, "source": "host_process"}]


def test_read_inventory_skips_blank_lines(tmp_path):
    from src.protocols.runtime.discovery.persistence import tenant_dir
    target = tenant_dir("t1", root=tmp_path)
    (target / "inventory.jsonl").write_text(
        json.dumps({"agent_id": "a", "source": "sbom"}) + "\n\n",
        encoding="utf-8",
    )
    assert len(read_inventory("t1", root=tmp_path)) == 1


def test_read_inventory_returns_empty_when_file_missing(tmp_path):
    assert read_inventory("t1", root=tmp_path) == []


def test_derive_source_canonical():
    assert _derive_source(_agent("sbom")) == "sbom"
    assert _derive_source(_agent("api_key")) == "api_key"
    assert _derive_source(_agent("container_image")) == "container_image"
    assert _derive_source(_agent("anything_else")) == "host_process"
