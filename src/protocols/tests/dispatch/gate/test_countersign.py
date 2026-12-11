"""
WQ-UNI-295.2 §7.5 — genesis countersignature script.

Per design:
  - Happy path: PS signs G-meta, architect signs G1..G7, all 8 entries
    chain-verify.
  - Missing key → RoleKeyNotProvisioned.
  - Wrong-stage invocation refuses (main before meta).
  - Idempotency: re-run after partial completion refuses.

All tests use tmp_path + test-only keypairs by monkeypatching
:data:`runtime.state.role_keys.PRIVATE_KEY_DIR` /
:data:`runtime.state.role_keys.PUBLIC_KEY_DIR` so on-disk production
keys are never touched.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.protocols.runtime.dispatch.ledger.chain import verify_entry
from src.protocols.runtime.dispatch.ledger.store import DispatchLedgerStore
from src.protocols.runtime.state import role_keys as role_keys_mod
from src.protocols.runtime.state.role_keys import RoleKeyNotProvisioned, bootstrap_role_keys


@pytest.fixture
def isolated_keys(tmp_path: Path, monkeypatch):
    priv = tmp_path / "priv"
    pub = tmp_path / "pub"
    priv.mkdir()
    pub.mkdir()
    monkeypatch.setattr(role_keys_mod, "PRIVATE_KEY_DIR", priv)
    monkeypatch.setattr(role_keys_mod, "PUBLIC_KEY_DIR", pub)
    return priv, pub


@pytest.fixture
def isolated_ledger(tmp_path: Path, monkeypatch):
    ledger = tmp_path / "ledger.jsonl"
    import scripts.sign_genesis_chain as sign_mod

    monkeypatch.setattr(sign_mod, "LEDGER_PATH", ledger)
    return ledger


def test_happy_path_full_chain(isolated_keys, isolated_ledger):
    import scripts.sign_genesis_chain as sign_mod

    bootstrap_role_keys(("architect", "product_steward"))

    assert sign_mod._main(["--stage", "meta", "--ledger-path", str(isolated_ledger)]) == 0
    assert sign_mod._main(["--stage", "main", "--ledger-path", str(isolated_ledger)]) == 0

    store = DispatchLedgerStore(log_path=isolated_ledger)
    entries = store.get_entries()
    assert [e["invariant_id"] for e in entries] == [
        "G-meta", "G1", "G2", "G3", "G4", "G5", "G6", "G7",
    ]

    prev = None
    for e in entries:
        ok, failures = verify_entry(e, prev)
        assert ok, f"{e['invariant_id']}: {failures}"
        prev = e["entry_hash"]


def test_meta_signed_by_ps_main_signed_by_architect(
    isolated_keys, isolated_ledger
):
    """Witness tetrad: G-meta→PS; G1..G7→architect (distinct keys)."""
    import scripts.sign_genesis_chain as sign_mod

    bootstrap_role_keys(("architect", "product_steward"))
    sign_mod._main(["--stage", "meta", "--ledger-path", str(isolated_ledger)])
    sign_mod._main(["--stage", "main", "--ledger-path", str(isolated_ledger)])

    store = DispatchLedgerStore(log_path=isolated_ledger)
    entries = {e["invariant_id"]: e for e in store.get_entries()}

    ps_signer = role_keys_mod.get_role_signer("product_steward")
    architect_signer = role_keys_mod.get_role_signer("architect")

    assert entries["G-meta"]["public_key"] == ps_signer.public_key_hex
    for gid in ("G1", "G2", "G3", "G4", "G5", "G6", "G7"):
        assert entries[gid]["public_key"] == architect_signer.public_key_hex

    # Authors (created_by) are all PS.
    for e in entries.values():
        assert e["created_by"]["role"] == "product_steward"
        assert e["created_by"]["public_key"] == ps_signer.public_key_hex


def test_missing_architect_key_raises(isolated_keys, isolated_ledger):
    import scripts.sign_genesis_chain as sign_mod

    # Only PS; architect absent.
    bootstrap_role_keys(("product_steward",))
    sign_mod._main(["--stage", "meta", "--ledger-path", str(isolated_ledger)])

    with pytest.raises(RoleKeyNotProvisioned):
        sign_mod._main(["--stage", "main", "--ledger-path", str(isolated_ledger)])


def test_missing_ps_key_raises(isolated_keys, isolated_ledger):
    import scripts.sign_genesis_chain as sign_mod

    bootstrap_role_keys(("architect",))
    with pytest.raises(RoleKeyNotProvisioned):
        sign_mod._main(["--stage", "meta", "--ledger-path", str(isolated_ledger)])


def test_main_before_meta_refuses(isolated_keys, isolated_ledger):
    import scripts.sign_genesis_chain as sign_mod

    bootstrap_role_keys(("architect", "product_steward"))
    with pytest.raises(SystemExit, match="G-meta is not yet signed"):
        sign_mod._main(["--stage", "main", "--ledger-path", str(isolated_ledger)])


def test_meta_rerun_refuses(isolated_keys, isolated_ledger):
    import scripts.sign_genesis_chain as sign_mod

    bootstrap_role_keys(("architect", "product_steward"))
    sign_mod._main(["--stage", "meta", "--ledger-path", str(isolated_ledger)])
    with pytest.raises(SystemExit, match="already present"):
        sign_mod._main(["--stage", "meta", "--ledger-path", str(isolated_ledger)])


def test_main_rerun_refuses_after_partial_completion(
    isolated_keys, isolated_ledger
):
    import scripts.sign_genesis_chain as sign_mod

    bootstrap_role_keys(("architect", "product_steward"))
    sign_mod._main(["--stage", "meta", "--ledger-path", str(isolated_ledger)])
    sign_mod._main(["--stage", "main", "--ledger-path", str(isolated_ledger)])
    with pytest.raises(SystemExit, match="already present"):
        sign_mod._main(["--stage", "main", "--ledger-path", str(isolated_ledger)])


def test_cli_rejects_unknown_stage(isolated_keys, isolated_ledger):
    import scripts.sign_genesis_chain as sign_mod

    with pytest.raises(SystemExit):
        sign_mod._main(
            ["--stage", "bogus", "--ledger-path", str(isolated_ledger)]
        )
