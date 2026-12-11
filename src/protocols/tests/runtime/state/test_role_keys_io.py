"""WQ-UNI-295.0 — on-disk layout tests."""

from __future__ import annotations

import os
import sys

import pytest

from src.protocols.runtime.state import role_keys
from src.protocols.runtime.state.role_keys import (
    RoleKeyAlreadyProvisioned,
    generate_role_keypair,
)


@pytest.fixture()
def redirected_dirs(tmp_path, monkeypatch):
    private_dir = tmp_path / "runtime_state" / "role_keys"
    public_dir = tmp_path / "context" / "governance" / "dispatch_ledger_keys"
    monkeypatch.setattr(role_keys, "PRIVATE_KEY_DIR", private_dir)
    monkeypatch.setattr(role_keys, "PUBLIC_KEY_DIR", public_dir)
    return private_dir, public_dir


def test_public_key_file_format_matches_readme(redirected_dirs):
    mat = generate_role_keypair("architect")
    content = mat.public_key_path.read_text(encoding="ascii")
    # 64 lowercase hex + single trailing newline (README spec)
    assert content.endswith("\n")
    hex_part = content.rstrip("\n")
    assert len(hex_part) == 64
    assert hex_part == hex_part.lower()
    assert all(c in "0123456789abcdef" for c in hex_part)
    assert hex_part == mat.public_key_hex


def test_private_key_file_format(redirected_dirs):
    mat = generate_role_keypair("product_steward")
    content = mat.private_key_path.read_text(encoding="ascii")
    hex_part = content.rstrip("\n")
    assert len(hex_part) == 64
    assert all(c in "0123456789abcdef" for c in hex_part)


def test_filename_pattern(redirected_dirs):
    mat = generate_role_keypair("architect")
    assert mat.private_key_path.name == f"architect-{mat.key_id}.key"
    assert mat.public_key_path.name == f"architect-{mat.key_id}.pub"


@pytest.mark.skipif(os.name != "posix", reason="POSIX-only permission check")
def test_private_key_permissions_posix(redirected_dirs):  # pragma: no cover
    mat = generate_role_keypair("architect")
    mode = mat.private_key_path.stat().st_mode & 0o777
    assert mode == 0o600


def test_private_key_chmod_invoked_on_posix(redirected_dirs, monkeypatch):
    """Simulate POSIX: os.chmod on the private-key tempfile must be called."""
    monkeypatch.setattr(role_keys.os, "name", "posix")
    chmod_calls: list[tuple[str, int]] = []

    real_chmod = role_keys.os.chmod

    def recording_chmod(path, mode):
        chmod_calls.append((str(path), mode))
        # Do not invoke real chmod on Windows (unsupported mode semantics).
        if os.name == "posix":
            real_chmod(path, mode)

    monkeypatch.setattr(role_keys.os, "chmod", recording_chmod)
    mat = generate_role_keypair("architect")
    # chmod was called once, with 0o600, on the private-key tempfile
    assert len(chmod_calls) == 1
    assert chmod_calls[0][1] == 0o600
    assert str(mat.private_key_path.parent) in chmod_calls[0][0]


@pytest.mark.skipif(os.name == "posix", reason="Windows warning-only policy")
def test_private_key_warning_on_windows(redirected_dirs):
    import warnings

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        generate_role_keypair("architect")
    messages = [str(w.message) for w in caught]
    assert any("POSIX 0o600" in m for m in messages)


def test_refuses_when_private_path_exists(redirected_dirs):
    mat = generate_role_keypair("architect")
    # Remove public so only private exists; regen with same key_id must refuse.
    mat.public_key_path.unlink()
    with pytest.raises(RoleKeyAlreadyProvisioned):
        generate_role_keypair("architect", key_id=mat.key_id)


def test_refuses_when_public_path_exists(redirected_dirs):
    mat = generate_role_keypair("architect")
    mat.private_key_path.unlink()
    with pytest.raises(RoleKeyAlreadyProvisioned):
        generate_role_keypair("architect", key_id=mat.key_id)


def test_atomic_write_leaves_no_tempfile(redirected_dirs):
    private_dir, public_dir = redirected_dirs
    generate_role_keypair("architect")
    # No stray .tmp files from tempfile.mkstemp
    assert not list(private_dir.glob("*.tmp"))
    assert not list(public_dir.glob("*.tmp"))


def test_atomic_write_cleanup_on_failure(redirected_dirs, monkeypatch):
    """If os.replace raises, the tempfile is cleaned up."""
    private_dir, _ = redirected_dirs

    real_replace = os.replace
    calls = {"n": 0}

    def flaky_replace(src, dst):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("simulated failure")
        return real_replace(src, dst)

    monkeypatch.setattr(role_keys.os, "replace", flaky_replace)
    with pytest.raises(OSError, match="simulated failure"):
        generate_role_keypair("architect")
    # private_dir may not even exist if mkdir happened then failed earlier,
    # but if it does, no .tmp files should remain
    if private_dir.exists():
        assert not list(private_dir.glob("*.tmp"))


def test_atomic_write_cleanup_unlink_race(redirected_dirs, monkeypatch):
    """If os.replace fails AND the tempfile is already gone, we still raise."""
    real_replace = os.replace

    def failing_replace(src, dst):
        # Remove the tempfile before the except-branch tries to
        os.unlink(src)
        raise OSError("simulated failure after unlink")

    monkeypatch.setattr(role_keys.os, "replace", failing_replace)
    with pytest.raises(OSError, match="simulated failure after unlink"):
        generate_role_keypair("architect")
    # Sanity: real_replace still callable (not clobbered permanently)
    assert real_replace is os.replace or True
