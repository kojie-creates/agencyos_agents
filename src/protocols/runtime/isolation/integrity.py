"""
WQ-325 — Canonical payload hashing for governance input envelopes.

SHA-256 over a deterministic JSON encoding of the payload:
    json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(',', ':'))

No I/O. No signing. Integrity only (detects tampering of payload vs. envelope hash).
"""

from __future__ import annotations

import hashlib
import json
from typing import Mapping


def canonical_payload_bytes(payload: Mapping[str, object]) -> bytes:
    """Return canonical JSON-encoded bytes for a payload mapping."""
    return json.dumps(
        dict(payload),
        sort_keys=True,
        ensure_ascii=True,
        separators=(",", ":"),
    ).encode("utf-8")


def compute_hash(payload: Mapping[str, object]) -> str:
    """SHA-256 lowercase hex digest over the canonical payload bytes."""
    return hashlib.sha256(canonical_payload_bytes(payload)).hexdigest()


def verify_hash(payload: Mapping[str, object], expected_hash: str) -> bool:
    """Return True iff the canonical hash of payload equals expected_hash."""
    return compute_hash(payload) == expected_hash
