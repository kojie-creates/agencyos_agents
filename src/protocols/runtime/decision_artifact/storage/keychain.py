"""OS keychain abstraction for LocalReceiptStore.

WQ-UNI-3402. Wraps `keyring` so the store can fetch / store / rotate
database keys on Windows (DPAPI via Credential Locker), macOS (login
keychain) and Linux (Secret Service). A test-only ``InMemoryKeychain``
is provided for unit tests; it is never selected by ``default_keychain``.
"""
from __future__ import annotations

import base64
import sys
from typing import Protocol


SERVICE = "obexgate-receipts"
ACCOUNT_DB_KEY = "db-key"
ACCOUNT_FIELD_ROOT = "field-key-root"


class KeychainUnavailable(RuntimeError):
    """Raised when the platform's keychain backend cannot be reached."""


class KeychainUnsupported(RuntimeError):
    """Raised when the current platform has no supported backend."""


class KeychainBackend(Protocol):
    def get_key(self, service: str, account: str) -> bytes | None: ...
    def set_key(self, service: str, account: str, key: bytes) -> None: ...
    def delete_key(self, service: str, account: str) -> None: ...


class _KeyringBacked:
    """Shared base — uses the `keyring` lib for all three OS backends."""

    def __init__(self) -> None:
        try:
            import keyring  # noqa: F401  (presence check)
        except ImportError as exc:  # pragma: no cover - keyring locked
            raise KeychainUnavailable("keyring not installed") from exc

    def get_key(self, service: str, account: str) -> bytes | None:
        import keyring
        from keyring.errors import KeyringError

        try:
            value = keyring.get_password(service, account)
        except KeyringError as exc:
            raise KeychainUnavailable(str(exc)) from exc
        if value is None:
            return None
        return base64.b64decode(value.encode("ascii"))

    def set_key(self, service: str, account: str, key: bytes) -> None:
        import keyring
        from keyring.errors import KeyringError

        encoded = base64.b64encode(key).decode("ascii")
        try:
            keyring.set_password(service, account, encoded)
        except KeyringError as exc:
            raise KeychainUnavailable(str(exc)) from exc

    def delete_key(self, service: str, account: str) -> None:
        import keyring
        from keyring.errors import KeyringError, PasswordDeleteError

        try:
            keyring.delete_password(service, account)
        except PasswordDeleteError:
            # Idempotent: absent key is not an error.
            return
        except KeyringError as exc:
            raise KeychainUnavailable(str(exc)) from exc


class WindowsKeychain(_KeyringBacked):
    """keyring → Win32CryptoKeyring (Credential Locker, DPAPI-backed)."""


class MacOSKeychain(_KeyringBacked):
    """keyring → macOS Keyring (login.keychain)."""


class LinuxKeychain(_KeyringBacked):
    """keyring → SecretService (libsecret / secret-tool)."""


class InMemoryKeychain:
    """Test-only backend. Holds keys in a dict. Never auto-selected."""

    def __init__(self) -> None:
        self._store: dict[tuple[str, str], bytes] = {}

    def get_key(self, service: str, account: str) -> bytes | None:
        return self._store.get((service, account))

    def set_key(self, service: str, account: str, key: bytes) -> None:
        self._store[(service, account)] = key

    def delete_key(self, service: str, account: str) -> None:
        self._store.pop((service, account), None)


def default_keychain() -> KeychainBackend:
    """Return the platform-appropriate keychain backend.

    Selection by ``sys.platform``. ``InMemoryKeychain`` is never returned.
    """
    plat = sys.platform
    if plat == "win32":
        return WindowsKeychain()
    if plat == "darwin":
        return MacOSKeychain()
    if plat.startswith("linux"):
        return LinuxKeychain()
    raise KeychainUnsupported(f"no keychain backend for platform {plat!r}")
