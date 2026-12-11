"""WQ-UNI-295.0 — structural isolation between RoleSigner and CryptoSigner."""

from __future__ import annotations

import pytest

from src.protocols.runtime.state import crypto_signer, role_keys
from src.protocols.runtime.state.crypto_signer import CryptoSigner, get_signer
from src.protocols.runtime.state.role_keys import (
    RoleSigner,
    generate_role_keypair,
    get_role_signer,
)


@pytest.fixture()
def redirected_dirs(tmp_path, monkeypatch):
    private_dir = tmp_path / "runtime_state" / "role_keys"
    public_dir = tmp_path / "context" / "governance" / "dispatch_ledger_keys"
    monkeypatch.setattr(role_keys, "PRIVATE_KEY_DIR", private_dir)
    monkeypatch.setattr(role_keys, "PUBLIC_KEY_DIR", public_dir)
    return private_dir, public_dir


def test_role_signer_is_not_crypto_signer():
    assert RoleSigner is not CryptoSigner
    assert not issubclass(RoleSigner, CryptoSigner)
    assert not issubclass(CryptoSigner, RoleSigner)


def test_role_signer_and_crypto_signer_no_shared_base():
    role_bases = set(RoleSigner.__mro__) - {object}
    crypto_bases = set(CryptoSigner.__mro__) - {object}
    assert role_bases.isdisjoint(crypto_bases)


def test_get_signer_and_get_role_signer_return_distinct_types(redirected_dirs):
    generate_role_keypair("architect")
    c = get_signer()
    r = get_role_signer("architect")
    assert type(c) is CryptoSigner
    assert type(r) is RoleSigner
    assert not isinstance(c, RoleSigner)
    assert not isinstance(r, CryptoSigner)


def test_no_module_level_role_signer_singleton():
    """role_keys must not hold a module-level RoleSigner cache."""
    for name in dir(role_keys):
        if name.startswith("_"):
            continue
        obj = getattr(role_keys, name)
        assert not isinstance(obj, RoleSigner), (
            f"role_keys.{name} holds a module-level RoleSigner instance; "
            "design §2 forbids caching at module scope"
        )


def test_role_signers_are_fresh_instances_per_call(redirected_dirs):
    generate_role_keypair("architect")
    r1 = get_role_signer("architect")
    r2 = get_role_signer("architect")
    assert r1 is not r2


def test_crypto_signer_singleton_untouched_by_role_keys(redirected_dirs):
    """Generating role keys must not mutate crypto_signer._signer."""
    before = crypto_signer._signer
    generate_role_keypair("architect")
    get_role_signer("architect")
    after = crypto_signer._signer
    assert before is after
