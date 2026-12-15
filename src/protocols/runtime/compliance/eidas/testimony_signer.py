"""
WQ-UNI-3238 — eIDAS Testimony Signing Adapter (scope (a) only).

Pure-function adapter that signs Testimony payloads to produce non-repudiable
SignedTestimony envelopes consumable by the Witness/Arbiter path.

Scope: attestation signing of Testimony payloads ONLY.
Out of scope: KMS controls, vendor key rotation, TLS posture, customer-data
encryption — those belong in framework_library, not here.

Architect memo (2026-05-09 §4): package-clean interface — no imports from
``obexgate.*`` or ``runtime.evf.*``. When Witness Phase 2 decomposition runs,
this module moves with the ``witness/`` package without rewrite.

Algorithm: Ed25519 (deterministic per RFC 8032). Same payload + same key
produces the same signature byte-for-byte, which is desirable for
auditability.

Public API:
    sign_testimony(payload, signing_key) -> SignedTestimony
    verify_signed_testimony(envelope, public_key) -> bool
"""

from __future__ import annotations

import json
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from typing import Any, Mapping, Union

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


ALGORITHM = "Ed25519"
ENVELOPE_VERSION = "signed_testimony.v1"

# Required fields on a Testimony payload. Mirrors the
# ``dispatch_admission_check`` shape in runtime/dispatch/gate/testimony.py
# (the canonical Testimony payload pattern in this repo).
_REQUIRED_TESTIMONY_FIELDS = ("brief_id", "ticket_id", "decision")


SignedTestimony = dict  # type alias for clarity in signatures
TestimonyInput = Union[Mapping[str, Any], Any]  # Mapping or dataclass


def _coerce_to_mapping(payload: TestimonyInput) -> dict:
    """Accept a dataclass instance OR a Mapping; return a plain dict.

    Forward-compatible with a future ``Testimony`` dataclass, while staying
    compatible with today's dict-shaped payloads.
    """
    if isinstance(payload, Mapping):
        return dict(payload)
    if is_dataclass(payload) and not isinstance(payload, type):
        return asdict(payload)
    raise TypeError(
        "Testimony payload must be a Mapping or a dataclass instance, "
        f"got: {type(payload).__name__}"
    )


def _validate_required_fields(payload: Mapping[str, Any]) -> None:
    missing = [f for f in _REQUIRED_TESTIMONY_FIELDS if f not in payload]
    if missing:
        raise ValueError(
            f"Testimony payload missing required field(s): {missing}"
        )


def _canonical_bytes(payload: Mapping[str, Any]) -> bytes:
    """Deterministic byte serialization for signing.

    sort_keys=True gives canonical key ordering; separators removes spaces
    so the byte stream is stable across Python versions.
    """
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"), default=str
    ).encode("utf-8")


def _key_id(public_key: Ed25519PublicKey) -> str:
    """Stable short identifier for a public key (first 16 hex of raw bytes)."""
    from cryptography.hazmat.primitives import serialization

    raw = public_key.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return f"ed25519:{raw.hex()[:16]}"


def sign_testimony(
    payload: TestimonyInput,
    signing_key: Ed25519PrivateKey,
) -> SignedTestimony:
    """Sign a Testimony payload and return a SignedTestimony envelope.

    Args:
        payload: The Testimony payload. Either a Mapping (dict-like) or a
            dataclass instance. Must contain ``brief_id``, ``ticket_id``,
            ``decision``.
        signing_key: An Ed25519 private key (``cryptography`` library).

    Returns:
        Dict envelope with shape::

            {
              "envelope_version": "signed_testimony.v1",
              "testimony": {...},
              "signature": {"value": "<hex>", "algorithm": "Ed25519"},
              "signed_at": "<ISO8601 UTC>",
              "key_id": "ed25519:<hex16>",
              "algorithm": "Ed25519",
            }
    """
    canonical = _coerce_to_mapping(payload)
    _validate_required_fields(canonical)

    message = _canonical_bytes(canonical)
    signature_bytes = signing_key.sign(message)

    public_key = signing_key.public_key()
    return {
        "envelope_version": ENVELOPE_VERSION,
        "testimony": canonical,
        "signature": {
            "value": signature_bytes.hex(),
            "algorithm": ALGORITHM,
        },
        "signed_at": datetime.now(timezone.utc).isoformat(),
        "key_id": _key_id(public_key),
        "algorithm": ALGORITHM,
    }


def verify_signed_testimony(
    envelope: Mapping[str, Any],
    public_key: Ed25519PublicKey,
) -> bool:
    """Verify a SignedTestimony envelope.

    Returns True if the signature is valid for the embedded Testimony
    payload under ``public_key``. Returns False on tamper or wrong key.

    Raises:
        ValueError: if the envelope is structurally malformed.
    """
    if not isinstance(envelope, Mapping):
        raise ValueError("envelope must be a Mapping")
    if "testimony" not in envelope or "signature" not in envelope:
        raise ValueError(
            "envelope must contain 'testimony' and 'signature' keys"
        )

    sig_block = envelope["signature"]
    if not isinstance(sig_block, Mapping) or "value" not in sig_block:
        raise ValueError("envelope.signature must be a Mapping with 'value'")

    if sig_block.get("algorithm", ALGORITHM) != ALGORITHM:
        # Unknown algorithm — refuse rather than silently passing.
        return False

    try:
        signature_bytes = bytes.fromhex(sig_block["value"])
    except (TypeError, ValueError):
        return False

    message = _canonical_bytes(envelope["testimony"])
    try:
        public_key.verify(signature_bytes, message)
        return True
    except InvalidSignature:
        return False
