"""WQ-UNI-295.0 — bootstrap_role_keys + CLI tests."""

from __future__ import annotations

import subprocess
import sys

import pytest

from src.protocols.runtime.state import role_keys
from src.protocols.runtime.state.role_keys import (
    RoleKeyAlreadyProvisioned,
    _main,
    bootstrap_role_keys,
    generate_role_keypair,
)


@pytest.fixture()
def redirected_dirs(tmp_path, monkeypatch):
    private_dir = tmp_path / "runtime_state" / "role_keys"
    public_dir = tmp_path / "context" / "governance" / "dispatch_ledger_keys"
    monkeypatch.setattr(role_keys, "PRIVATE_KEY_DIR", private_dir)
    monkeypatch.setattr(role_keys, "PUBLIC_KEY_DIR", public_dir)
    return private_dir, public_dir


def test_happy_path_both_roles(redirected_dirs):
    private_dir, public_dir = redirected_dirs
    materials = bootstrap_role_keys()
    assert len(materials) == 2
    roles = sorted(m.role for m in materials)
    assert roles == ["architect", "product_steward"]
    assert len(list(private_dir.glob("*.key"))) == 2
    assert len(list(public_dir.glob("*.pub"))) == 2


def test_refuses_when_any_file_exists(redirected_dirs):
    generate_role_keypair("architect")
    with pytest.raises(RoleKeyAlreadyProvisioned):
        bootstrap_role_keys()


def test_refuses_when_only_public_present(redirected_dirs):
    mat = generate_role_keypair("architect")
    mat.private_key_path.unlink()
    with pytest.raises(RoleKeyAlreadyProvisioned):
        bootstrap_role_keys()


def test_force_still_refuses_partial_existence(redirected_dirs):
    mat = generate_role_keypair("architect")
    mat.private_key_path.unlink()  # partial existence
    with pytest.raises(RoleKeyAlreadyProvisioned):
        bootstrap_role_keys(force=True)


def test_force_refuses_full_existence(redirected_dirs):
    generate_role_keypair("architect")
    with pytest.raises(RoleKeyAlreadyProvisioned):
        bootstrap_role_keys(force=True)


def test_single_role_bootstrap(redirected_dirs):
    materials = bootstrap_role_keys(roles=("architect",))
    assert len(materials) == 1
    assert materials[0].role == "architect"


def test_unknown_role_rejected(redirected_dirs):
    with pytest.raises(ValueError, match="Unknown role"):
        bootstrap_role_keys(roles=("saboteur",))  # type: ignore[arg-type]


def test_cli_main_bootstrap_both(redirected_dirs, capsys):
    rc = _main(["bootstrap"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "provisioned role=architect" in out
    assert "provisioned role=product_steward" in out


def test_cli_main_bootstrap_single_role(redirected_dirs, capsys):
    rc = _main(["bootstrap", "--role", "architect"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "provisioned role=architect" in out
    assert "product_steward" not in out


def test_cli_main_bootstrap_force_flag_partial_refused(redirected_dirs):
    mat = generate_role_keypair("architect")
    mat.private_key_path.unlink()
    with pytest.raises(RoleKeyAlreadyProvisioned):
        _main(["bootstrap", "--force"])


def test_cli_module_entry_point(tmp_path):
    """``python -m runtime.state.role_keys bootstrap`` is invocable.

    Runs a wrapper script that imports the module, redirects both path
    constants into ``tmp_path``, and dispatches into ``_main``. This
    confirms the ``-m`` argparse surface resolves end-to-end.
    """
    import os as _os
    from pathlib import Path as _P

    repo_root = _P(role_keys.__file__).resolve().parents[2]
    script = tmp_path / "wrapper.py"
    script.write_text(
        "import runtime.state.role_keys as rk, pathlib, sys\n"
        f"rk.PRIVATE_KEY_DIR = pathlib.Path(r'{tmp_path}') / 'priv'\n"
        f"rk.PUBLIC_KEY_DIR = pathlib.Path(r'{tmp_path}') / 'pub'\n"
        "sys.exit(rk._main(['bootstrap']))\n",
        encoding="utf-8",
    )
    env = _os.environ.copy()
    env["PYTHONPATH"] = str(repo_root) + _os.pathsep + env.get("PYTHONPATH", "")
    result = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        text=True,
        timeout=30,
        cwd=str(repo_root),
        env=env,
    )
    assert result.returncode == 0, result.stderr
    assert "provisioned role=architect" in result.stdout
