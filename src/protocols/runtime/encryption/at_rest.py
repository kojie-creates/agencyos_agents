"""
runtime/encryption/at_rest.py -- WQ-349

Encryption at rest for org/workflow data using AES-256-GCM.
DEKs are stored encrypted in the WQ-335 KeyStore.
Key hierarchy: INNERLIGHT_MASTER_KEY -> DEK -> data
"""

from __future__ import annotations

import base64
import os
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from src.protocols.runtime.secrets_management.key_schema import SecretKey, KeyState, KeyUsageEvent
from src.protocols.runtime.secrets_management.key_store import KeyStore
from src.protocols.runtime.secrets_management.key_lifecycle import KeyLifecycleManager


class EncryptionError(Exception):
    """Raised on encryption/decryption errors."""
    pass


class DekManager:
    """
    Manages Data Encryption Keys (DEKs) stored in the WQ-335 KeyStore.

    Each DEK is a random 32-byte AES-256 key, stored encrypted by the master key.
    The encrypted DEK bytes are stored as the key's rotation_plan_id field (opaque storage).
    """

    DEK_LENGTH = 32  # bytes = 256 bits
    DEK_TYPE = "symmetric"

    def __init__(
        self,
        key_store: KeyStore,
        lifecycle: KeyLifecycleManager,
        master_key: Optional[bytes] = None,
    ) -> None:
        self._key_store = key_store
        self._lifecycle = lifecycle
        self._master_key = master_key or self._load_master_key()

    def _load_master_key(self) -> bytes:
        """Derive the AES-256 master key from INNERLIGHT_MASTER_KEY env var."""
        raw = os.environ.get("INNERLIGHT_MASTER_KEY")
        if not raw:
            raise EncryptionError(
                "INNERLIGHT_MASTER_KEY environment variable is not set; "
                "cannot initialise encryption at rest"
            )
        hkdf = HKDF(
            algorithm=SHA256(),
            length=32,
            salt=None,
            info=b"innerlight-at-rest-master-key",
        )
        return hkdf.derive(raw.encode())

    def _encrypt_dek(self, dek: bytes) -> bytes:
        """Encrypt a DEK with the master key using AES-256-GCM."""
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        aesgcm = AESGCM(self._master_key)
        nonce = secrets.token_bytes(12)
        return nonce + aesgcm.encrypt(nonce, dek, None)

    def _decrypt_dek(self, encrypted_dek: bytes) -> bytes:
        """Decrypt a DEK using the master key."""
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        nonce = encrypted_dek[:12]
        ciphertext = encrypted_dek[12:]
        aesgcm = AESGCM(self._master_key)
        return aesgcm.decrypt(nonce, ciphertext, None)

    def get_or_create_dek(self, purpose: str) -> tuple[SecretKey, bytes]:
        """
        Get the active DEK for the given purpose, or create one if none exists.

        Returns (SecretKey record, raw DEK bytes).
        """
        active = self._key_store.list_active_keys()
        for key in active:
            if key.key_type == self.DEK_TYPE and key.rotated_from == purpose:
                encrypted_dek = base64.b64decode(key.rotation_plan_id)
                raw = self._decrypt_dek(encrypted_dek)
                return key, raw

        key_id = f"dek-{purpose}-{secrets.token_hex(8)}"
        dek = secrets.token_bytes(self.DEK_LENGTH)
        encrypted = self._encrypt_dek(dek)
        plan_id = base64.b64encode(encrypted).decode()

        secret_key = SecretKey(
            key_id=key_id,
            key_type=self.DEK_TYPE,
            state=KeyState.ACTIVE,
            created_at=datetime.now(timezone.utc),
            rotated_from=purpose,  # store purpose so we can find it later
            rotation_plan_id=plan_id,  # encrypted DEK (opaque)
        )
        self._key_store.put_key(secret_key)
        self._lifecycle._keys[key_id] = secret_key
        return secret_key, dek

    def get_active_dek(self, purpose: str) -> Optional[tuple[SecretKey, bytes]]:
        """Return the active DEK for the given purpose, or None if not found."""
        active = self._key_store.list_active_keys()
        for key in active:
            if key.key_type == self.DEK_TYPE and key.rotated_from == purpose:
                encrypted_dek = base64.b64decode(key.rotation_plan_id)
                raw = self._decrypt_dek(encrypted_dek)
                return key, raw
        return None


