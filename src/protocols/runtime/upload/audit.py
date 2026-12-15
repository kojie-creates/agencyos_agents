"""
Witness audit event taxonomy for file uploads — WQ-UNI-3024.

Generic event kinds: {subsystem}_upload.{received,parsed,confirmed,discarded,purged,isolation_violation}

Consumed by both EVF upload (WQ-UNI-3009) and workflow PDF upload (WQ-UNI-3010).
"""

from __future__ import annotations

import hashlib
import re
from enum import Enum
from typing import Any, Dict, Optional


# ---------------------------------------------------------------------------
# Event kinds
# ---------------------------------------------------------------------------


class UploadEventKind(str, Enum):
    """
    Canonical upload event kinds — shared across subsystems.

    Each subsystem prefixes its own name, e.g. "evf_upload.received"
    or "workflow_upload.received".
    """

    received = "received"
    parsed = "parsed"
    confirmed = "confirmed"
    discarded = "discarded"
    purged = "purged"
    isolation_violation = "isolation_violation"


# ---------------------------------------------------------------------------
# Subsystem kind registry
# ---------------------------------------------------------------------------

# All known subsystems and their event kind prefixes.
# Add new subsystems here when needed.
UPLOAD_SUBSYSTEM_KINDS: Dict[str, Dict[str, str]] = {
    "evf": {
        kind.value: f"evf_upload.{kind.value}"
        for kind in UploadEventKind
    },
    "workflow": {
        kind.value: f"workflow_upload.{kind.value}"
        for kind in UploadEventKind
    },
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _hash_filename(raw_filename: str) -> str:
    """
    Hash the submitted filename for the audit trail.

    Per architect design §7: raw filename is NOT stored — hashed only.
    SHA-256 hex digest (64 chars).
    """
    return hashlib.sha256(raw_filename.encode("utf-8")).hexdigest()


def _build_event(
    subsystem: str,
    kind: UploadEventKind,
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Build a base upload event dict with event_type and shared fields.

    Private builder — used by typed helpers below.
    """
    prefix = UPLOAD_SUBSYSTEM_KINDS.get(subsystem, {}).get(kind.value)
    if prefix is None:
        raise ValueError(
            f"Unknown subsystem {subsystem!r} or kind {kind.value!r}"
        )
    event: Dict[str, Any] = {"event_type": prefix}
    if extra:
        event.update(extra)
    return event


# ---------------------------------------------------------------------------
# Event builders
# ---------------------------------------------------------------------------


def build_received_event(
    subsystem: str = "evf",
    org_id: str = "",
    actor_user_id: str = "",
    file_sha256: str = "",
    file_size_bytes: int = 0,
    mime_sniffed: str = "",
    filename_submitted: str = "",
    **extra: Any,
) -> Dict[str, Any]:
    """
    Build an evf_upload.received event.

    Fields per architect design §7:
      - org_id, actor_user_id, ts (ISO8601, added at write time)
      - file_sha256, file_size_bytes, mime_sniffed
      - filename_submitted (hashed, not raw)
    """
    return _build_event(
        subsystem,
        UploadEventKind.received,
        {
            "org_id": org_id,
            "actor_user_id": actor_user_id,
            "file_sha256": file_sha256,
            "file_size_bytes": file_size_bytes,
            "mime_sniffed": mime_sniffed,
            "filename_submitted": _hash_filename(filename_submitted),
            **extra,
        },
    )


def build_parsed_event(
    subsystem: str = "evf",
    upload_id: str = "",
    org_id: str = "",
    parse_status: str = "",  # template | heuristic | partial | failed
    fields_extracted_count: int = 0,
    fields_unmapped_count: int = 0,
    parse_error: Optional[str] = None,
    **extra: Any,
) -> Dict[str, Any]:
    """
    Build an evf_upload.parsed event.

    Fields per architect design §7:
      - upload_id, org_id, ts
      - parse_status, fields_extracted_count, fields_unmapped_count
      - parse_error (if any)
    """
    payload = {
        "upload_id": upload_id,
        "org_id": org_id,
        "parse_status": parse_status,
        "fields_extracted_count": fields_extracted_count,
        "fields_unmapped_count": fields_unmapped_count,
    }
    if parse_error:
        payload["parse_error"] = parse_error
    return _build_event(subsystem, UploadEventKind.parsed, {**payload, **extra})


def build_confirmed_event(
    subsystem: str = "evf",
    upload_id: str = "",
    org_id: str = "",
    actor_user_id: str = "",
    intake_session_id: str = "",
    fields_edited_count: int = 0,
    fields_accepted_as_extracted_count: int = 0,
    **extra: Any,
) -> Dict[str, Any]:
    """
    Build an evf_upload.confirmed event.

    Fields per architect design §7:
      - upload_id, org_id, actor_user_id, ts
      - intake_session_id, fields_edited_count, fields_accepted_as_extracted_count

    NOTE: The confirmed event is emitted by the intake-commit path, NOT by
    the upload subsystem — preserves Witness Deed→Witness→Testimony→Arbiter
    separation (author cannot be final verifier of the same claim).
    """
    return _build_event(
        subsystem,
        UploadEventKind.confirmed,
        {
            "upload_id": upload_id,
            "org_id": org_id,
            "actor_user_id": actor_user_id,
            "intake_session_id": intake_session_id,
            "fields_edited_count": fields_edited_count,
            "fields_accepted_as_extracted_count": fields_accepted_as_extracted_count,
            **extra,
        },
    )


def build_discarded_event(
    subsystem: str = "evf",
    upload_id: str = "",
    org_id: str = "",
    actor_user_id: str = "",
    reason: str = "",  # practitioner_discarded | parse_failed | retention_expired
    **extra: Any,
) -> Dict[str, Any]:
    """
    Build an evf_upload.discarded event.

    Fields per architect design §7:
      - upload_id, org_id, actor_user_id, ts, reason
    """
    return _build_event(
        subsystem,
        UploadEventKind.discarded,
        {
            "upload_id": upload_id,
            "org_id": org_id,
            "actor_user_id": actor_user_id,
            "reason": reason,
            **extra,
        },
    )


def build_purged_event(
    subsystem: str = "evf",
    upload_id: str = "",
    org_id: str = "",
    retention_policy: str = "",  # "24h" | "30d"
    **extra: Any,
) -> Dict[str, Any]:
    """
    Build an evf_upload.purged event.

    Fields per architect design §7:
      - upload_id, org_id, ts, retention_policy
    """
    return _build_event(
        subsystem,
        UploadEventKind.purged,
        {
            "upload_id": upload_id,
            "org_id": org_id,
            "retention_policy": retention_policy,
            **extra,
        },
    )


def build_isolation_violation_event(
    subsystem: str = "evf",
    upload_id: str = "",
    org_id: str = "",
    attempted_org_id: str = "",
    **extra: Any,
) -> Dict[str, Any]:
    """
    Build an evf_upload.isolation_violation event.

    Fields per architect design §8:
      - upload_id, org_id, attempted_org_id

    This event is write-only to the Witness ledger and triggers an ops alert.
    It is NEVER surfaced to the client (no oracle for attackers).
    """
    return _build_event(
        subsystem,
        UploadEventKind.isolation_violation,
        {
            "upload_id": upload_id,
            "org_id": org_id,
            "attempted_org_id": attempted_org_id,
            **extra,
        },
    )


# ---------------------------------------------------------------------------
# Generic event builder
# ---------------------------------------------------------------------------


def build_event(
    subsystem: str,
    kind: str,
    **payload: Any,
) -> Dict[str, Any]:
    """
    Build a generic upload event by kind name (string).

    Convenience wrapper for cases where the kind is determined dynamically.
    Prefer the typed builders above where possible.
    """
    try:
        kind_enum = UploadEventKind(kind)
    except ValueError:
        raise ValueError(
            f"Unknown upload event kind {kind!r}; "
            f"valid kinds: {[k.value for k in UploadEventKind]}"
        )
    return _build_event(subsystem, kind_enum, payload)
