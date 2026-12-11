"""Enterprise sync relay intake — WQ-UNI-3323.

Accepts JSONL evidence batches from LAN or direct Local fallback.
Validates every evidence envelope before acceptance.
Emits per-batch acknowledgement with accepted/rejected/partial status.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.evidence.envelope_validator import validate_envelope
from src.protocols.runtime.evidence.idempotency import EnterpriseIdempotencyLayer


# ---------------------------------------------------------------------------
# Batch header schema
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
    for field in BATCH_HEADER_REQUIRED_FIELDS:
        if field not in header:
            errors.append(f"batch_header: missing required field {field!r}")
    return errors


# ---------------------------------------------------------------------------
# Acknowledgement types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AcknowledgementError:
    """Single evidence rejection detail."""
    evidence_id: str
    reason: str
    detail: str


@dataclass(frozen=True)
class BatchAcknowledgement:
    """Enterprise acknowledgement for one sync batch.

    Matches schema from Section 7.4 of cross-layer-evidence-schema.
    """
    batch_id: str
    enterprise_received_at: str
    status: str                     # accepted | partially_accepted | rejected
    accepted_evidence_ids: tuple[str, ...] = ()
    rejected_evidence_ids: tuple[str, ...] = ()
    errors: tuple[AcknowledgementError, ...] = ()
    next_expected_sequence: int = 0
    require_re_ack: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Return JSON-safe dict representation."""
        return {
            "batch_id": self.batch_id,
            "enterprise_received_at": self.enterprise_received_at,
            "status": self.status,
            "accepted_evidence_ids": list(self.accepted_evidence_ids),
            "rejected_evidence_ids": list(self.rejected_evidence_ids),
            "errors": [
                {"evidence_id": e.evidence_id, "reason": e.reason, "detail": e.detail}
                for e in self.errors
            ],
            "next_expected_sequence": self.next_expected_sequence,
            "require_re_ack": self.require_re_ack,
        }


# ---------------------------------------------------------------------------
# Enterprise sync relay
# ---------------------------------------------------------------------------


