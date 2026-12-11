"""
Shared fixtures for Pre-Dispatch EVF Gate tests (WQ-UNI-295.2 phase 2).

All fixtures route filesystem writes through ``tmp_path`` — production
keys and the real ``runtime_state/dispatch_ledger/ledger.jsonl`` are
never mutated by the suite.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

import pytest

from src.protocols.runtime.state import role_keys as role_keys_mod
from src.protocols.runtime.state.role_keys import bootstrap_role_keys


@pytest.fixture
def isolated_key_dirs(tmp_path: Path, monkeypatch):
    """Redirect role-key directories into tmp_path and bootstrap a fresh
    PS/architect pair. Returns ``(private_dir, public_dir)``."""
    private_dir = tmp_path / "priv"
    public_dir = tmp_path / "pub"
    private_dir.mkdir()
    public_dir.mkdir()
    monkeypatch.setattr(role_keys_mod, "PRIVATE_KEY_DIR", private_dir)
    monkeypatch.setattr(role_keys_mod, "PUBLIC_KEY_DIR", public_dir)
    bootstrap_role_keys(("architect", "product_steward"))
    return private_dir, public_dir


@pytest.fixture
def ephemeral_ledger_path(tmp_path: Path) -> Path:
    return tmp_path / "dispatch_ledger" / "ledger.jsonl"


@pytest.fixture
def populated_genesis(
    isolated_key_dirs, ephemeral_ledger_path, monkeypatch
) -> Path:
    """Run the two-stage signing procedure against ``tmp_path`` key
    material and return the path of the signed ledger."""
    import scripts.sign_genesis_chain as sign_mod

    monkeypatch.setattr(sign_mod, "LEDGER_PATH", ephemeral_ledger_path)
    assert sign_mod._main(
        ["--stage", "meta", "--ledger-path", str(ephemeral_ledger_path)]
    ) == 0
    assert sign_mod._main(
        ["--stage", "main", "--ledger-path", str(ephemeral_ledger_path)]
    ) == 0
    return ephemeral_ledger_path


@pytest.fixture
def audit_log_factory(tmp_path: Path) -> Callable:
    """Construct an ImmutableEventLog rooted under tmp_path."""
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

    counter = {"n": 0}

    def _make():
        counter["n"] += 1
        path = tmp_path / f"audit-{counter['n']}.jsonl"
        return ImmutableEventLog(log_path=path)

    return _make


@pytest.fixture
def compliant_brief_fields() -> dict:
    """Structured fields that satisfy G1 + G2 + G4."""
    return {
        "clean_env_verified": True,
        "clean_env_scope": "branch + sha + venv",
        "coverage_pct": 100,
        "test_files": ["tests/dispatch/gate/test_evaluator.py"],
        "evidence_paths": ["pytest.log"],
    }


COMPLIANT_BRIEF_MARKDOWN = """\
# Sample Brief

## AUTHORITATIVE INPUTS ENUMERATED UP FRONT

| path | purpose |
|---|---|
| runtime/dispatch/gate/gate.py | orchestration |
| tests/dispatch/gate/test_gate_roundtrip.py | round-trip test |

## GROUND TRUTH
Body text.

## JOB
Do the thing.

## ATTESTATION TEMPLATE
Template body.

## READ DISCIPLINE
Only read what is listed.

## DO NOT
- no firewall violations

## DONE WHEN
- tests pass

## §4.5 Step 1
See structured fields.
"""


@pytest.fixture
def compliant_brief(compliant_brief_fields):
    from src.protocols.runtime.dispatch.gate.brief import Brief

    return Brief(
        brief_id="brief-001",
        ticket_id="WQ-UNI-TEST",
        authored_by_role="architect",
        authored_at="2026-04-20T00:00:00+00:00",
        markdown_text=COMPLIANT_BRIEF_MARKDOWN,
        structured_fields=compliant_brief_fields,
    )
