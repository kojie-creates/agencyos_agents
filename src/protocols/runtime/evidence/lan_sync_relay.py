"""LAN runtime sync relay — WQ-UNI-3322.

Receives JSONL evidence batches from Local, validates, preserves
Local provenance exactly, adds LAN-specific layer_payload, and
forwards batches toward Enterprise.

LAN is the middle layer in Local -> LAN -> Enterprise path.
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from src.protocols.runtime.evidence.shared_envelope import SHARED_FIELD_NAMES, SyncStatus
from src.protocols.runtime.evidence.envelope_validator import (
    EnvelopeValidationResult,
    validate_envelope,
)


# ---------------------------------------------------------------------------
# Batch header schema (reused from enterprise_sync_relay)
# ---------------------------------------------------------------------------

BATCH_HEADER_REQUIRED_FIELDS: frozenset[str] = frozenset({
    "batch_id",
    "source_layer",
    "target_layer",
    "sequence_start",
    "sequence_end",
    "evidence_count",
    "sent_at",
})


def _validate_batch_header(header: dict[str, Any]) -> list[str]:
    """Validate batch header. Return error list (empty = valid)."""
    errors: list[str] = []
    for f in BATCH_HEADER_REQUIRED_FIELDS:
        if f not in header:
            errors.append(f"batch_header: missing required field {f!r}")
    return errors


# ---------------------------------------------------------------------------
# Retry state
# ---------------------------------------------------------------------------


@dataclass
class RetryRecord:
    """Per-evidence retry state for forwarding to Enterprise."""

    attempt: int = 0
    last_attempt_ts: str | None = None
    permanent_failure: bool = False


# Retry schedule in milliseconds (matches Section 7.5).
RETRY_SCHEDULE_MS: list[int] = [
    30_000,    # attempt 1: 30s
    120_000,   # attempt 2: 2min
    300_000,   # attempt 3: 5min
    900_000,   # attempt 4: 15min
    1_800_000,  # attempt 5: 30min
]
MAX_RETRIES: int = len(RETRY_SCHEDULE_MS)


# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------


@dataclass
class LocalBatchIngestResult:
    """Result of ingesting a JSONL batch from Local."""

    batch_id: str
    source_layer: str
    accepted_envelopes: tuple[dict[str, Any], ...] = ()
    rejected_evidence: tuple[tuple[str, str], ...] = ()
    """(evidence_id, reason) tuples for rejected items."""

    @property
    def all_accepted(self) -> bool:
        return len(self.accepted_envelopes) > 0 and not self.rejected_evidence

    @property
    def any_rejected(self) -> bool:
        return len(self.rejected_evidence) > 0


@dataclass
class ForwardBatchResult:
    """Result of building a forward batch to Enterprise."""

    target_layer: str
    batch_id: str
    forwarded_envelope_ids: tuple[str, ...] = ()
    rejected_envelope_ids: tuple[tuple[str, str], ...] = ()
    permanent_failures: tuple[str, ...] = ()
    next_retry_ms: int | None = None


# ---------------------------------------------------------------------------
# LAN sync relay
# ---------------------------------------------------------------------------


class LanSyncRelay:
    """LAN runtime sync relay.

    Middle layer in Local -> LAN -> Enterprise evidence path.

    **Ingest side:** receives JSONL batches from Local, validates
    every evidence envelope, preserves Local provenance exactly.

    **Forward side:** builds JSONL batches for Enterprise, adding
    LAN-specific ``layer_payload`` as extension data without
    overriding shared envelope fields.

    Does NOT implement idempotency, conflict detection, gap detection,
    audit export, or alerting (separate tickets).
    """

    def __init__(self) -> None:
        self._pending_for_forward: list[dict[str, Any]] = []
        self._retry_state: dict[str, RetryRecord] = {}

    # ------------------------------------------------------------------
    # Ingest — receive evidence from Local
    # ------------------------------------------------------------------

    def ingest_batch(self, jsonl_text: str) -> LocalBatchIngestResult:
        """Parse, validate, and accept/reject a JSONL batch from Local.

        First line MUST be batch header. Subsequent lines are evidence
        envelope dicts (one JSON object per line).

        Returns ``LocalBatchIngestResult`` with accepted envelopes
        and rejected evidence details.
        """
        lines = [ln for ln in jsonl_text.split("\n") if ln.strip() != ""]
        if not lines:
            return LocalBatchIngestResult(
                batch_id="",
                source_layer="",
                rejected_evidence=(("<batch>", "empty batch"),),
            )

        # --- Parse header ---
        header, header_errs = self._parse_header(lines[0])
        if header_errs or header is None:
            bid = header.get("batch_id", "") if header else ""
            return LocalBatchIngestResult(
                batch_id=bid,
                source_layer=header.get("source_layer", "") if header else "",
                rejected_evidence=(
                    ("<header>", "; ".join(header_errs or ["header not a valid JSON object"])),
                ),
            )

        batch_id = header["batch_id"]
        source_layer = header.get("source_layer", "")

        # --- Validate each evidence line ---
        accepted: list[dict[str, Any]] = []
        rejected: list[tuple[str, str]] = []
        evidence_lines = lines[1:]

        for i, line in enumerate(evidence_lines):
            self._process_evidence_line(
                line, i + 2, accepted, rejected,
            )

        # Store accepted for potential forward
        self._pending_for_forward.extend(accepted)

        return LocalBatchIngestResult(
            batch_id=batch_id,
            source_layer=source_layer,
            accepted_envelopes=tuple(accepted),
            rejected_evidence=tuple(rejected),
        )

    def _parse_header(
        self,
        line: str,
    ) -> tuple[dict[str, Any] | None, list[str]]:
        """Parse batch header. Returns (header_dict, errors) or (None, errors)."""
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            return None, ["batch header is not valid JSON"]

        if not isinstance(obj, dict):
            return None, ["batch header is not a JSON object"]

        errs = _validate_batch_header(obj)
        return obj, errs

    def _process_evidence_line(
        self,
        line: str,
        line_num: int,
        accepted: list[dict[str, Any]],
        rejected: list[tuple[str, str]],
    ) -> None:
        """Parse, validate one evidence line. Append to accepted/rejected."""
        # --- Parse JSON ---
        try:
            envelope = json.loads(line)
        except json.JSONDecodeError as e:
            rejected.append((f"<line {line_num}>", f"invalid JSON: {e}"))
            return

        if not isinstance(envelope, dict):
            rejected.append((f"<line {line_num}>", "evidence is not a JSON object"))
            return

        # --- Validate schema ---
        result = validate_envelope(envelope)
        eid: str = envelope.get("evidence_id", f"<line {line_num}>")

        if not result.valid:
            rejected.append((eid, "; ".join(result.errors)))
            return

        # --- Check layer_payload does not override shared fields ---
        lp = envelope.get("layer_payload")
        if lp is not None and isinstance(lp, dict):
            overrides = [k for k in lp if k in SHARED_FIELD_NAMES and k != "layer_payload"]
            if overrides:
                rejected.append(
                    (eid, f"layer_payload overrides shared field(s): {', '.join(sorted(overrides))}")
                )
                return

        # --- Accepted ---
        accepted.append(envelope)

    # ------------------------------------------------------------------
    # Add LAN payload — extend with LAN-specific data
    # ------------------------------------------------------------------

    def add_lan_payload(
        self,
        envelope: dict[str, Any],
        lan_payload: dict[str, Any],
    ) -> dict[str, Any]:
        """Add LAN-specific  *lan_payload* to an evidence envelope.

        Preserves all original fields exactly. LAN payload is stored as
        ``layer_payload.lan_extension`` to avoid overwriting any existing
        Local payload.

        Raises ``ValueError`` if *lan_payload* contains keys that match
        shared envelope field names.

        Returns a new dict (original envelope is not mutated).
        """
        # Prevent shared-field override
        override_keys = [
            k for k in lan_payload
            if k in SHARED_FIELD_NAMES and k != "layer_payload"
        ]
        if override_keys:
            raise ValueError(
                f"LAN payload overrides shared field(s): {', '.join(sorted(override_keys))}"
            )

        # Shallow copy so we don't mutate the original
        result = dict(envelope)

        existing_lp = result.get("layer_payload")
        if existing_lp is not None and not isinstance(existing_lp, dict):
            raise ValueError(
                f"existing layer_payload is not a dict: {type(existing_lp).__name__}"
            )

        # Merge LAN payload under a lan_extension sub-key so it never
        # overwrites Local layer_payload fields
        new_lp = dict(existing_lp or {})
        new_lp["lan_extension"] = lan_payload
        result["layer_payload"] = new_lp

        return result

    # ------------------------------------------------------------------
    # Forward — build batch for Enterprise
    # ------------------------------------------------------------------

    def get_pending_count(self) -> int:
        """Return number of accepted evidence envelopes pending forward."""
        return len(self._pending_for_forward)

    def build_forward_batch(
        self,
        envelopes: list[dict[str, Any]],
        target_layer: str = "enterprise",
        lan_payload: dict[str, Any] | None = None,
    ) -> ForwardBatchResult:
        """Build a JSONL batch for forwarding to Enterprise.

        Each evidence envelope is extended with LAN ``layer_payload``
        (if provided) via ``add_lan_payload``, then serialized.

        Validates each extended envelope. Rejected ones are tracked
        but the batch still proceeds with accepted items.

        Envelopes must include all shared envelope fields.
        Returns ``ForwardBatchResult`` with batch metadata.
        """
        if not envelopes:
            return ForwardBatchResult(
                target_layer=target_layer,
                batch_id="",
                rejected_envelope_ids=(("<batch>", "empty envelope list"),),
            )

        accepted: list[dict[str, Any]] = []
        rejected: list[tuple[str, str]] = []

        for env in envelopes:
            eid: str = env.get("evidence_id", "<unknown>")

            try:
                # Add LAN payload if provided
                if lan_payload is not None:
                    extended = self.add_lan_payload(env, lan_payload)
                else:
                    extended = dict(env)  # shallow copy

                # Validate the extended envelope
                result = validate_envelope(extended)
                if not result.valid:
                    rejected.append((eid, "; ".join(result.errors)))
                    continue

                accepted.append(extended)
            except (ValueError, TypeError) as exc:
                rejected.append((eid, str(exc)))

        if not accepted:
            return ForwardBatchResult(
                target_layer=target_layer,
                batch_id="",
                rejected_envelope_ids=tuple(rejected),
            )

        # Build JSONL
        seq_nums = [e.get("sequence_number", 0) for e in accepted if isinstance(e.get("sequence_number"), int)]
        batch_id = str(uuid.uuid4())
        source_layer = accepted[0].get("layer_id", "lan:unknown")

        header: dict[str, Any] = {
            "batch_id": batch_id,
            "source_layer": source_layer,
            "target_layer": target_layer,
            "sequence_start": min(seq_nums) if seq_nums else 0,
            "sequence_end": max(seq_nums) if seq_nums else 0,
            "evidence_count": len(accepted),
            "sent_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
        }

        lines = [json.dumps(header, sort_keys=True)]
        for env in accepted:
            lines.append(json.dumps(env, sort_keys=True))
        jsonl = "\n".join(lines) + "\n"

        # Track retry for each forwarded item
        for env in accepted:
            eid = env.get("evidence_id", "")
            if eid:
                self._retry_state.setdefault(eid, RetryRecord())

        # Remove forwarded items from pending
        accepted_ids = {e.get("evidence_id", "") for e in accepted}
        self._pending_for_forward = [
            e for e in self._pending_for_forward
            if e.get("evidence_id", "") not in accepted_ids
        ]

        return ForwardBatchResult(
            target_layer=target_layer,
            batch_id=batch_id,
            forwarded_envelope_ids=tuple(e.get("evidence_id", "") for e in accepted),
            rejected_envelope_ids=tuple(rejected),
        )

    def build_forward_jsonl(
        self,
        envelopes: list[dict[str, Any]],
        target_layer: str = "enterprise",
        lan_payload: dict[str, Any] | None = None,
    ) -> str:
        """Build raw JSONL string for forwarding to Enterprise.

        Convenience wrapper around ``build_forward_batch`` that returns
        just the JSONL text. Empty if all rejected.
        """
        result = self.build_forward_batch(envelopes, target_layer, lan_payload)
        if not result.forwarded_envelope_ids:
            return ""

        # Reconstruct JSONL from the batch_id
        # (we avoid double-serialization by rebuilding cleanly)
        accepted = []
        for env in envelopes:
            eid = env.get("evidence_id", "")
            if eid in result.forwarded_envelope_ids:
                try:
                    if lan_payload is not None:
                        ext = self.add_lan_payload(env, lan_payload)
                    else:
                        ext = dict(env)
                    accepted.append(ext)
                except (ValueError, TypeError):
                    pass

        if not accepted:
            return ""

        seq_nums = [e.get("sequence_number", 0) for e in accepted if isinstance(e.get("sequence_number"), int)]
        source_layer = accepted[0].get("layer_id", "lan:unknown")

        header: dict[str, Any] = {
            "batch_id": result.batch_id,
            "source_layer": source_layer,
            "target_layer": target_layer,
            "sequence_start": min(seq_nums) if seq_nums else 0,
            "sequence_end": max(seq_nums) if seq_nums else 0,
            "evidence_count": len(accepted),
            "sent_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
        }

        lines = [json.dumps(header, sort_keys=True)]
        for env in accepted:
            lines.append(json.dumps(env, sort_keys=True))
        return "\n".join(lines) + "\n"

    # ------------------------------------------------------------------
    # Retry state
    # ------------------------------------------------------------------

    def record_retry(self, evidence_id: str) -> int | None:
        """Record a retry attempt for *evidence_id*.

        Returns next delay in ms, or ``None`` for permanent failure.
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
        """Clear retry state after successful forward."""
        self._retry_state.pop(evidence_id, None)

    def has_pending_retries(self) -> bool:
        """True if any evidence has retry state without permanent failure."""
        return any(
            not r.permanent_failure and r.attempt > 0
            for r in self._retry_state.values()
        )
