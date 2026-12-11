"""Tests for runtime/discovery/scanners/cli.py (WQ-UNI-3211)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.protocols.runtime.discovery.scanners import cli as cli_mod
from src.protocols.runtime.discovery.scanners.signatures import registry_fingerprint

FIXTURES = Path(__file__).parent / "fixtures" / "sbom"


def test_cli_exit_0_clean(tmp_path, capsys):
    rc = cli_mod.run(["scan", "--path", str(tmp_path), "--fail-on", "unregistered"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "matches=0" in out


def test_cli_exit_1_unregistered_match(capsys):
    rc = cli_mod.run([
        "scan", "--path", str(FIXTURES / "python"),
        "--fail-on", "unregistered", "--json",
    ])
    assert rc == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["matches"]
    assert payload["registry_version"]
    assert payload["registry_fingerprint"] == registry_fingerprint()


def test_cli_exit_2_scanner_error(monkeypatch, capsys):
    def boom(self, environment_id):
        raise RuntimeError("parse failure")

    monkeypatch.setattr(
        "runtime.discovery.scanners.cli.SbomScanner.scan",
        boom,
    )
    rc = cli_mod.run(["scan", "--path", "/nonexistent", "--json"])
    assert rc == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["errors"]
    assert payload["errors"][0]["kind"] == "sbom_error"


def test_cli_exit_3_registry_staleness(capsys):
    rc = cli_mod.run([
        "scan", "--path", ".", "--registry-fingerprint", "0" * 64, "--json",
    ])
    assert rc == 3
    payload = json.loads(capsys.readouterr().out)
    assert payload["errors"][0]["kind"] == "registry_staleness"


def test_cli_exit_3_registry_staleness_text(capsys):
    rc = cli_mod.run([
        "scan", "--path", ".", "--registry-fingerprint", "0" * 64,
    ])
    assert rc == 3
    err = capsys.readouterr().err
    assert "registry staleness" in err


def test_cli_fail_on_never(tmp_path, capsys):
    rc = cli_mod.run([
        "scan", "--path", str(FIXTURES / "python"),
        "--fail-on", "never",
    ])
    assert rc == 0


def test_cli_fail_on_any(capsys):
    rc = cli_mod.run([
        "scan", "--path", str(FIXTURES / "python"),
        "--fail-on", "any",
    ])
    assert rc == 1


def test_cli_json_output_shape(capsys):
    rc = cli_mod.run([
        "scan", "--path", str(FIXTURES / "python"),
        "--fail-on", "unregistered", "--json",
        "--tenant-id", "t-x",
    ])
    assert rc == 1
    payload = json.loads(capsys.readouterr().out)
    for k in ("scan_id", "tenant_id", "registry_version", "registry_fingerprint", "matches", "errors"):
        assert k in payload
    assert payload["tenant_id"] == "t-x"


def test_cli_text_output_lists_matches(capsys):
    rc = cli_mod.run([
        "scan", "--path", str(FIXTURES / "python"),
        "--fail-on", "unregistered",
    ])
    assert rc == 1
    out = capsys.readouterr().out
    assert "[sbom]" in out


def test_cli_image_path_routes_to_container(monkeypatch, capsys):
    captured = {}

    class _Stub:
        def scan(self, environment_id):
            captured["env"] = environment_id
            return []

    monkeypatch.setattr(
        "runtime.discovery.scanners.cli.ContainerImageScanner",
        lambda scope: _Stub(),
    )
    rc = cli_mod.run(["scan", "--image", "img:1", "--json"])
    assert rc == 0
    assert captured["env"] == "default"


def test_cli_container_error(monkeypatch, capsys):
    class _Boom:
        def scan(self, environment_id):
            raise RuntimeError("image unreachable")

    monkeypatch.setattr(
        "runtime.discovery.scanners.cli.ContainerImageScanner",
        lambda scope: _Boom(),
    )
    rc = cli_mod.run(["scan", "--image", "img:1", "--json"])
    assert rc == 2
    out = json.loads(capsys.readouterr().out)
    assert out["errors"][0]["kind"] == "container_error"


def test_cli_main_invokes_run(monkeypatch):
    captured = {}
    monkeypatch.setattr(cli_mod.sys, "argv", ["cli", "scan", "--path", "."])
    def _fake_run(argv):
        captured["argv"] = argv
        return 0
    monkeypatch.setattr(cli_mod, "run", _fake_run)
    rc = cli_mod.main()
    assert rc == 0
    assert captured["argv"] == ["scan", "--path", "."]


def _planted_agent(agent_name="svc", metadata=None):
    from src.protocols.runtime.discovery.schema import DiscoveredAgent
    return DiscoveredAgent(
        agent_id="planted-1",
        agent_name=agent_name,
        agent_type="llm_dependency",
        discovered_at="2026-07-02T00:00:00+00:00",
        source_provider="sbom",
        endpoint=None,
        metadata=metadata or {},
    )


def test_cli_json_output_redacts_planted_secrets(monkeypatch, capsys):
    """REQ-3563-002: JSON mode redacts metadata secrets before stdout."""
    planted_key = "sk-" + "a" * 24
    planted_akia = "AKIAABCDEFGHIJKLMNOP"
    agent = _planted_agent(
        metadata={
            "api_key": planted_key,
            "note": f"found {planted_akia} in env",
        },
    )
    monkeypatch.setattr(
        "runtime.discovery.scanners.cli.SbomScanner.scan",
        lambda self, environment_id: [agent],
    )
    rc = cli_mod.run(["scan", "--path", ".", "--fail-on", "never", "--json"])
    assert rc == 0
    out = capsys.readouterr().out
    assert planted_key not in out
    assert planted_akia not in out
    payload = json.loads(out)
    meta = payload["matches"][0]["metadata"]
    assert meta["api_key"] == "[REDACTED:key-name]"
    assert meta["note"] == "found [REDACTED:secret-format] in env"


def test_cli_text_output_redacts_planted_secret_in_agent_name(monkeypatch, capsys):
    """REQ-3563-002: human-readable mode redacts agent_name secrets."""
    planted = "sk-" + "b" * 24
    agent = _planted_agent(agent_name=f"svc {planted}")
    monkeypatch.setattr(
        "runtime.discovery.scanners.cli.SbomScanner.scan",
        lambda self, environment_id: [agent],
    )
    rc = cli_mod.run(["scan", "--path", ".", "--fail-on", "never"])
    assert rc == 0
    out = capsys.readouterr().out
    assert planted not in out
    assert "[REDACTED:secret-format]" in out


def test_cli_serialise_match_round_trip():
    from src.protocols.runtime.discovery.schema import DiscoveredAgent
    a = DiscoveredAgent(
        agent_id="x",
        agent_name="n",
        agent_type="t",
        discovered_at="2026-05-08T00:00:00+00:00",
        source_provider="sbom",
        endpoint=None,
        metadata={"k": "v"},
    )
    d = cli_mod._serialise_match(a)
    assert d["agent_id"] == "x"
    assert d["metadata"] == {"k": "v"}
