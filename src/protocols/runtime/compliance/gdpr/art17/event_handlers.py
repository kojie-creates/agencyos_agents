"""
GDPR Art 17 Event Handlers — WQ-UNI-366.

Subscribes to StorageLimitationBreach events from Art 5 (WQ-UNI-365).

When StorageLimitationValidator returns indicator_present, Art 5 emits
StorageLimitationBreach to the event bus. Art 17's handler receives this
and creates an ErasureRequest record with trigger_type=ART5_STORAGE_BREACH.

Regulatory basis:
  - GDPR Art 5(1)(e) — storage limitation principle
  - GDPR Art 17 — right to erasure (proactive trigger)
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional

from src.protocols.runtime.compliance.gdpr.art5.events import StorageLimitationBreach
from src.protocols.runtime.compliance.gdpr.art17.schema import (
    ErasureRequest,
    ErasureRequestTrigger,
    ErasurePhase,
)


# ---------------------------------------------------------------------------
# StorageLimitationBreachHandler
# ---------------------------------------------------------------------------

class StorageLimitationBreachHandler:
    """
    Subscribes to StorageLimitationBreach events from Art 5 engine.

    Creates ErasureRequest records for each breach event.
    The data_subject_id is derived from the processing_activity_id via the
    processing activity record.

    Thread-safe: internal state protected by reentrant lock.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        # Map: request_id -> ErasureRequest (in-memory, ephemeral)
        self._requests: Dict[str, ErasureRequest] = {}
        # All breach events handled (for audit)
        self._breach_history: List[StorageLimitationBreach] = []

    def handle_storage_limitation_breach(
        self,
        breach: StorageLimitationBreach,
    ) -> ErasureRequest:
        """
        Create an ErasureRequest from a StorageLimitationBreach event.

        This is the proactive erasure path — triggered automatically when
        Art 5 detects a storage limitation violation.

        Parameters
        ----------
        breach:
            The StorageLimitationBreach event from Art 5.

        Returns
        -------
        ErasureRequest with phase=REQUEST_RECEIVED and
        triggered_by=ART5_STORAGE_BREACH.
        """
        with self._lock:
            request_id = f"art17_breach_req_{uuid.uuid4().hex[:12]}"

            # Derive data_subject_id from processing activity.
            # In production this would query the processing_activity store.
            # Stub: derive from processing_activity_id.
            data_subject_id = self._derive_data_subject_id(breach.processing_activity_id)

            now = datetime.now(timezone.utc).isoformat()

            request = ErasureRequest(
                request_id=request_id,
                data_subject_id=data_subject_id,
                triggered_by=ErasureRequestTrigger.ART5_STORAGE_BREACH,
                processing_activity_id=breach.processing_activity_id,
                data_categories=tuple(),  # full scope on breach
                phase=ErasurePhase.REQUEST_RECEIVED,
                refusal_ground_results={},
                per_store_status={},
                request_received_at=now,
            )

            self._requests[request_id] = request
            self._breach_history.append(breach)

            return request

    def _derive_data_subject_id(self, processing_activity_id: str) -> str:
        """
        Derive the data_subject_id for a processing activity.

        In production: look up the processing_activity record and extract
        the data_subject_id. Stub returns a synthetic ID derived from
        the processing_activity_id.

        "act_breach_001" -> "actor_breach_001"
        "act_xyz" -> "actor_breach_xyz"
        "any_id" -> "actor_breach_any_id"
        """
        # Always construct "actor_breach_{id}" regardless of prefix
        return f"actor_breach_{processing_activity_id}"

    def get_request(self, request_id: str) -> Optional[ErasureRequest]:
        """Return an ErasureRequest by ID, or None if not found."""
        with self._lock:
            return self._requests.get(request_id)

    def list_requests(self) -> List[ErasureRequest]:
        """Return all managed ErasureRequests."""
        with self._lock:
            return list(self._requests.values())

    def list_breach_history(self) -> List[StorageLimitationBreach]:
        """Return all breach events handled."""
        with self._lock:
            return list(self._breach_history)
