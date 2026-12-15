"""
runtime/encryption/tests/test_at_rest.py -- WQ-349

Tests for encryption-at-rest using AES-256-GCM and DEK management.
"""

import os
import tempfile

import pytest

os.environ["INNERLIGHT_MASTER_KEY"] = "test-master-key-for-wq349-at-rest-tests-only"

from src.protocols.runtime.encryption.at_rest import (
    AtRestEncryptor,
    DataEncryptionKey,
    DekManager,
    EncryptionError,
)
from src.protocols.runtime.secrets_management.key_store import KeyStore
from src.protocols.runtime.secrets_management.key_lifecycle import KeyLifecycleManager


@pytest.fixture
def store():
    """File-backed KeyStore to avoid :memory: isolation issues."""
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    yield KeyStore(db_path=path)
    os.unlink(path)


@pytest.fixture
def lifecycle():
    return KeyLifecycleManager()


@pytest.fixture
def master_key():
    return b"0" * 32


class TestDataEncryptionKey:
    """Unit tests for DataEncryptionKey encrypt/decrypt."""

    def test_encrypt_decrypt_roundtrip(self):
        """Raw DEK can encrypt and decrypt a payload correctly."""
        key = DataEncryptionKey(key_id="test-key", purpose="test", raw=b"0" * 32)
        plaintext = b"Hello, World!"
        ciphertext = key.encrypt(plaintext)
        decrypted = key.decrypt(ciphertext)
        assert decrypted == plaintext

    def test_encrypt_produces_nonce_prefix(self):
        """Encrypt prepends a 12-byte nonce to the ciphertext."""
        key = DataEncryptionKey(key_id="test-key", purpose="test", raw=b"0" * 32)
        ciphertext = key.encrypt(b"data")
        assert len(ciphertext) == 12 + 16 + len(b"data")

    def test_decrypt_wrong_key_fails(self):
        """Decryption with the wrong key raises an exception."""
        key1 = DataEncryptionKey(key_id="key1", purpose="test", raw=b"0" * 32)
        key2 = DataEncryptionKey(key_id="key2", purpose="test", raw=b"1" * 32)
        ciphertext = key1.encrypt(b"secret")
        with pytest.raises(Exception):
            key2.decrypt(ciphertext)

    def test_tampered_ciphertext_fails(self):
        """Tampering with ciphertext causes decryption to raise."""
        key = DataEncryptionKey(key_id="test-key", purpose="test", raw=b"0" * 32)
        ciphertext = key.encrypt(b"data")
        tampered = bytearray(ciphertext)
        tampered[20] ^= 0xFF
        with pytest.raises(Exception):
            key.decrypt(bytes(tampered))


class TestDekManager:
    """Unit tests for DEK creation and retrieval."""

    def test_get_or_create_dek_creates_new(self, store, lifecycle, master_key):
        """First call creates a new DEK and stores it."""
        manager = DekManager(store, lifecycle, master_key=master_key)

        key, raw = manager.get_or_create_dek("test-purpose")

        assert key.key_type == "symmetric"
        assert len(raw) == 32
        assert key.state.value == "active"

    def test_get_or_create_dek_returns_same_dek(self, store, lifecycle, master_key):
        """Multiple calls return the same DEK."""
        manager = DekManager(store, lifecycle, master_key=master_key)

        key1, raw1 = manager.get_or_create_dek("test-purpose")
        key2, raw2 = manager.get_or_create_dek("test-purpose")

        assert key1.key_id == key2.key_id
        assert raw1 == raw2

    def test_get_active_dek_returns_none_when_not_found(self, store, lifecycle, master_key):
        """get_active_dek returns None for unknown purpose."""
        manager = DekManager(store, lifecycle, master_key=master_key)

        result = manager.get_active_dek("nonexistent")

        assert result is None