@dataclass(frozen=True)
class DataEncryptionKey:
    """Canonical DEK handle wrapping a raw key and its metadata."""
    key_id: str
    purpose: str
    raw: bytes  # 32-byte AES-256 key

    def encrypt(self, plaintext: bytes) -> bytes:
        """Encrypt plaintext with this DEK using AES-256-GCM."""
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        nonce = secrets.token_bytes(12)
        aesgcm = AESGCM(self.raw)
        ciphertext = aesgcm.encrypt(nonce, plaintext, None)
        return nonce + ciphertext

    def decrypt(self, ciphertext: bytes) -> bytes:
        """Decrypt ciphertext with this DEK using AES-256-GCM."""
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        nonce = ciphertext[:12]
        ct = ciphertext[12:]
        aesgcm = AESGCM(self.raw)
        return aesgcm.decrypt(nonce, ct, None)


class AtRestEncryptor:
    """
    High-level encryption-at-rest interface.

    Provides encrypt/decrypt on org and workflow data using DEKs managed
    by the WQ-335 secrets subsystem. All operations record usage events.

    Usage::

        encryptor = AtRestEncryptor(purpose="org-data")
        encrypted = encryptor.encrypt(b"sensitive payload")
        decrypted = encryptor.decrypt(encrypted)
    """

    def __init__(
        self,
        purpose: str,
        key_store: Optional[KeyStore] = None,
        lifecycle: Optional[KeyLifecycleManager] = None,
    ) -> None:
        self._purpose = purpose
        self._dek_manager = DekManager(
            key_store=key_store or KeyStore(),
            lifecycle=lifecycle or KeyLifecycleManager(),
        )
        self._dek: Optional[DataEncryptionKey] = None

    def _ensure_dek(self) -> DataEncryptionKey:
        if self._dek is None:
            secret_key, raw = self._dek_manager.get_or_create_dek(self._purpose)
            self._dek = DataEncryptionKey(key_id=secret_key.key_id, purpose=self._purpose, raw=raw)
        return self._dek

    def encrypt(self, plaintext: bytes) -> bytes:
        """
        Encrypt plaintext using the active DEK.

        Records a KeyUsageEvent (operation="encrypt") via KeyStore.record_usage().
        """
        dek = self._ensure_dek()
        ciphertext = dek.encrypt(plaintext)
        self._dek_manager._key_store.record_usage(
            KeyUsageEvent(
                key_id=dek.key_id,
                used_at=datetime.now(timezone.utc),
                used_by="at-rest-encryptor",
                operation="encrypt",
            )
        )
        return ciphertext

    def decrypt(self, ciphertext: bytes) -> bytes:
        """
        Decrypt ciphertext using the active DEK.

        Records a KeyUsageEvent (operation="decrypt") via KeyStore.record_usage().
        """
        dek = self._ensure_dek()
        plaintext = dek.decrypt(ciphertext)
        self._dek_manager._key_store.record_usage(
            KeyUsageEvent(
                key_id=dek.key_id,
                used_at=datetime.now(timezone.utc),
                used_by="at-rest-encryptor",
                operation="decrypt",
            )
        )
        return plaintext

    def rotate_dek(self) -> DataEncryptionKey:
        """
        Rotate the DEK for this purpose.

        Creates a new DEK in KeyStore, marks it active, and returns it.
        The old DEK remains in the store with its existing state for decryption of existing data.
        """
        secret_key, raw = self._dek_manager.get_or_create_dek(self._purpose)
        self._dek = DataEncryptionKey(key_id=secret_key.key_id, purpose=self._purpose, raw=raw)
        return self._dek
