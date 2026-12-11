"""WQ-SEC-007 -- Custody adapter unit tests.

100% coverage target on runtime.compliance.admissibility.custody sub-package.
Tests use tmp_path fixture; never touch runtime_state/.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, mldsa

from src.protocols.runtime.compliance.admissibility.custody.base import (
    AdapterHealth,
    CustodyAdapter,
    CustodyError,
)
from src.protocols.runtime.compliance.admissibility.custody.software_keystore import (
    KeyNotFoundError,
    SoftwareKeystoreAdapter,
    WITNESS_KEY_ID,
)


# -------------------------------------------------------------------
# Fixtures
# -------------------------------------------------------------------

def _write_pem_key(key, path: Path) -> None:
    """Write a private key as PKCS8 PEM with NoEncryption."""
    pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    path.write_bytes(pem)


@pytest.fixture
def connected_adapter(
    tmp_path: Path,
) -> tuple[SoftwareKeystoreAdapter, ed25519.Ed25519PrivateKey, mldsa.MLDSA65PrivateKey]:
    """Return an adapter with both keys loaded + the key objects for verification."""
    ed_priv = ed25519.Ed25519PrivateKey.generate()
    mldsa_priv = mldsa.MLDSA65PrivateKey.generate()
    _write_pem_key(ed_priv, tmp_path / f"{WITNESS_KEY_ID}.priv")
    _write_pem_key(mldsa_priv, tmp_path / f"{WITNESS_KEY_ID}.mldsa65.priv")
    adapter = SoftwareKeystoreAdapter(tmp_path)
    return adapter, ed_priv, mldsa_priv


# -------------------------------------------------------------------
# REQ-SEC-007-001: CustodyAdapter ABC
# -------------------------------------------------------------------

def test_custody_adapter_is_abc():
    """REQ-SEC-007-001: CustodyAdapter is an ABC with expected abstract methods."""
    assert issubclass(SoftwareKeystoreAdapter, CustodyAdapter)
    # Verify abstract methods are declared
    assert hasattr(CustodyAdapter, "sign_ed25519")
    assert hasattr(CustodyAdapter, "sign_mldsa")
    assert hasattr(CustodyAdapter, "health")
    assert hasattr(CustodyAdapter, "key_id")


# -------------------------------------------------------------------
# REQ-SEC-007-002: sign_ed25519 returns bytes
# -------------------------------------------------------------------

def test_sign_ed25519_returns_bytes(connected_adapter):
    """REQ-SEC-007-002: sign_ed25519 returns raw signature bytes."""
    adapter, _, _ = connected_adapter
    data = b"test payload for ed25519 signing"
    sig = adapter.sign_ed25519(data)
    assert isinstance(sig, bytes)
    assert len(sig) == 64  # Ed25519 signatures are 64 bytes per RFC 8032


# -------------------------------------------------------------------
# REQ-SEC-007-003: sign_mldsa returns bytes
# -------------------------------------------------------------------

def test_sign_mldsa_returns_bytes(connected_adapter):
    """REQ-SEC-007-003: sign_mldsa returns raw signature bytes."""
    adapter, _, _ = connected_adapter
    data = b"test payload for mldsa signing"
    sig = adapter.sign_mldsa(data)
    assert isinstance(sig, bytes)
    # ML-DSA-65 signatures are variable-length but non-empty
    assert len(sig) > 0


# -------------------------------------------------------------------
# REQ-SEC-007-004: health returns correct states
# -------------------------------------------------------------------

def test_health_connected(connected_adapter):
    """REQ-SEC-007-004: health() returns CONNECTED when both keys are present."""
    adapter, _, _ = connected_adapter
    assert adapter.health() == AdapterHealth.CONNECTED


def test_health_degraded_ed25519_only(tmp_path: Path):
    """REQ-SEC-007-004/018: health() DEGRADED when only Ed25519 key is present."""
    ed_priv = ed25519.Ed25519PrivateKey.generate()
    _write_pem_key(ed_priv, tmp_path / f"{WITNESS_KEY_ID}.priv")
    adapter = SoftwareKeystoreAdapter(tmp_path)
    assert adapter.health() == AdapterHealth.DEGRADED


def test_health_degraded_mldsa_only(tmp_path: Path):
    """REQ-SEC-007-004/018: health() DEGRADED when only ML-DSA-65 key is present."""
    mldsa_priv = mldsa.MLDSA65PrivateKey.generate()
    _write_pem_key(mldsa_priv, tmp_path / f"{WITNESS_KEY_ID}.mldsa65.priv")
    adapter = SoftwareKeystoreAdapter(tmp_path)
    assert adapter.health() == AdapterHealth.DEGRADED


def test_health_offline(tmp_path: Path):
    """REQ-SEC-007-004: health() returns OFFLINE when no keys are present."""
    adapter = SoftwareKeystoreAdapter(tmp_path)
    assert adapter.health() == AdapterHealth.OFFLINE


# -------------------------------------------------------------------
# REQ-SEC-007-005: key_id returns stable identifier
# -------------------------------------------------------------------

def test_key_id_returns_wkey_dev_001(connected_adapter):
    """REQ-SEC-007-005: key_id() returns WITNESS_KEY_ID."""
    adapter, _, _ = connected_adapter
    assert adapter.key_id() == "wkey-dev-001"
    assert isinstance(adapter.key_id(), str)


# -------------------------------------------------------------------
# REQ-SEC-007-006: AdapterHealth is str, Enum
# -------------------------------------------------------------------

def test_adapter_health_is_str_enum():
    """REQ-SEC-007-006: AdapterHealth is a (str, Enum) for JSON compat."""
    assert issubclass(AdapterHealth, str)
    assert isinstance(AdapterHealth.CONNECTED, str)
    assert AdapterHealth.CONNECTED == "connected"
    assert AdapterHealth.DEGRADED == "degraded"
    assert AdapterHealth.OFFLINE == "offline"


# -------------------------------------------------------------------
# REQ-SEC-007-007: CustodyError hierarchy
# -------------------------------------------------------------------

def test_custody_error_is_runtime_error():
    """REQ-SEC-007-007: CustodyError is a subclass of RuntimeError."""
    assert issubclass(CustodyError, RuntimeError)


def test_key_not_found_is_custody_error():
    """REQ-SEC-007-007: KeyNotFoundError subclasses CustodyError."""
    assert issubclass(KeyNotFoundError, CustodyError)


# -------------------------------------------------------------------
# REQ-SEC-007-008/009: Adapter loads PEM keys
# -------------------------------------------------------------------

def test_adapter_loads_ed25519_pem(tmp_path: Path):
    """REQ-SEC-007-008: adapter with valid .priv PEM reports CONNECTED."""
    ed_priv = ed25519.Ed25519PrivateKey.generate()
    mldsa_priv = mldsa.MLDSA65PrivateKey.generate()
    _write_pem_key(ed_priv, tmp_path / f"{WITNESS_KEY_ID}.priv")
    _write_pem_key(mldsa_priv, tmp_path / f"{WITNESS_KEY_ID}.mldsa65.priv")
    adapter = SoftwareKeystoreAdapter(tmp_path)
    assert adapter.health() == AdapterHealth.CONNECTED


def test_adapter_loads_mldsa_pem(tmp_path: Path):
    """REQ-SEC-007-009: adapter with valid .mldsa65.priv PEM -> sign_mldsa succeeds."""
    ed_priv = ed25519.Ed25519PrivateKey.generate()
    mldsa_priv = mldsa.MLDSA65PrivateKey.generate()
    _write_pem_key(ed_priv, tmp_path / f"{WITNESS_KEY_ID}.priv")
    _write_pem_key(mldsa_priv, tmp_path / f"{WITNESS_KEY_ID}.mldsa65.priv")
    adapter = SoftwareKeystoreAdapter(tmp_path)
    data = b"mldsa test payload"
    sig = adapter.sign_mldsa(data)
    assert isinstance(sig, bytes)
    assert len(sig) > 0


# -------------------------------------------------------------------
# REQ-SEC-007-010/011: Signatures are verifiable
# -------------------------------------------------------------------

def test_sign_ed25519_verifiable(connected_adapter):
    """REQ-SEC-007-010: sign_ed25519 produces a verifiable Ed25519 signature."""
    adapter, ed_priv, _ = connected_adapter
    data = b"verifiable ed25519 test data"
    sig = adapter.sign_ed25519(data)
    pub = ed_priv.public_key()
    pub.verify(sig, data)  # does not raise if valid


def test_sign_mldsa_verifiable(connected_adapter):
    """REQ-SEC-007-011: sign_mldsa produces a verifiable ML-DSA-65 signature."""
    adapter, _, mldsa_priv = connected_adapter
    data = b"verifiable mldsa test data"
    sig = adapter.sign_mldsa(data)
    pub = mldsa_priv.public_key()
    pub.verify(sig, data)  # does not raise if valid


# -------------------------------------------------------------------
# REQ-SEC-007-012: health() never throws
# -------------------------------------------------------------------

def test_health_never_throws(tmp_path: Path):
    """REQ-SEC-007-012: health() returns OFFLINE, never throws, when keys missing."""
    adapter = SoftwareKeystoreAdapter(tmp_path)
    # Should not raise
    result = adapter.health()
    assert result == AdapterHealth.OFFLINE


def test_health_degraded_ed25519_only_alias(tmp_path: Path):
    """REQ-SEC-007-018 variant: only .priv, no .mldsa65.priv -> DEGRADED."""
    ed_priv = ed25519.Ed25519PrivateKey.generate()
    _write_pem_key(ed_priv, tmp_path / f"{WITNESS_KEY_ID}.priv")
    adapter = SoftwareKeystoreAdapter(tmp_path)
    assert adapter.health() == AdapterHealth.DEGRADED


def test_health_degraded_mldsa_only_alias(tmp_path: Path):
    """REQ-SEC-007-018 variant: only .mldsa65.priv, no .priv -> DEGRADED."""
    mldsa_priv = mldsa.MLDSA65PrivateKey.generate()
    _write_pem_key(mldsa_priv, tmp_path / f"{WITNESS_KEY_ID}.mldsa65.priv")
    adapter = SoftwareKeystoreAdapter(tmp_path)
    assert adapter.health() == AdapterHealth.DEGRADED


# -------------------------------------------------------------------
# REQ-SEC-007-013: Adapter does NOT generate keys
# -------------------------------------------------------------------

def test_adapter_does_not_generate_keys(tmp_path: Path):
    """REQ-SEC-007-013: empty dir -> health OFFLINE, no files created."""
    # Capture files before construction
    files_before = set(tmp_path.iterdir())
    adapter = SoftwareKeystoreAdapter(tmp_path)
    assert adapter.health() == AdapterHealth.OFFLINE
    # No new files
    files_after = set(tmp_path.iterdir())
    assert files_before == files_after


# -------------------------------------------------------------------
# REQ-SEC-007-014: __init__.py re-exports
# -------------------------------------------------------------------

def test_init_re_exports():
    """REQ-SEC-007-014/019: custody __init__.py re-exports expected names."""
    from src.protocols.runtime.compliance.admissibility.custody import (
        AdapterHealth,
        CustodyAdapter,
        CustodyError,
        KeyNotFoundError,
        SoftwareKeystoreAdapter,
    )
    # Verify they are the correct types
    assert CustodyAdapter is not None
    assert issubclass(SoftwareKeystoreAdapter, CustodyAdapter)
    assert isinstance(AdapterHealth.CONNECTED, str)
    assert issubclass(CustodyError, RuntimeError)
    assert issubclass(KeyNotFoundError, CustodyError)


# -------------------------------------------------------------------
# REQ-SEC-007-016/017: sign methods raise KeyNotFoundError when keys absent
# -------------------------------------------------------------------

def test_sign_ed25519_raises_key_not_found(tmp_path: Path):
    """REQ-SEC-007-016: no PEM -> sign_ed25519 raises KeyNotFoundError."""
    adapter = SoftwareKeystoreAdapter(tmp_path)
    with pytest.raises(KeyNotFoundError, match="Ed25519 private key not loaded"):
        adapter.sign_ed25519(b"data")


def test_sign_mldsa_raises_key_not_found(tmp_path: Path):
    """REQ-SEC-007-017: no PEM -> sign_mldsa raises KeyNotFoundError."""
    adapter = SoftwareKeystoreAdapter(tmp_path)
    with pytest.raises(KeyNotFoundError, match="ML-DSA-65 private key not loaded"):
        adapter.sign_mldsa(b"data")


# -------------------------------------------------------------------
# Wrong key type in PEM (isinstance check branches for 100% coverage)
# -------------------------------------------------------------------

def test_wrong_key_type_in_ed25519_pem_degraded(tmp_path: Path):
    """Write ML-DSA-65 PEM to .priv file -> _load_ed25519 CustodyError,
    adapter constructs, health DEGRADED if .mldsa65.priv is valid."""
    # Write ML-DSA-65 key to the .priv file (wrong type)
    mldsa_priv = mldsa.MLDSA65PrivateKey.generate()
    _write_pem_key(mldsa_priv, tmp_path / f"{WITNESS_KEY_ID}.priv")
    # Also write a valid ML-DSA-65 key to the correct file
    mldsa_priv2 = mldsa.MLDSA65PrivateKey.generate()
    _write_pem_key(mldsa_priv2, tmp_path / f"{WITNESS_KEY_ID}.mldsa65.priv")
    adapter = SoftwareKeystoreAdapter(tmp_path)
    assert adapter.health() == AdapterHealth.DEGRADED


def test_wrong_key_type_in_mldsa_pem_degraded(tmp_path: Path):
    """Write Ed25519 PEM to .mldsa65.priv file -> _load_mldsa CustodyError,
    adapter constructs, health DEGRADED if .priv is valid."""
    # Write Ed25519 key to the .mldsa65.priv file (wrong type)
    ed_priv = ed25519.Ed25519PrivateKey.generate()
    _write_pem_key(ed_priv, tmp_path / f"{WITNESS_KEY_ID}.mldsa65.priv")
    # Also write a valid Ed25519 key to the correct file
    ed_priv2 = ed25519.Ed25519PrivateKey.generate()
    _write_pem_key(ed_priv2, tmp_path / f"{WITNESS_KEY_ID}.priv")
    adapter = SoftwareKeystoreAdapter(tmp_path)
    assert adapter.health() == AdapterHealth.DEGRADED
