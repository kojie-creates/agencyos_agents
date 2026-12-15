"""
Evasion-to-Witness bridge (WQ-UNI-3541).

Bridges evasion detection events into the Witness event stream. Only emits
when anomaly_score >= configurable threshold (default 0.20). Fail-soft:
filesystem errors never propagate to the caller.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from src.protocols.runtime.evasion.detector import EvasionEvent
from src.protocols.runtime.evasion.scorer import (
    SEVERITY_THRESHOLD_LOW,
    severity_from_event,
)


class EvasionWitnessBridge:
    """Bridges evasion events to the Witness event stream.

    Only emits when anomaly_score exceeds a configurable threshold
    (default: SEVERITY_THRESHOLD_LOW = 0.20). Low-severity events
    are logged to the audit chain but not surfaced to Witness.
    """

    def __init__(
        self,
        min_score_for_witness: float = SEVERITY_THRESHOLD_LOW,
        project_root: str | None = None,
    ) -> None:
        self._min_score = min_score_for_witness
        self._project_root = project_root

    def bridge(self, event: EvasionEvent) -> str | None:
        """Emit event to Witness stream if score >= threshold.

        Returns event_id on success, None if below threshold.
        Never raises -- audit emission must not block caller.
        """
        if event.anomaly_score < self._min_score:
            return None

        severity = severity_from_event(event)
        project_root = Path(self._project_root) if self._project_root else None

        try:
            # Lazy import to avoid triggering full runtime.witness chain at module load
            from src.protocols.runtime.witness.emitter import emit_evasion_event as _emit

            event_id = _emit(
                actor_id=event.actor_id,
                pattern=event.pattern,
                anomaly_score=event.anomaly_score,
                severity=severity,
                details=event.details,
                project_root=project_root,
            )
            return event_id
        except Exception:
            return None