class EnterpriseSyncRelay:
    """Intake relay for cross-layer evidence batches.

    Accepts JSONL batches from LAN or direct Local fallback.
    Validates every evidence envelope before acceptance.
    Emits per-batch acknowledgement.

    When *idempotency* is provided, also deduplicates evidence by
    evidence_id, batch_id, (layer_id, sequence), and receipt_id.

    Does not perform conflict detection (WQ-UNI-3325), audit export,
    or gap detection.
    """

    def __init__(
        self,
        idempotency: EnterpriseIdempotencyLayer | None = None,
    ) -> None:
        self._idempotency = idempotency

    def ingest_batch(self, jsonl_text: str) -> BatchAcknowledgement:
        """Parse and validate a JSONL batch. Return acknowledgement.

        First line MUST be batch header. Subsequent lines are evidence
        envelope dicts (one JSON object per line).

        When idempotency layer is active:
          - Replayed batch (same batch_id) returns cached acknowledgement.
          - Same evidence_id with matching integrity_hash is accepted
            as duplicate (retry after lost ack).
          - Same evidence_id with different integrity_hash is rejected
            as ``duplicate_evidence`` (conflicting payload).
          - Duplicate attempts are recorded in the audit log.
        """
        received_at = _now_iso()

        # --- Split into non-empty lines ---
        lines = [ln for ln in jsonl_text.split("\n") if ln.strip() != ""]
        if not lines:
            return _rejected("", "empty batch", require_re_ack=True)

        # --- Parse batch header ---
        parse_result = _parse_header(lines[0])
        if parse_result is None:
            return _rejected(
                "", "batch header is not a valid JSON object",
                require_re_ack=True,
            )
        header, header_errs = parse_result
        if header_errs:
            return BatchAcknowledgement(
                batch_id=header.get("batch_id", ""),
                enterprise_received_at=received_at,
                status="rejected",
                rejected_evidence_ids=("<header>",),
                errors=tuple(
                    AcknowledgementError(
                        evidence_id="<header>",
                        reason="schema_validation_failed",
                        detail=err,
                    )
                    for err in header_errs
                ),
                require_re_ack=True,
            )

        batch_id = header["batch_id"]

        # --- Check batch replay idempotency ---
        if self._idempotency is not None:
            cached = self._idempotency.get_cached_batch_ack(batch_id)
            if cached is not None:
                return BatchAcknowledgement(
                    batch_id=cached["batch_id"],
                    enterprise_received_at=received_at,
                    status=cached["status"],
                    accepted_evidence_ids=tuple(cached["accepted_evidence_ids"]),
                    rejected_evidence_ids=tuple(cached["rejected_evidence_ids"]),
                    errors=tuple(
                        AcknowledgementError(**e) for e in cached["errors"]
                    ),
                    next_expected_sequence=cached["next_expected_sequence"],
                    require_re_ack=cached["require_re_ack"],
                )

        has_fallback = header.get("source_layer", "").startswith("local:")
        evidence_lines = lines[1:]

        # --- Validate and check idempotency for each evidence line ---
        accepted: list[str] = []
        rejected: list[str] = []
        errors: list[AcknowledgementError] = []

        for i, line in enumerate(evidence_lines):
            self._process_evidence_line(
                line, i + 2, accepted, rejected, errors,
            )

        # --- Determine overall status ---
        status = _compute_status(accepted, rejected)

        # next_expected_sequence from header (placeholder — WQ-UNI-3327
        # will implement actual gap tracking)
        next_seq = header.get("sequence_end", 0) + 1

        ack = BatchAcknowledgement(
            batch_id=batch_id,
            enterprise_received_at=received_at,
            status=status,
            accepted_evidence_ids=tuple(accepted),
            rejected_evidence_ids=tuple(rejected),
            errors=tuple(errors),
            next_expected_sequence=next_seq,
            require_re_ack=bool(rejected),
        )

        # --- Cache batch acknowledgement for replay dedup ---
        if self._idempotency is not None and status in ("accepted", "partially_accepted"):
            self._idempotency.record_batch(batch_id, ack.to_dict())

        return ack

    # ------------------------------------------------------------------
    # Evidence line processing (with idempotency)
    # ------------------------------------------------------------------

    def _process_evidence_line(
        self,
        line: str,
        line_num: int,
        accepted: list[str],
        rejected: list[str],
        errors: list[AcknowledgementError],
    ) -> None:
        """Parse, validate, and idempotency-check one evidence line.

        Appends to accepted/rejected/errors lists.
        """
        # --- Parse JSON ---
        try:
            envelope = json.loads(line)
        except json.JSONDecodeError as e:
            rejected.append(f"<line {line_num}>")
            errors.append(AcknowledgementError(
                evidence_id=f"<line {line_num}>",
                reason="schema_validation_failed",
                detail=f"invalid JSON at line {line_num}: {e}",
            ))
            return

        if not isinstance(envelope, dict):
            rejected.append(f"<line {line_num}>")
            errors.append(AcknowledgementError(
                evidence_id=f"<line {line_num}>",
                reason="schema_validation_failed",
                detail=f"evidence at line {line_num} is not a JSON object",
            ))
            return

        # --- Validate schema ---
        result = validate_envelope(envelope)
        eid: str = envelope.get("evidence_id", f"<line {line_num}>")

        if not result.valid:
            rejected.append(eid)
            errors.append(AcknowledgementError(
                evidence_id=eid,
                reason="schema_validation_failed",
                detail="; ".join(result.errors),
            ))
            return

        # --- Idempotency checks ---
        if self._idempotency is not None:
            existing = self._idempotency.check_evidence_id(eid)
            if existing is not None:
                self._idempotency.log_duplicate_attempt(eid, envelope)

                incoming_hash = envelope.get("integrity_hash", "")
                if incoming_hash == existing.integrity_hash:
                    # Same content — retry after lost acknowledgement.
                    # Accept as duplicate, do not re-process.
                    accepted.append(eid)
                    return
                else:
                    # Conflicting payload — reject.
                    rejected.append(eid)
                    errors.append(AcknowledgementError(
                        evidence_id=eid,
                        reason="duplicate_evidence",
                        detail=(
                            f"evidence_id {eid} already ingested with "
                            f"different integrity_hash; "
                            f"expected {existing.integrity_hash}, "
                            f"got {incoming_hash}"
                        ),
                    ))
                    return

            # --- Record newly seen evidence ---
            incoming_hash = envelope.get("integrity_hash", "")
            self._idempotency.record_evidence(eid, incoming_hash)

            # Track (layer_id, sequence_number) for sequence dedup
            layer_id = envelope.get("layer_id", "")
            seq = envelope.get("sequence_number", 0)
            if isinstance(seq, int) and layer_id:
                self._idempotency.record_layer_sequence(layer_id, seq, eid)

            # Track receipt_id for receipt dedup
            receipt_id = envelope.get("receipt_id", "")
            if receipt_id:
                self._idempotency.record_receipt(receipt_id)

        # --- Accept ---
        accepted.append(eid)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    """Return current UTC timestamp in ISO 8601 format."""
    return datetime.now(timezone.utc).isoformat()


def _rejected(batch_id: str, detail: str, *,
              require_re_ack: bool = False) -> BatchAcknowledgement:
    """Return a simple rejected acknowledgement."""
    return BatchAcknowledgement(
        batch_id=batch_id,
        enterprise_received_at=_now_iso(),
        status="rejected",
        rejected_evidence_ids=("<batch>",),
        errors=(AcknowledgementError(
            evidence_id="<batch>",
            reason="schema_validation_failed",
            detail=detail,
        ),),
        require_re_ack=require_re_ack,
    )


def _parse_header(
    line: str,
) -> tuple[dict[str, Any], list[str]] | None:
    """Parse batch header line. Returns (header_dict, errors) or None if not JSON object."""
    try:
        obj = json.loads(line)
    except json.JSONDecodeError:
        return None

    if not isinstance(obj, dict):
        return None

    errs = _validate_batch_header(obj)
    return obj, errs



def _compute_status(accepted: list[str], rejected: list[str]) -> str:
    """Determine batch status from accepted/rejected lists."""
    if accepted and not rejected:
        return "accepted"
    if not accepted and rejected:
        return "rejected"
    if accepted and rejected:
        return "partially_accepted"
    # No evidence lines at all — empty batch accepted
    return "accepted"
