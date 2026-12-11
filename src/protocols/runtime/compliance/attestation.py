"""
Compliance Attestation Engine - WQ-317.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import uuid
from datetime import datetime, timezone
from typing import Any, Optional


class AttestationKeyError(ValueError):
    """Raised when the HMAC attestation key is absent in a context that requires one."""


_RUNTIME_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DEFAULT_ATTESTATIONS_DIR = os.path.join(
    os.path.dirname(_RUNTIME_DIR), "runtime_state", "attestations"
)


class AttestationEngine:
    """Generates, signs, stores, and verifies compliance attestations."""

    def __init__(self, attestations_dir=None, secret=None, violation_log_path=None):
        self._dir = attestations_dir or _DEFAULT_ATTESTATIONS_DIR
        if secret is None:
            env_key = os.environ.get("ORIN_ATTESTATION_HMAC_KEY")
            if not env_key:
                raise AttestationKeyError(
                    "ORIN_ATTESTATION_HMAC_KEY environment variable is not set. "
                    "Provide a secret via the 'secret' parameter or set this env var."
                )
            self._secret = env_key.encode()
        elif isinstance(secret, str):
            self._secret = secret.encode()
        else:
            self._secret = secret
        self._violation_log_path = violation_log_path

    @classmethod
    def from_env(cls, attestations_dir=None, violation_log_path=None) -> "AttestationEngine":
        """Factory that loads the HMAC key from ORIN_ATTESTATION_HMAC_KEY env var.

        Raises ValueError if the environment variable is not set.
        """
        env_key = os.environ.get("ORIN_ATTESTATION_HMAC_KEY")
        if not env_key:
            raise AttestationKeyError(
                "ORIN_ATTESTATION_HMAC_KEY environment variable is not set."
            )
        return cls(
            attestations_dir=attestations_dir,
            secret=env_key.encode(),
            violation_log_path=violation_log_path,
        )

    @classmethod
    def from_key_store(
        cls,
        attestations_dir=None,
        violation_log_path=None,
        key_store=None,
        lifecycle=None,
    ) -> "AttestationEngine":
        """
        Construct an AttestationEngine with an HMAC key sourced from the key store.

        Uses DekManager (runtime/encryption/at_rest.py) with purpose='attestation-hmac'
        to retrieve or create the active key.  The raw key bytes are injected as the
        HMAC secret so no static default ships in source.
        """
        from src.protocols.runtime.encryption.at_rest import DekManager
        from src.protocols.runtime.secrets_management.key_store import KeyStore
        from src.protocols.runtime.secrets_management.key_lifecycle import KeyLifecycleManager

        manager = DekManager(
            key_store=key_store or KeyStore(),
            lifecycle=lifecycle or KeyLifecycleManager(),
        )
        _key_record, raw = manager.get_or_create_dek(purpose="attestation-hmac")
        return cls(
            attestations_dir=attestations_dir,
            secret=raw,
            violation_log_path=violation_log_path,
        )

    def generate_attestation(self, window_start: str, window_end: str) -> dict:
        violations = self._query_violations(window_start, window_end)
        status = "no_violations" if len(violations) == 0 else "violations_found"
        return {
            "attestation_id": str(uuid.uuid4()),
            "generated_at": _now_iso(),
            "window_start": window_start,
            "window_end": window_end,
            "status": status,
            "violation_count": len(violations),
            "violations": violations,
            "linked_artifact_ids": [],
            "signature": None,
            "verifiable": False,
        }

    def sign_attestation(self, attestation: dict) -> dict:
        sig = self._compute_signature(attestation)
        attestation["signature"] = sig
        attestation["verifiable"] = True
        return attestation

    def store_attestation(self, attestation: dict) -> str:
        os.makedirs(self._dir, exist_ok=True)
        filename = "attestation_{}.json".format(attestation["attestation_id"])
        path = os.path.join(self._dir, filename)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(attestation, fh, indent=2)
        return path

    def link_artifacts(self, attestation: dict, artifact_ids: list) -> dict:
        existing = set(attestation.get("linked_artifact_ids") or [])
        for aid in artifact_ids:
            existing.add(aid)
        attestation["linked_artifact_ids"] = sorted(existing)
        return attestation

    def verify_attestation(self, attestation: dict) -> bool:
        stored_sig = attestation.get("signature")
        if not stored_sig:
            return False
        expected = self._compute_signature(attestation)
        return hmac.compare_digest(stored_sig, expected)

    def _compute_signature(self, attestation: dict) -> str:
        payload = {k: v for k, v in attestation.items() if k not in ("signature", "verifiable")}
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        sig = hmac.new(self._secret, canonical.encode(), hashlib.sha256)
        return sig.hexdigest()

    def _query_violations(self, window_start: str, window_end: str) -> list:
        if not self._violation_log_path:
            return []
        if not os.path.exists(self._violation_log_path):
            return []
        try:
            with open(self._violation_log_path, "r", encoding="utf-8") as fh:
                records = json.load(fh)
        except (json.JSONDecodeError, OSError):
            return []
        matched = []
        for record in records:
            ts = record.get("attempted_at") or record.get("timestamp") or ""
            if ts and window_start <= ts <= window_end:
                matched.append(record)
        return matched


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
