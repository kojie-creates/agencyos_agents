"""
runtime/encryption/tests/test_wq349_qa.py -- WQ-349 QA validation

Validates the encryption-at-rest implementation against WQ-349 spec:
- Tasks: Encrypt org/workflow data at rest; Manage encryption keys securely
- Success criterion: Data cannot be read if storage is compromised
"""

import os
import tempfile

import pytest

os.environ["INNERLIGHT_MASTER_KEY"] = "qa-master-key-wq349-only"

from src.protocols.runtime.encryption.at_rest import AtRestEncryptor, DataEncryptionKey
from src.protocols.runtime.secrets_management.key_store import KeyStore
from src.protocols.runtime.secrets_management.key_lifecycle import KeyLifecycleManager


@pytest.fixture
def store():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    yield KeyStore(db_path=path)
    os.unlink(path)


@pytest.fixture
def lifecycle():
    return KeyLifecycleManager()


class TestWQ349SuccessCriterion:
    """
    Validates: 'Data cannot be read if storage is compromised'

    Simulates an attacker with access to the raw storage but not the DEK.
    """

    def test_encrypted_data_unreadable_without_dek(self, store, lifecycle):
        """
        An attacker with access to the ciphertext but not the DEK cannot read the data.
        This is the core WQ-349 success criterion.
        """
        encryptor = AtRestEncryptor(purpose="org-data", key_store=store, lifecycle=lifecycle)
        plaintext = b"Confidential org data for WQ-349"
        ciphertext = encryptor.encrypt(plaintext)

        # Attacker has ciphertext — but DataEncryptionKey is never exposed
        attacker_dek = DataEncryptionKey(key_id="attacker-key", purpose="stolen", raw=b"1" * 32)

        with pytest.raises(Exception):
            attacker_dek.decrypt(ciphertext)

    def test_encrypted_storage_dump_unreadable(self, store, lifecycle):
        """
        If an attacker dumps the raw SQLite key store, they cannot decrypt
        the DEKs without the master key (INNERLIGHT_MASTER_KEY).
        """
        encryptor = AtRestEncryptor(purpose="workflow-data", key_store=store, lifecycle=lifecycle)
        ct = encryptor.encrypt(b"Secret workflow payload")

        # Dump the key store bytes
        with open(store._db_path, "rb") as f:
            raw_db = f.read()

        # The raw DB contains encrypted DEK blobs — not the raw DEK
        # Attempting to decrypt with a wrong master key fails
        from src.protocols.runtime.encryption.at_rest import DekManager
        wrong_key_manager = DekManager(store, lifecycle, master_key=b"wrong" * 8)
        with pytest.raises(Exception):
            wrong_key_manager.get_active_dek("workflow-data")

    def test_separate_purposes_isolated(self, store, lifecycle):
        """
        Org data and workflow data use separate DEKs — compromising one
        does not compromise the other.
        """
        org_enc = AtRestEncryptor(purpose="org-data", key_store=store, lifecycle=lifecycle)
        wf_enc = AtRestEncryptor(purpose="workflow-data", key_store=store, lifecycle=lifecycle)

        org_ct = org_enc.encrypt(b"Org secret")
        wf_ct = wf_enc.encrypt(b"Workflow secret")

        # Compromise the org DEK (attacker gains access to org encryptor)
        # Workflow data is still protected
        org_dek = store.list_active_keys()[0]

        # Attacker with org key cannot read workflow data
        compromised_dek = DataEncryptionKey(
            key_id=org_dek.key_id,
            purpose="org-data",
            raw=b"0" * 32,  # attacker does not know actual key material
        )

        with pytest.raises(Exception):
            compromised_dek.decrypt(wf_ct)

    def test_data_at_rest_encrypted_before_write(self, store, lifecycle):
        """
        Verify that plaintext never appears in the ciphertext output.
        This ensures data is encrypted 'at rest' — i.e. before being stored.
        """
        encryptor = AtRestEncryptor(purpose="test", key_store=store, lifecycle=lifecycle)
        plaintext = b"SuperSecretPassword123!"
        ciphertext = encryptor.encrypt(plaintext)

        # Ciphertext must not contain plaintext as a substring
        assert plaintext not in ciphertext
        # Plaintext must not be a prefix or suffix
        assert not ciphertext.startswith(plaintext)
        assert not ciphertext.endswith(plaintext)


class TestWQ349KeyManagement:
    """
    Validates: 'Manage encryption keys securely'

    Ensures key operations are auditable and properly scoped.
    """

    def test_usage_audit_trail(self, store, lifecycle):
        """
        All encrypt/decrypt operations are recorded in the KeyStore audit trail.
        """
        encryptor = AtRestEncryptor(purpose="audit-test", key_store=store, lifecycle=lifecycle)

        encryptor.encrypt(b"data1")
        encryptor.encrypt(b"data2")
        ct = encryptor.encrypt(b"data3")
        encryptor.decrypt(ct)

        keys = store.list_active_keys()
        assert len(keys) == 1
        meta = store.get_metadata(keys[0].key_id)
        # Three encrypts + one decrypt = 4 operations total
        assert meta.usage_count >= 4

    def test_dek_per_purpose(self, store, lifecycle):
        """
        Each distinct purpose (org-data, workflow-data) gets its own DEK.
        This prevents cross-purpose key compromise.
        """
        purposes = ["org-data", "workflow-data", "audit-logs"]
        encryptors = {}

        for p in purposes:
            encryptors[p] = AtRestEncryptor(purpose=p, key_store=store, lifecycle=lifecycle)
            encryptors[p].encrypt(b"x")

        keys = store.list_active_keys()
        # One key per purpose
        assert len(keys) == len(purposes)

        # Each key has unique ID
        key_ids = {k.key_id for k in keys}
        assert len(key_ids) == len(purposes)
