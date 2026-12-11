"""DriftAlert → trust receipt adapter.

WQ-UNI-3400 (follow-up from WQ-UNI-3237 REQ-3237-004).

Bridges :class:`runtime.risk.drift_detector.DriftAlert` records into the
duck-typed receipt shape consumed by
:mod:`runtime.governance.infrastructure.receipt_archival`. The archival
module already accepts any object exposing ``receipt_id``, ``recorded_at``,
``kind``, ``is_synced``, and ``is_acknowledged``; this adapter emits a
plain dict matching that contract with ``kind="drift_alert"``.

The adapter is a pure transform. Whoever runs ``DriftDetector.detect()``
calls :func:`drift_alert_to_receipt` per alert (or
:func:`archive_drift_alerts` for one-shot archival) when the caller is
ready to flush. ``is_synced``/``is_acknowledged`` default to ``True`` for
the archival call site (drift alerts are emitted locally and immediately
archivable); pass explicit overrides if a different lifecycle applies.
"""
from __future__ import annotations

from typing import Iterable, Optional

from src.protocols.runtime.governance.infrastructure.receipt_archival import (
    archive_window,
)
from src.protocols.runtime.governance.infrastructure.retention_policy import RetentionPolicy
from src.protocols.runtime.governance.infrastructure.store import InfrastructureStore
from src.protocols.runtime.risk.drift_detector import DriftAlert


DRIFT_ALERT_KIND = "drift_alert"


def drift_alert_to_receipt(
    alert: DriftAlert,
    *,
    is_synced: bool = True,
    is_acknowledged: bool = True,
) -> dict:
    """Convert a :class:`DriftAlert` into a receipt-shape dict.

    Output keys:
      - ``receipt_id``       — ``alert.alert_id``
      - ``recorded_at``      — ``alert.detected_at`` (ISO8601)
      - ``kind``             — ``"drift_alert"``
      - ``is_synced``        — caller-provided (default True)
      - ``is_acknowledged``  — caller-provided (default True)
      - ``payload``          — ``alert.to_dict()`` (full alert record)
    """
    return {
        "receipt_id": alert.alert_id,
        "recorded_at": alert.detected_at,
        "kind": DRIFT_ALERT_KIND,
        "is_synced": is_synced,
        "is_acknowledged": is_acknowledged,
        "payload": alert.to_dict(),
    }


def archive_drift_alerts(
    alerts: Iterable[DriftAlert],
    *,
    window_key: str,
    policy: Optional[RetentionPolicy] = None,
    store: Optional[InfrastructureStore] = None,
    is_synced: bool = True,
    is_acknowledged: bool = True,
):
    """Adapt + archive a batch of drift alerts in one call.

    Returns the :class:`ArchiveManifest` from
    :func:`receipt_archival.archive_window`. Idempotent on ``window_key``
    (see archival REQ 3297-R4).
    """
    policy = policy if policy is not None else RetentionPolicy()
    receipts = [
        drift_alert_to_receipt(
            a, is_synced=is_synced, is_acknowledged=is_acknowledged
        )
        for a in alerts
    ]
    return archive_window(
        receipts,
        window_key=window_key,
        policy=policy,
        store=store,
    )