class TestAtRestEncryptor:
    """Integration tests for AtRestEncryptor."""

    def test_encrypt_decrypt_roundtrip(self, store, lifecycle):
        """AtRestEncryptor roundtrips data correctly."""
        encryptor = AtRestEncryptor(
            purpose="test-org",
            key_store=store,
            lifecycle=lifecycle,
        )

        plaintext = b"Confidential org data"
        ciphertext = encryptor.encrypt(plaintext)
        decrypted = encryptor.decrypt(ciphertext)

        assert decrypted == plaintext
        assert ciphertext != plaintext

    def test_encrypt_different_each_time(self, store, lifecycle):
        """Each encryption produces different ciphertext (random nonce)."""
        encryptor = AtRestEncryptor(
            purpose="test-org",
            key_store=store,
            lifecycle=lifecycle,
        )

        ct1 = encryptor.encrypt(b"same data")
        ct2 = encryptor.encrypt(b"same data")

        assert ct1 != ct2

    def test_record_usage_on_encrypt(self, store, lifecycle):
        """encrypt() records a usage event."""
        encryptor = AtRestEncryptor(
            purpose="test-org",
            key_store=store,
            lifecycle=lifecycle,
        )

        encryptor.encrypt(b"data")

        keys = store.list_active_keys()
        assert len(keys) == 1
        meta = store.get_metadata(keys[0].key_id)
        assert meta is not None
        assert meta.last_operation == "encrypt"

    def test_record_usage_on_decrypt(self, store, lifecycle):
        """decrypt() records a usage event."""
        encryptor = AtRestEncryptor(
            purpose="test-org",
            key_store=store,
            lifecycle=lifecycle,
        )

        ct = encryptor.encrypt(b"data")
        encryptor.decrypt(ct)

        keys = store.list_active_keys()
        meta = store.get_metadata(keys[0].key_id)
        assert meta is not None
        assert meta.last_operation == "decrypt"

    def test_master_key_not_set_raises(self, store, lifecycle):
        """Missing INNERLIGHT_MASTER_KEY raises EncryptionError on init."""
        env_backup = os.environ.get("INNERLIGHT_MASTER_KEY")
        try:
            if "INNERLIGHT_MASTER_KEY" in os.environ:
                del os.environ["INNERLIGHT_MASTER_KEY"]
            with pytest.raises(EncryptionError, match="INNERLIGHT_MASTER_KEY"):
                DekManager(store, lifecycle)
        finally:
            if env_backup:
                os.environ["INNERLIGHT_MASTER_KEY"] = env_backup

    def test_workflow_data_purpose(self, store, lifecycle):
        """Separate purposes maintain distinct DEKs."""
        org_enc = AtRestEncryptor(purpose="org-data", key_store=store, lifecycle=lifecycle)
        wf_enc = AtRestEncryptor(purpose="workflow-data", key_store=store, lifecycle=lifecycle)

        org_ct = org_enc.encrypt(b"org secret")
        wf_ct = wf_enc.encrypt(b"workflow secret")

        assert org_enc.decrypt(org_ct) == b"org secret"
        assert wf_enc.decrypt(wf_ct) == b"workflow secret"

        # Org key cannot decrypt workflow data
        with pytest.raises(Exception):
            org_enc.decrypt(wf_ct)


class TestMasterKeyDerivation:
    """Tests confirming HKDF is used for master key derivation (WQ-UNI-065)."""

    def test_master_key_uses_hkdf_not_sha256(self, store, lifecycle):
        """_load_master_key() must derive via HKDF, not raw sha256."""
        import hashlib
        from cryptography.hazmat.primitives.hashes import SHA256
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF

        raw = "test-master-key-for-wq349-at-rest-tests-only"
        os.environ["INNERLIGHT_MASTER_KEY"] = raw

        # Compute what a bare sha256 hash would produce
        sha256_result = hashlib.sha256(raw.encode()).digest()

        # Compute what HKDF should produce
        hkdf = HKDF(
            algorithm=SHA256(),
            length=32,
            salt=None,
            info=b"innerlight-at-rest-master-key",
        )
        hkdf_result = hkdf.derive(raw.encode())

        # They must differ — HKDF provides domain separation
        assert hkdf_result != sha256_result

        # Confirm the DekManager actually produces the HKDF-derived key
        manager = DekManager(store, lifecycle)
        assert manager._master_key == hkdf_result
        assert manager._master_key != sha256_result

    def test_hkdf_derived_key_is_32_bytes(self, store, lifecycle):
        """HKDF-derived master key is exactly 32 bytes (AES-256)."""
        manager = DekManager(store, lifecycle)
        assert len(manager._master_key) == 32

    def test_hkdf_is_deterministic(self, store, lifecycle):
        """Same env var always yields the same derived key."""
        manager1 = DekManager(store, lifecycle)
        manager2 = DekManager(store, lifecycle)
        assert manager1._master_key == manager2._master_key
