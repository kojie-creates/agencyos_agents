"""Encryption-mode tests for LocalReceiptStore (WQ-UNI-3402)."""
from __future__ import annotations

import secrets
from pathlib import Path

import pytest

from src.protocols.runtime.decision_artifact.storage import (
    LocalReceipt,
    LocalReceiptStore,
    ReceiptDecision,
    ReceiptStatus,
)
from src.protocols.runtime.decision_artifact.storage.keychain import (
    ACCOUNT_DB_KEY,
    ACCOUNT_FIELD_ROOT,
    SERVICE,
    InMemoryKeychain,
)
from src.protocols.runtime.decision_artifact.storage.sqlite_store import (
    EncryptionUnavailable,
    encryption_mode,
)


def _receipt(rid: str, reason: str = "") -> LocalReceipt:
    return LocalReceipt(
        receipt_id=rid,
        layer_id="local",
        action_hash=f"ah-{rid}",
        action_type="tool",
        decision=ReceiptDecision.allow,
        decision_reason=reason,
        policy_version="v1",
        policy_hash="ph-1",
        evaluator_id="eval-1",
        device_site_id="dev-1",
    )


# ---------------------------------------------------------------- backward compat


def test_plaintext_default_unchanged(tmp_path: Path) -> None:
    store = LocalReceiptStore(tmp_path / "s.db")
    seq, h = store.write_receipt(_receipt("r1", reason="ok"))
    assert seq == 1
    row = store.get_receipt("r1")
    assert row is not None
    assert row["decision_reason"] == "ok"
    assert store.encryption_mode() == "plaintext"
    store.close()


# ---------------------------------------------------------------- encryption_mode pure fn


@pytest.mark.parametrize(
    "key,field_enc,expected",
    [
        (None, False, "plaintext"),
        (None, True, "plaintext"),  # key=None always wins
    ],
)
def test_encryption_mode_pure(key, field_enc, expected) -> None:
    assert encryption_mode(encryption_key=key, field_encryption=field_enc) == expected


def test_encryption_mode_raises_when_no_options() -> None:
    """key supplied, no SQLCipher, no FDE on this host, no per-field → raise."""
    # On this test host we assume no SQLCipher and no FDE-trigger; if either
    # is present this test naturally skips (mode would be sqlcipher / os_fde).
    from src.protocols.runtime.decision_artifact.storage.sqlite_store import sqlcipher_available
    from src.protocols.runtime.decision_artifact.storage.fde_probe import (
        _reset_cache_for_tests,
        os_fde_detected,
    )

    _reset_cache_for_tests()
    if sqlcipher_available() or os_fde_detected():  # pragma: no cover - host-dependent
        pytest.skip("host has SQLCipher or FDE; cannot test raise path")
    with pytest.raises(EncryptionUnavailable):
        encryption_mode(encryption_key=b"k" * 32, field_encryption=False)


# ---------------------------------------------------------------- per-field path


def test_field_encryption_roundtrip(tmp_path: Path, monkeypatch) -> None:
    # Force per-field mode by stubbing capability probes.
    monkeypatch.setattr(
        "runtime.decision_artifact.storage.sqlite_store.sqlcipher_available",
        lambda: False,
    )
    monkeypatch.setattr(
        "runtime.decision_artifact.storage.sqlite_store.os_fde_detected",
        lambda: False,
    )
    kc = InMemoryKeychain()
    kc.set_key(SERVICE, ACCOUNT_DB_KEY, b"k" * 32)
    store = LocalReceiptStore(
        tmp_path / "s.db",
        keychain=kc,
        field_encryption=True,
    )
    assert store.encryption_mode() == "per_field"

    store.write_receipt(_receipt("r1", reason="sensitive-data"))

    # Raw DB row should hold ciphertext bytes for decision_reason.
    raw = store._conn.execute(
        "SELECT decision_reason FROM trust_receipts WHERE receipt_id = ?", ("r1",)
    ).fetchone()
    assert isinstance(raw[0], (bytes, bytearray))
    assert raw[0][:4] == b"PFv1"

    # get_receipt decrypts transparently.
    row = store.get_receipt("r1")
    assert row is not None
    assert row["decision_reason"] == "sensitive-data"
    store.close()


def test_field_encryption_payload_via_transition(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        "runtime.decision_artifact.storage.sqlite_store.sqlcipher_available",
        lambda: False,
    )
    monkeypatch.setattr(
        "runtime.decision_artifact.storage.sqlite_store.os_fde_detected",
        lambda: False,
    )
    kc = InMemoryKeychain()
    kc.set_key(SERVICE, ACCOUNT_DB_KEY, b"k" * 32)
    store = LocalReceiptStore(
        tmp_path / "s.db",
        keychain=kc,
        field_encryption=True,
    )
    store.write_receipt(_receipt("r1", reason="x"))
    # local_provisional → stale via transition_status; records a payload row.
    store.transition_status("r1", ReceiptStatus.stale, reason="aged out")

    raw = store._conn.execute(
        "SELECT payload FROM evidence_queue WHERE receipt_id = ?", ("r1",)
    ).fetchone()
    assert isinstance(raw[0], (bytes, bytearray))
    assert raw[0][:4] == b"PFv1"
    # _effective_status round-trips through decrypt.
    assert store._effective_status("r1") == ReceiptStatus.stale
    store.close()


