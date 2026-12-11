"""WQ-UNI-295.0 — generate_role_keypair tests."""

from __future__ import annotations

import pytest

from src.protocols.runtime.state import role_keys
from src.protocols.runtime.state.role_keys import (
    RoleKeypairMaterial,
    generate_role_keypair,
)


@pytest.fixture()
def redirected_dirs(tmp_path, monkeypatch):
    private_dir = tmp_path / "runtime_state" / "role_keys"
    public_dir = tmp_path / "context" / "governance" / "dispatch_ledger_keys"
    monkeypatch.setattr(role_keys, "PRIVATE_KEY_DIR", private_dir)
    monkeypatch.setattr(role_keys, "PUBLIC_KEY_DIR", public_dir)
    return private_dir, public_dir


def test_random_path_generates_distinct_keys(redirected_dirs):
    a = generate_role_keypair("architect")
    # Remove files so a second random call for same role is allowed
    a.private_key_path.unlink()
    a.public_key_path.unlink()
    b = generate_role_keypair("architect")
    assert a.public_key_hex != b.public_key_hex


def test_seed_deterministic_path(redirected_dirs):
    seed = b"\x11" * 32
    mat = generate_role_keypair("product_steward", seed=seed)
    assert isinstance(mat, RoleKeypairMaterial)
    assert len(mat.public_key_hex) == 64
    assert all(c in "0123456789abcdef" for c in mat.public_key_hex)
    # Re-derive via deterministic seed after cleanup — same public key
    mat.private_key_path.unlink()
    mat.public_key_path.unlink()
    mat2 = generate_role_keypair("product_steward", seed=seed)
    assert mat2.public_key_hex == mat.public_key_hex


def test_seed_length_rejected(redirected_dirs):
    with pytest.raises(ValueError, match="32 bytes"):
        generate_role_keypair("architect", seed=b"\x00" * 31)
    with pytest.raises(ValueError, match="32 bytes"):
        generate_role_keypair("architect", seed=b"\x00" * 33)


def test_seed_wrong_type_rejected(redirected_dirs):
    with pytest.raises(ValueError, match="32 bytes"):
        generate_role_keypair("architect", seed="not-bytes")  # type: ignore[arg-type]


def test_unknown_role_rejected(redirected_dirs):
    with pytest.raises(ValueError, match="Unknown role"):
        generate_role_keypair("saboteur")  # type: ignore[arg-type]


def test_key_id_default_is_first_8_hex_lowercase(redirected_dirs):
    mat = generate_role_keypair("architect")
    assert mat.key_id == mat.public_key_hex[:8].lower()
    assert len(mat.key_id) == 8


def test_key_id_override(redirected_dirs):
    mat = generate_role_keypair("architect", key_id="CUSTOM01")
    assert mat.key_id == "custom01"
    assert mat.private_key_path.name == "architect-custom01.key"
    assert mat.public_key_path.name == "architect-custom01.pub"


def test_material_fields_shape(redirected_dirs):
    private_dir, public_dir = redirected_dirs
    mat = generate_role_keypair("architect")
    assert mat.role == "architect"
    assert mat.private_key_path.parent == private_dir
    assert mat.public_key_path.parent == public_dir
    assert mat.private_key_path.name == f"architect-{mat.key_id}.key"
    assert mat.public_key_path.name == f"architect-{mat.key_id}.pub"
