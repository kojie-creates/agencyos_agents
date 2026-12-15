"""WQ-UNI-3373 REQ-3373-2 — Manifest schema + self-check.

A compressor / summarizer / dispatch-brief builder MUST emit a
ContextManifest whose `required_fields` block is fully populated.
`manifest_self_check` raises ManifestSelfCheckError if any required
field is missing or structurally empty in a way that defeats the
preservation contract.

See protocol.md for the human-readable specification.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Iterable

from src.protocols.runtime.governance.context_fidelity.schema import (
    ContextManifest,
    LastVerifiedGroundTruth,
    RequiredFields,
)

# Canonical list of required-field names. Mirrors design §5.4.
REQUIRED_FIELDS: tuple[str, ...] = (
    "ticket_ids",
    "current_stage",
    "open_commitments",
    "unresolved_blockers",
    "last_verified_ground_truth",
)


class ManifestSelfCheckError(ValueError):
    """Raised when a manifest violates the preservation contract."""


def build_manifest(
    *,
    session_id: str,
    ticket_ids: Iterable[str],
    current_stage: str,
    open_commitments: Iterable[str],
    unresolved_blockers: Iterable[str],
    last_verified_ground_truth: LastVerifiedGroundTruth | dict[str, Any],
    optional_fields: dict[str, Any] | None = None,
    manifest_id: str | None = None,
    generated_at: str | None = None,
) -> ContextManifest:
    """Construct a ContextManifest. Pure factory — does not self-check."""
    if isinstance(last_verified_ground_truth, dict):
        gt = LastVerifiedGroundTruth.from_dict(last_verified_ground_truth)
    else:
        gt = last_verified_ground_truth
    return ContextManifest(
        manifest_id=manifest_id or str(uuid.uuid4()),
        session_id=session_id,
        generated_at=generated_at or datetime.now(timezone.utc).isoformat(),
        required_fields=RequiredFields(
            ticket_ids=tuple(ticket_ids),
            current_stage=current_stage,
            open_commitments=tuple(open_commitments),
            unresolved_blockers=tuple(unresolved_blockers),
            last_verified_ground_truth=gt,
        ),
        optional_fields=dict(optional_fields or {}),
    )


def manifest_self_check(manifest: ContextManifest) -> None:
    """Validate that a manifest satisfies the preservation contract.

    Rules:
      - `current_stage` MUST be a non-empty string.
      - `ticket_ids` MUST contain at least one entry.
      - `last_verified_ground_truth.ref` and `.as_of` MUST be non-empty.
      - `open_commitments` and `unresolved_blockers` MAY be empty
        (a session with no open commitments is a valid state) but MUST
        be present as iterable containers — the schema enforces this.

    Raises:
        ManifestSelfCheckError with a list of violations.
    """
    violations: list[str] = []
    rf = manifest.required_fields

    if not rf.current_stage or not rf.current_stage.strip():
        violations.append("current_stage is empty")
    if len(rf.ticket_ids) == 0:
        violations.append("ticket_ids is empty")
    gt = rf.last_verified_ground_truth
    if not gt.ref or not gt.ref.strip():
        violations.append("last_verified_ground_truth.ref is empty")
    if not gt.as_of or not gt.as_of.strip():
        violations.append("last_verified_ground_truth.as_of is empty")

    if violations:
        raise ManifestSelfCheckError(
            "Manifest self-check failed: " + "; ".join(violations)
        )
