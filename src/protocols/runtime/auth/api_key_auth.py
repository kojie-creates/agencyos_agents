"""
runtime/auth/api_key_auth.py — API key resolution for WebSocket and service auth.

Resolves raw API key strings against orgs.json using SHA-256 hash comparison.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any


def resolve_api_key(raw_key: str) -> dict[str, Any] | None:
    """Return key record if *raw_key* matches a stored key, else None.

    Loads orgs.json from runtime_state/monitor/ — each org has an
    ``api_keys`` list with SHA-256 hashes.  Matches are constant-time
    compared via hmac.compare_digest.

    Return includes ``is_system`` so callers can distinguish system-level
    (obexgate) keys from regular tenant org keys.
    """
    if not raw_key:
        return None

    import hmac

    orgs_path = _resolve_orgs_path()
    if not orgs_path.exists():
        return None

    try:
        orgs = json.loads(orgs_path.read_text())
    except Exception:
        return None

    raw_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

    for _org_id, entry in orgs.items():
        for key_record in entry.get("api_keys", []):
            stored_hash = key_record.get("hash", "")
            if not stored_hash:
                continue
            if hmac.compare_digest(raw_hash, stored_hash):
                return {
                    "org_id": entry.get("org_id"),
                    "key_id": key_record.get("key_id"),
                    "scopes": key_record.get("scopes", []),
                    "label": key_record.get("label", ""),
                    "is_system": entry.get("is_system", False),
                }

    return None


def _resolve_orgs_path() -> Path:
    """Locate runtime_state/monitor/orgs.json relative to project root."""
    # Walk up from this file's directory to find project root
    here = Path(__file__).resolve().parent  # runtime/auth/
    # Project root is two levels up: runtime/auth/ -> runtime/ -> Orin/
    return here.parents[1] / "runtime_state" / "monitor" / "orgs.json"
