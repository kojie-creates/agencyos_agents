"""
Witness audit emitter for upload events — WQ-UNI-3030.

Writes to runtime/state/immutable_event_log.py with event_type
`{subsystem}_upload.{kind}`. org_id is a first-class field for Art. 17 routing.

Author-cannot-be-verifier (3009 §7): emit_upload_event refuses kind="confirmed".
emit_confirmed_event requires from_commit_path=True and is intended for use by
the intake-commit path, NOT by upload primitives themselves.
"""

from __future__ import annotations

import enum
import os
import threading
import uuid
from typing import Optional

from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


class UploadEventKind(str, enum.Enum):
    received = "received"
    parsed = "parsed"
    confirmed = "confirmed"
    discarded = "discarded"
    purged = "purged"
    isolation_violation = "isolation_violation"


_AI_SYSTEM_ID = "obexgate"

_log_lock = threading.Lock()
_event_log_singleton: Optional[ImmutableEventLog] = None


def _default_log_path() -> str:
    return os.environ.get(
        "UPLOAD_EVENT_LOG_PATH",
        os.path.join(os.getcwd(), "runtime_state", "upload_events.jsonl"),
    )


def _get_event_log() -> ImmutableEventLog:
    global _event_log_singleton
    with _log_lock:
        if _event_log_singleton is None:
            _event_log_singleton = ImmutableEventLog(
                _default_log_path(), enable_crypto=False
            )
        return _event_log_singleton


def _reset_for_tests(log: Optional[ImmutableEventLog] = None) -> None:
    """Test seam — install a freshly-constructed ImmutableEventLog."""
    global _event_log_singleton
    with _log_lock:
        _event_log_singleton = log


def _region() -> str:
    return os.environ.get("R2_REGION") or "unset"


def _jurisdiction() -> str:
    return os.environ.get("UPLOAD_JURISDICTION") or _region()


def emit_upload_event(
    *,
    subsystem: str,
    kind: UploadEventKind,
    org_id: str,
    payload: dict,
) -> str:
    """
    Emit an upload event to the immutable event log.

    Refuses kind="confirmed" — that kind is reserved for the intake-commit
    path via emit_confirmed_event.
    """
    if not subsystem:
        raise ValueError("subsystem must be a non-empty string")
    if not org_id:
        raise ValueError("org_id must be a non-empty string")
    if kind == UploadEventKind.confirmed:
        raise ValueError(
            "emit_upload_event refuses kind='confirmed' "
            "(author-cannot-be-verifier). Use emit_confirmed_event from the "
            "intake-commit path."
        )
    return _emit(subsystem=subsystem, kind=kind.value, org_id=org_id, payload=payload)


def emit_confirmed_event(
    *,
    subsystem: str,
    org_id: str,
    payload: dict,
    from_commit_path: bool,
) -> str:
    """
    Emit `{subsystem}_upload.confirmed`. Requires from_commit_path=True.

    Structurally enforces the Witness tetrad boundary — the upload subsystem
    cannot certify its own confirmation; only the intake-commit path may.
    """
    if not from_commit_path:
        raise ValueError(
            "emit_confirmed_event requires from_commit_path=True "
            "(only the intake-commit path may emit confirmed)"
        )
    if not subsystem:
        raise ValueError("subsystem must be a non-empty string")
    if not org_id:
        raise ValueError("org_id must be a non-empty string")
    return _emit(
        subsystem=subsystem,
        kind=UploadEventKind.confirmed.value,
        org_id=org_id,
        payload=payload,
    )


def _emit(*, subsystem: str, kind: str, org_id: str, payload: dict) -> str:
    log = _get_event_log()
    full_payload = dict(payload)
    full_payload["org_id"] = org_id  # First-class field per 3009 §7.
    event_type = f"{subsystem}_upload.{kind}"
    trace_id = full_payload.get("trace_id") or f"upload-{org_id}-{uuid.uuid4().hex[:8]}"
    return log.append_event(
        trace_id=trace_id,
        turn_number=0,
        sequence=0,
        event_type=event_type,
        payload=full_payload,
        region=_region(),
        jurisdiction=_jurisdiction(),
        ai_system_id=_AI_SYSTEM_ID,
    )
