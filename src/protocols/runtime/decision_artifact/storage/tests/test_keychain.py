"""Unit tests for runtime.decision_artifact.storage.keychain."""
from __future__ import annotations

import sys

import pytest

from src.protocols.runtime.decision_artifact.storage import keychain as kc_mod
from src.protocols.runtime.decision_artifact.storage.keychain import (
    InMemoryKeychain,
    KeychainUnsupported,
    LinuxKeychain,
    MacOSKeychain,
    WindowsKeychain,
    default_keychain,
)


def test_inmemory_roundtrip() -> None:
    kc = InMemoryKeychain()
    assert kc.get_key("svc", "acct") is None
    kc.set_key("svc", "acct", b"k0")
    assert kc.get_key("svc", "acct") == b"k0"
    kc.delete_key("svc", "acct")
    assert kc.get_key("svc", "acct") is None
    # idempotent delete
    kc.delete_key("svc", "acct")


def test_default_keychain_selection_windows(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    assert isinstance(default_keychain(), WindowsKeychain)


def test_default_keychain_selection_darwin(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    assert isinstance(default_keychain(), MacOSKeychain)


def test_default_keychain_selection_linux(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    assert isinstance(default_keychain(), LinuxKeychain)


def test_default_keychain_unsupported(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "freebsd")
    with pytest.raises(KeychainUnsupported):
        default_keychain()


def test_keyring_backed_get_set_delete(monkeypatch) -> None:
    """Drive WindowsKeychain through a stubbed keyring module."""
    store: dict[tuple[str, str], str] = {}

    class _StubKeyring:
        @staticmethod
        def get_password(service, account):
            return store.get((service, account))

        @staticmethod
        def set_password(service, account, value):
            store[(service, account)] = value

        @staticmethod
        def delete_password(service, account):
            if (service, account) not in store:
                from keyring.errors import PasswordDeleteError
                raise PasswordDeleteError("missing")
            del store[(service, account)]

    import keyring as real_keyring  # noqa: F401  (ensure import resolves)
    monkeypatch.setattr("keyring.get_password", _StubKeyring.get_password)
    monkeypatch.setattr("keyring.set_password", _StubKeyring.set_password)
    monkeypatch.setattr("keyring.delete_password", _StubKeyring.delete_password)

    backend = WindowsKeychain()
    assert backend.get_key("s", "a") is None
    backend.set_key("s", "a", b"\x00\x01\x02")
    assert backend.get_key("s", "a") == b"\x00\x01\x02"
    backend.delete_key("s", "a")
    assert backend.get_key("s", "a") is None
    # idempotent delete (PasswordDeleteError swallowed)
    backend.delete_key("s", "a")


def test_keyring_get_raises_keychainunavailable(monkeypatch) -> None:
    from keyring.errors import KeyringError

    def _raise(*a, **kw):
        raise KeyringError("backend offline")

    monkeypatch.setattr("keyring.get_password", _raise)
    with pytest.raises(kc_mod.KeychainUnavailable):
        WindowsKeychain().get_key("s", "a")


def test_keyring_set_raises_keychainunavailable(monkeypatch) -> None:
    from keyring.errors import KeyringError

    def _raise(*a, **kw):
        raise KeyringError("backend offline")

    monkeypatch.setattr("keyring.set_password", _raise)
    with pytest.raises(kc_mod.KeychainUnavailable):
        WindowsKeychain().set_key("s", "a", b"k")


def test_keyring_delete_raises_keychainunavailable(monkeypatch) -> None:
    from keyring.errors import KeyringError

    def _raise(*a, **kw):
        raise KeyringError("backend offline")

    monkeypatch.setattr("keyring.delete_password", _raise)
    with pytest.raises(kc_mod.KeychainUnavailable):
        WindowsKeychain().delete_key("s", "a")


def test_constants_exposed() -> None:
    assert kc_mod.SERVICE == "obexgate-receipts"
    assert kc_mod.ACCOUNT_DB_KEY == "db-key"
    assert kc_mod.ACCOUNT_FIELD_ROOT == "field-key-root"
