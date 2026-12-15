"""WQ-UNI-3147 — emit_discovery_finding witness helper tests."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.protocols.runtime.witness.emitter import emit_discovery_finding


def test_emit_discovery_finding_writes_jsonl_event(tmp_path: Path) -> None:
    event_id = emit_discovery_finding(
        scan_id="scan-1",
        environment_id="prod-us-east",
        agent_id="agent-7",
        agent_name="Rogue LLM",
        risk_level="critical",
        recommended_controls=("witness_registration", "incident_review"),
        project_root=tmp_path,
    )
    log = tmp_path / "runtime_state" / "witness_events.jsonl"
    assert log.exists()
    rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 1
    row = rows[0]
    assert row["event_id"] == event_id
    assert row["event_type"] == "shadow_agent.discovered"
    assert row["scan_id"] == "scan-1"
    assert row["environment_id"] == "prod-us-east"
    assert row["agent_id"] == "agent-7"
    assert row["agent_name"] == "Rogue LLM"
    assert row["risk_level"] == "critical"
    assert row["recommended_controls"] == [
        "witness_registration",
        "incident_review",
    ]
    assert row["emitted_by"] == "runtime.discovery.witness_bridge"
    assert row["ticket_ref"] == "WQ-UNI-3147"


def test_emit_discovery_finding_accepts_list_controls(tmp_path: Path) -> None:
    emit_discovery_finding(
        scan_id="s",
        environment_id="e",
        agent_id="a",
        agent_name="n",
        risk_level="high",
        recommended_controls=["a", "b"],
        project_root=tmp_path,
    )
    log = tmp_path / "runtime_state" / "witness_events.jsonl"
    row = json.loads(log.read_text(encoding="utf-8").splitlines()[0])
    assert row["recommended_controls"] == ["a", "b"]


def test_emit_discovery_finding_fails_soft_on_write_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Helper must never raise when the log path is unwritable."""

    def _boom(*a, **kw):  # noqa: ANN001, ANN002, ANN003
        raise OSError("disk full")

    monkeypatch.setattr("builtins.open", _boom)
    # Should NOT raise.
    eid = emit_discovery_finding(
        scan_id="s",
        environment_id="e",
        agent_id="a",
        agent_name="n",
        risk_level="low",
        recommended_controls=(),
        project_root=tmp_path,
    )
    assert isinstance(eid, str) and eid
