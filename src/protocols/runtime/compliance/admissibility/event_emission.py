"""WQ-SEC-004 — Dynamic-action event emission to the immutable ledger.

REQ-SEC-004-004 (ledger half): writes verdicts to runtime/state/immutable_event_log.py
via append_event, with subsystem="dynamic_action" in the payload — mirrors the
runtime/storage/uploads/audit.py convention for subsystem="workflow" and
subsystem="evf".

Design doc §6 ground truth: the ONLY shared layer between the three intake
paths is the event log + audit-emission pattern. There is no unified
admissibility pipeline today (WQ-SEC-013).
"""

from __future__ import annotations

import os
import threading
from typing import Optional

from src.protocols.runtime.state.immutable_event_log import EventType, ImmutableEventLog


_AI_SYSTEM_ID = "obexgate"

_log_lock = threading.Lock()
_event_log_singleton: Optional[ImmutableEventLog] = None


def _default_log_path() -> str:
    return os.environ.get(
        "DYNAMIC_ACTION_EVENT_LOG_PATH",
        os.path.join(os.getcwd(), "runtime_state", "dynamic_action_events.jsonl"),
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


def emit_dynamic_action_event(
    *,
    trace_id: str,
    verdict: str,
    payload_hash: str,
    witness_key_id: str,
    calling_system_id: str,
    idempotency_key: str,
) -> str:
    """Append a dynamic_action verdict row to the ledger.

    payload carries `subsystem="dynamic_action"` so it slots beside
    `subsystem="workflow"` and `subsystem="evf"` under the shared discriminator
    convention (design doc §6). Returns event_id.
    """
    payload = {
        "subsystem": "dynamic_action",
        "verdict": verdict,
        "payload_hash": payload_hash,
        "witness_key_id": witness_key_id,
        "calling_system_id": calling_system_id,
        "idempotency_key": idempotency_key,
    }
    log = _get_event_log()
    return log.append_event(
        trace_id=trace_id,
        turn_number=0,
        sequence=0,
        event_type=EventType.enforcement_decision.value,
        payload=payload,
        region=_region(),
        jurisdiction=_jurisdiction(),
        ai_system_id=_AI_SYSTEM_ID,
    )