def test_chain_intact_across_field_encryption(tmp_path: Path, monkeypatch) -> None:
    """Hash chain is over plaintext decision_reason, not ciphertext."""
    monkeypatch.setattr(
        "runtime.decision_artifact.storage.sqlite_store.sqlcipher_available",
        lambda: False,
    )
    monkeypatch.setattr(
        "runtime.decision_artifact.storage.sqlite_store.os_fde_detected",
        lambda: False,
    )
    kc = InMemoryKeychain()
    kc.set_key(SERVICE, ACCOUNT_DB_KEY, b"k" * 32)
    store = LocalReceiptStore(
        tmp_path / "s.db",
        keychain=kc,
        field_encryption=True,
    )
    for i in range(3):
        store.write_receipt(_receipt(f"r{i}", reason=f"reason-{i}"))
    assert store.verify_chain() == []
    store.close()


# ---------------------------------------------------------------- keychain bootstrap


def test_keychain_provisions_db_key_on_first_open(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        "runtime.decision_artifact.storage.sqlite_store.sqlcipher_available",
        lambda: False,
    )
    monkeypatch.setattr(
        "runtime.decision_artifact.storage.sqlite_store.os_fde_detected",
        lambda: True,  # accept os_fde mode so no raise
    )
    kc = InMemoryKeychain()
    assert kc.get_key(SERVICE, ACCOUNT_DB_KEY) is None

    store = LocalReceiptStore(tmp_path / "s.db", keychain=kc)
    assert kc.get_key(SERVICE, ACCOUNT_DB_KEY) is not None
    assert store.encryption_mode() == "os_fde"
    store.close()


def test_field_root_key_persisted_in_keychain(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        "runtime.decision_artifact.storage.sqlite_store.sqlcipher_available",
        lambda: False,
    )
    monkeypatch.setattr(
        "runtime.decision_artifact.storage.sqlite_store.os_fde_detected",
        lambda: False,
    )
    kc = InMemoryKeychain()
    kc.set_key(SERVICE, ACCOUNT_DB_KEY, b"k" * 32)
    LocalReceiptStore(
        tmp_path / "s.db", keychain=kc, field_encryption=True
    ).close()
    assert kc.get_key(SERVICE, ACCOUNT_FIELD_ROOT) is not None


def test_field_encryption_no_keychain_no_key_raises(tmp_path: Path, monkeypatch) -> None:
    from src.protocols.runtime.decision_artifact.storage.sqlite_store import (
        EncryptionUnavailable,
        LocalReceiptStore,
    )

    # Force per-field mode by bypassing encryption_mode (test internal helper)
    # — supply nothing but field_encryption=True, no key, no keychain.
    monkeypatch.setattr(
        "runtime.decision_artifact.storage.sqlite_store.sqlcipher_available",
        lambda: False,
    )
    monkeypatch.setattr(
        "runtime.decision_artifact.storage.sqlite_store.os_fde_detected",
        lambda: False,
    )
    with pytest.raises(EncryptionUnavailable, match="field_encryption=True"):
        LocalReceiptStore(tmp_path / "s.db", field_encryption=True)


def test_rotate_key_rejects_non_sqlcipher_mode(tmp_path: Path) -> None:
    from src.protocols.runtime.decision_artifact.storage.sqlite_store import EncryptionModeError

    store = LocalReceiptStore(tmp_path / "s.db")  # plaintext
    with pytest.raises(EncryptionModeError):
        store.rotate_key(b"n" * 32)
    store.close()


def test_field_root_key_reused_from_keychain(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        "runtime.decision_artifact.storage.sqlite_store.sqlcipher_available",
        lambda: False,
    )
    monkeypatch.setattr(
        "runtime.decision_artifact.storage.sqlite_store.os_fde_detected",
        lambda: False,
    )
    kc = InMemoryKeychain()
    kc.set_key(SERVICE, ACCOUNT_DB_KEY, b"k" * 32)
    preset = b"f" * 32
    kc.set_key(SERVICE, ACCOUNT_FIELD_ROOT, preset)
    store = LocalReceiptStore(
        tmp_path / "s.db", keychain=kc, field_encryption=True
    )
    # Same preset retained, not overwritten.
    assert kc.get_key(SERVICE, ACCOUNT_FIELD_ROOT) == preset
    assert store._field_root_key == preset
    store.close()


def test_field_encryption_with_explicit_key_no_keychain(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        "runtime.decision_artifact.storage.sqlite_store.sqlcipher_available",
        lambda: False,
    )
    monkeypatch.setattr(
        "runtime.decision_artifact.storage.sqlite_store.os_fde_detected",
        lambda: False,
    )
    store = LocalReceiptStore(
        tmp_path / "s.db",
        encryption_key=b"k" * 32,
        field_encryption=True,
    )
    assert store.encryption_mode() == "per_field"
    assert store._field_root_key == b"k" * 32
    store.close()


def test_unavailable_raises_when_no_options(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        "runtime.decision_artifact.storage.sqlite_store.sqlcipher_available",
        lambda: False,
    )
    monkeypatch.setattr(
        "runtime.decision_artifact.storage.sqlite_store.os_fde_detected",
        lambda: False,
    )
    with pytest.raises(EncryptionUnavailable):
        LocalReceiptStore(
            tmp_path / "s.db",
            encryption_key=b"k" * 32,
            field_encryption=False,
        )
