"""
Local runtime sync relay — WQ-UNI-3321.

Exports local provisional evidence upward to LAN (primary path) or directly
to Enterprise when LAN is absent. Produces JSONL batches using the shared
evidence envelope. Does not implement LAN or Enterprise relay behavior.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from src.protocols.runtime.evidence.shared_envelope import (
    SharedEvidenceEnvelope,
    SyncStatus,
)
from src.protocols.runtime.evidence.envelope_validator import (
    EnvelopeValidationResult,
    validate_envelope,
)


class SyncTarget(str, Enum):
    """Target layer for evidence sync."""

    LAN = "lan"
    ENTERPRISE = "enterprise"


@dataclass
class RetryRecord:
    """Per-evidence retry state. Tracks attempts up to permanent failure."""

    attempt: int = 0
    last_attempt_ts: str | None = None
    permanent_failure: bool = False


@dataclass
class SyncBatchResult:
    """Result of a single sync batch attempt."""

    target: SyncTarget
    batch_id: str
    accepted_evidence_ids: tuple[str, ...] = ()
    rejected_evidence_ids: tuple[tuple[str, str], ...] = ()
    permanent_failures: tuple[str, ...] = ()
    next_retry_ms: int | None = None


# Retry schedule in milliseconds (matches Section 7.5 of the design doc).
RETRY_SCHEDULE_MS: list[int] = [
    30_000,    # attempt 1: 30s
    120_000,   # attempt 2: 2min
    300_000,   # attempt 3: 5min
    900_000,   # attempt 4: 15min
    1_800_000,  # attempt 5: 30min
]
MAX_RETRIES: int = len(RETRY_SCHEDULE_MS)  # 5 → permanent_failure


class LocalSyncRelay:
    """
    Local runtime sync relay.

    Exports local provisional evidence to LAN (primary path) or directly to
    Enterprise when LAN is absent. Validates evidence before export, builds
    JSONL batches, and tracks retry state for failed deliveries.

    LAN and Enterprise relay behavior is not implemented — this relay handles
    preparation, routing, and state tracking only.
    """

    def __init__(self, lan_available: bool = True) -> None:
        self._lan_available = lan_available
        self._retry_state: dict[str, RetryRecord] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @property
    def lan_available(self) -> bool:
        """True when LAN target is configured and reachable."""
        return self._lan_available

    def determine_target(self) -> SyncTarget:
        """Return LAN if available, else Enterprise fallback.

        Local -> LAN primary path.
        Local -> Enterprise direct fallback when LAN absent.
        """
        return SyncTarget.LAN if self._lan_available else SyncTarget.ENTERPRISE

    def build_jsonl_batch(
        self,
        envelopes: list[SharedEvidenceEnvelope],
        target: SyncTarget,
    ) -> str:
        """Build a JSONL batch string from validated envelopes.

        First line is the batch header. Subsequent lines are evidence
        envelopes serialized via ``to_dict()``.
        """
        if not envelopes:
            raise ValueError("Cannot build batch from empty envelope list")

        seq_nums = [e.sequence_number for e in envelopes]
        batch_id = str(uuid.uuid4())

        header: dict[str, Any] = {
            "batch_id": batch_id,
            "source_layer": envelopes[0].layer_id,
            "target_layer": target.value,
            "sequence_start": min(seq_nums),
            "sequence_end": max(seq_nums),
            "evidence_count": len(envelopes),
            "sent_at": datetime.now(timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%S.%fZ"
            ),
        }
        lines = [json.dumps(header, sort_keys=True)]
        for env in envelopes:
            lines.append(json.dumps(env.to_dict(), sort_keys=True))
        return "\n".join(lines) + "\n"

    def validate_and_split(
        self,
        envelopes: list[SharedEvidenceEnvelope],
    ) -> tuple[list[SharedEvidenceEnvelope], list[tuple[str, str]]]:
        """Validate envelopes and split into valid / rejected.

        Rejected envelopes are quarantined with error reason.
        """
        valid: list[SharedEvidenceEnvelope] = []
        rejected: list[tuple[str, str]] = []
        for env in envelopes:
            result = validate_envelope(env.to_dict())
            if result.valid:
                valid.append(env)
            else:
                reason = "; ".join(result.errors)
                rejected.append(
                    (env.evidence_id, f"schema_validation_failed: {reason}")
                )
        return valid, rejected

    def sync_batch(
        self,
        envelopes: list[SharedEvidenceEnvelope],
    ) -> SyncBatchResult:
        """Attempt to sync a batch of evidence to the target layer.

        1. Validate all envelopes (invalid → rejected/quarantined).
        2. Determine target (LAN primary, Enterprise fallback).
        3. Build JSONL batch.
        4. Track retry state for failures.
        """
        valid, rejected = self.validate_and_split(envelopes)

        if not valid:
            return SyncBatchResult(
                target=self.determine_target(),
                batch_id="",
                rejected_evidence_ids=tuple(rejected),
            )

        target = self.determine_target()
        jsonl = self.build_jsonl_batch(valid, target)

        header_line = jsonl.split("\n")[0]
        batch_id = str(json.loads(header_line).get("batch_id", ""))

        # Track retry — caller will confirm acceptance or failure
        for env in valid:
            self._retry_state.setdefault(
                env.evidence_id, RetryRecord()
            )

        return SyncBatchResult(
            target=target,
            batch_id=batch_id,
            accepted_evidence_ids=tuple(e.evidence_id for e in valid),
            rejected_evidence_ids=tuple(rejected),
        )

    # ------------------------------------------------------------------
    # Retry state
    # ------------------------------------------------------------------

    def record_retry(self, evidence_id: str) -> int | None:
        """Record a retry attempt for *evidence_id*.

        Returns next delay in ms, or ``None`` if permanent failure.
        """
        record = self._retry_state.setdefault(evidence_id, RetryRecord())
        record.attempt += 1
        record.last_attempt_ts = datetime.now(timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%S.%fZ"
        )

        if record.attempt > MAX_RETRIES:
            record.permanent_failure = True
            return None

        return RETRY_SCHEDULE_MS[record.attempt - 1]

    def get_retry_record(self, evidence_id: str) -> RetryRecord:
        """Return current retry state for *evidence_id* (never None)."""
        return self._retry_state.get(evidence_id, RetryRecord())

    def reset_retry(self, evidence_id: str) -> None:
        """Clear retry state after successful sync."""
        self._retry_state.pop(evidence_id, None)

    def has_pending_retries(self) -> bool:
        """True if any evidence has retry state without permanent failure."""
        return any(
            not r.permanent_failure and r.attempt > 0
            for r in self._retry_state.values()
        )
