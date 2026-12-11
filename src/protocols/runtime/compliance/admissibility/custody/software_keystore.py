"""WQ-SEC-007 -- Software keystore custody adapter.

Concrete CustodyAdapter that loads Ed25519 and ML-DSA-65 private keys
from PEM files on disk. Functionally equivalent to what witness_keys.py
does today, behind the CustodyAdapter interface.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, mldsa

from src.protocols.runtime.compliance.admissibility.custody.base import (
    AdapterHealth,
    CustodyAdapter,
    CustodyError,
)

WITNESS_KEY_ID = "wkey-dev-001"


class KeyNotFoundError(CustodyError):
    """Raised when a PEM key file is missing or unreadable."""


class SoftwareKeystoreAdapter(CustodyAdapter):
    """Loads Witness signing keys from PEM files on disk.

    Constructor accepts a `key_dir` path. On construction, attempts to
    load both Ed25519 and ML-DSA-65 private keys from the expected PEM
    filenames:

        {key_dir}/{WITNESS_KEY_ID}.priv       -- Ed25519 PKCS8 private key
        {key_dir}/{WITNESS_KEY_ID}.mldsa65.priv -- ML-DSA-65 PKCS8 private key

    If either file is missing, construction succeeds but `health()`
    reports DEGRADED or OFFLINE depending on which keys are absent.
    Signing methods raise `KeyNotFoundError` when the required key
    is not loaded.

    This adapter does NOT generate keys. Key generation is WQ-SEC-005.
    PEM files must exist before the adapter is constructed, or must be
    created externally (e.g., by witness_keys.py or by the SEC-005
    key-generation tooling).
    """

    def __init__(self, key_dir: Path) -> None:
        self._key_dir = key_dir
        self._key_id: str = WITNESS_KEY_ID

        self._ed25519_key: Optional[ed25519.Ed25519PrivateKey] = None
        self._mldsa_key: Optional[mldsa.MLDSA65PrivateKey] = None

        self._load_keys()

    # -- private load helpers --

    def _load_keys(self) -> None:
        """Attempt to load both keys. Individual load failures are stored
        as None; the adapter remains constructable so health() can report
        which keys are missing."""
        try:
            self._ed25519_key = self._load_ed25519()
        except (FileNotFoundError, CustodyError):
            self._ed25519_key = None

        try:
            self._mldsa_key = self._load_mldsa()
        except (FileNotFoundError, CustodyError):
            self._mldsa_key = None

    def _load_ed25519(self) -> ed25519.Ed25519PrivateKey:
        priv_path = self._key_dir / f"{WITNESS_KEY_ID}.priv"
        if not priv_path.exists():
            raise FileNotFoundError(f"Ed25519 private key not found: {priv_path}")
        priv_bytes = priv_path.read_bytes()
        key = serialization.load_pem_private_key(priv_bytes, password=None)
        if not isinstance(key, ed25519.Ed25519PrivateKey):
            raise CustodyError(
                f"Key at {priv_path} is not an Ed25519 private key"
            )
        return key

    def _load_mldsa(self) -> mldsa.MLDSA65PrivateKey:
        priv_path = self._key_dir / f"{WITNESS_KEY_ID}.mldsa65.priv"
        if not priv_path.exists():
            raise FileNotFoundError(f"ML-DSA-65 private key not found: {priv_path}")
        priv_bytes = priv_path.read_bytes()
        key = serialization.load_pem_private_key(priv_bytes, password=None)
        if not isinstance(key, mldsa.MLDSA65PrivateKey):
            raise CustodyError(
                f"Key at {priv_path} is not an ML-DSA-65 private key"
            )
        return key

    # -- CustodyAdapter interface --

    def sign_ed25519(self, data: bytes) -> bytes:
        key = self._ed25519_key
        if key is None:
            raise KeyNotFoundError("Ed25519 private key not loaded")
        return key.sign(data)

    def sign_mldsa(self, data: bytes) -> bytes:
        key = self._mldsa_key
        if key is None:
            raise KeyNotFoundError("ML-DSA-65 private key not loaded")
        return key.sign(data)

    def health(self) -> AdapterHealth:
        ed_ok = self._ed25519_key is not None
        mldsa_ok = self._mldsa_key is not None
        if ed_ok and mldsa_ok:
            return AdapterHealth.CONNECTED
        if ed_ok or mldsa_ok:
            return AdapterHealth.DEGRADED
        return AdapterHealth.OFFLINE

    def key_id(self) -> str:
        return self._key_id
