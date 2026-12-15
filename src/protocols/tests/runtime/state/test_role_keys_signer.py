"""WQ-UNI-295.0 — RoleSigner round-trip + accessor tests."""

from __future__ import annotations

import pytest

from src.protocols.runtime.state import role_keys
from src.protocols.runtime.state.crypto_signer import CryptoSigner
from src.protocols.runtime.state.role_keys import (
    RoleKeyNotProvisioned,
    RoleSigner,
    generate_role_keypair,
    get_role_signer,
    role_key_provisioned,
)


@pytest.fixture()
def redirected_dirs(tmp_path, monkeypatch):
    private_dir = tmp_path / "runtime_state" / "role_keys"
    public_dir = tmp_path / "context" / "governance" / "dispatch_ledger_keys"
    monkeypatch.setattr(role_keys, "PRIVATE_KEY_DIR", private_dir)
    monkeypatch.setattr(role_keys, "PUBLIC_KEY_DIR", public_dir)
    return private_dir, public_dir


def test_sign_verify_round_trip(redirected_dirs):
    mat = generate_role_keypair("architect")
    signer = get_role_signer("architect")
    assert isinstance(signer, RoleSigner)
    assert signer.role == "architect"
    assert signer.key_id == mat.key_id
    assert signer.public_key_hex == mat.public_key_hex

    payload = b'{"genesis":"entry"}'
    sig = signer.sign(payload)
    assert len(sig) == 128
    ok, err = CryptoSigner.verify(mat.public_key_hex, sig, payload)
    assert ok is True
    assert err is None


def test_sign_produces_128_hex(redirected_dirs):
    generate_role_keypair("product_steward")
    signer = get_role_signer("product_steward")
    sig = signer.sign(b"payload")
    assert len(sig) == 128
    assert all(c in "0123456789abcdef" for c in sig)


def test_not_provisioned_raises(redirected_dirs):
    with pytest.raises(RoleKeyNotProvisioned) as exc_info:
        get_role_signer("architect")
    assert exc_info.value.role == "architect"


def test_not_provisioned_when_only_private_present(redirected_dirs):
    mat = generate_role_keypair("architect")
    mat.public_key_path.unlink()
    with pytest.raises(RoleKeyNotProvisioned):
        get_role_signer("architect")


def test_not_provisioned_when_only_public_present(redirected_dirs):
    mat = generate_role_keypair("architect")
    mat.private_key_path.unlink()
    with pytest.raises(RoleKeyNotProvisioned):
        get_role_signer("architect")


def test_unknown_role_rejected(redirected_dirs):
    with pytest.raises(ValueError, match="Unknown role"):
        get_role_signer("saboteur")  # type: ignore[arg-type]


def test_role_key_provisioned_false_initially(redirected_dirs):
    assert role_key_provisioned("architect") is False
    assert role_key_provisioned("product_steward") is False


def test_role_key_provisioned_true_after_generate(redirected_dirs):
    generate_role_keypair("architect")
    assert role_key_provisioned("architect") is True
    assert role_key_provisioned("product_steward") is False


def test_role_key_provisioned_rejects_unknown_role(redirected_dirs):
    with pytest.raises(ValueError, match="Unknown role"):
        role_key_provisioned("ghost")  # type: ignore[arg-type]


def test_signature_mismatch_across_roles(redirected_dirs):
    """Signature from one role must not verify against the other's public key."""
    mat_arch = generate_role_keypair("architect")
    mat_ps = generate_role_keypair("product_steward")
    signer = get_role_signer("architect")
    sig = signer.sign(b"hello")
    ok, _ = CryptoSigner.verify(mat_ps.public_key_hex, sig, b"hello")
    assert ok is False
    ok, _ = CryptoSigner.verify(mat_arch.public_key_hex, sig, b"hello")
    assert ok is True
