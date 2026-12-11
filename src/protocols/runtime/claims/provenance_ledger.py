"""WQ-UNI-3359 Prompt and Generation Provenance Ledger.

Every piece of AI-assisted public content (blog, marketing copy, social post,
audit narrative, pitch text) carries a provenance record: prompt hash,
model/tool identity, reviewer, evidence refs, final-edit status.

The ledger is append-only: revisions are added as new rows that link back to
their predecessor via ``prior_version_id``. Existing rows are never mutated
or removed.

Out of scope (per architect design):
- Storing full prompts (hash only).
- Per-token attribution.
- Multi-modal asset provenance (text only in v1).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Callable, Optional

from src.protocols.runtime.decision_artifact.claim_provenance import (
    ClaimOrigin,
    ClaimProvenanceRecord,
    ClaimSupportStatus,
    GenerationProvenanceCategory,
    make_claim_record,
)


class FinalEditStatus(str, Enum):
    """Final editorial state of an AI-assisted artifact."""

    ai_only = "ai_only"
    human_reviewed = "human_reviewed"
    human_edited = "human_edited"
    human_authored = "human_authored"


class ValidationError(ValueError):
    """Raised when a GenerationProvenance row fails schema validation."""


class MissingProvenanceError(LookupError):
    """Raised when a public surface tries to render content without provenance."""


class UnknownClaimError(LookupError):
    """Raised when ``attach_to_claim`` is called with an unrecognised claim_id."""


# Mapping from final-edit status to the generation-provenance category used by
# ``ClaimProvenanceRecord`` (WQ-UNI-3335). ``human_authored`` artifacts are not
# model generations even when an AI tool was used in the workflow.
_CATEGORY_BY_STATUS: dict[FinalEditStatus, GenerationProvenanceCategory] = {
    FinalEditStatus.ai_only: GenerationProvenanceCategory.model_generated,
    FinalEditStatus.human_reviewed: GenerationProvenanceCategory.model_assisted,
    FinalEditStatus.human_edited: GenerationProvenanceCategory.model_assisted,
    FinalEditStatus.human_authored: GenerationProvenanceCategory.human_authored,
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class GenerationProvenance:
    """Frozen provenance row for a published content artifact.

    ``prior_version_id`` links revisions in an append-only chain. ``human_reviewer``
    MUST be empty when ``final_edit_status == ai_only``: the ai_only label
    asserts that no human reviewed the content, so a non-empty reviewer would
    contradict the label (REQ-1 acceptance criterion).
    """

    content_id: str
    prompt_hash: str
    model_id: str
    tool_chain: tuple[str, ...]
    evidence_refs: tuple[str, ...]
    human_reviewer: str
    final_edit_status: FinalEditStatus
    created_at: str = field(default_factory=_utc_now)
    prior_version_id: Optional[str] = None
    version_id: str = ""

    def __post_init__(self) -> None:
        if not self.content_id:
            raise ValidationError("content_id required")
        if not self.prompt_hash:
            raise ValidationError("prompt_hash required")
        if not self.model_id:
            raise ValidationError("model_id required")
        if not isinstance(self.tool_chain, tuple):
            raise ValidationError("tool_chain must be tuple")
        if not isinstance(self.evidence_refs, tuple):
            raise ValidationError("evidence_refs must be tuple")
        if not isinstance(self.final_edit_status, FinalEditStatus):
            raise ValidationError("final_edit_status must be FinalEditStatus")
        if not self.created_at:
            raise ValidationError("created_at required")
        if (
            self.final_edit_status == FinalEditStatus.ai_only
            and self.human_reviewer
        ):
            raise ValidationError(
                "ai_only final_edit_status is incompatible with a human_reviewer"
            )
        if not self.version_id:
            # Default version_id derived from content + created_at + prior link;
            # callers may override for deterministic ids.
            object.__setattr__(
                self,
                "version_id",
                f"{self.content_id}@{self.created_at}",
            )

    def to_claim_provenance_record(
        self,
        *,
        decision_id: str,
        claim_text: str,
        support_status: ClaimSupportStatus = ClaimSupportStatus.unknown,
        notes: Optional[str] = None,
    ) -> ClaimProvenanceRecord:
        """Adapt this provenance row to a ``ClaimProvenanceRecord``.

        ``human_authored`` rows are recorded with ``ClaimOrigin.human_attested``;
        all other statuses are model-derived. ``evidence_refs`` are forwarded
        as ``support_refs`` so admissibility checks see the same backing.
        """
        category = _CATEGORY_BY_STATUS[self.final_edit_status]
        origin = (
            ClaimOrigin.human_attested
            if self.final_edit_status == FinalEditStatus.human_authored
            else ClaimOrigin.model_derived
        )
        return make_claim_record(
            decision_id=decision_id,
            claim_text=claim_text,
            origin=origin,
            support_status=support_status,
            support_refs=list(self.evidence_refs),
            notes=notes,
            created_at=self.created_at,
            generation_provenance=category,
        )


class ProvenanceLedger:
    """Append-only ledger keyed by ``content_id``.

    Revisions for the same ``content_id`` are appended in order; lookup returns
    the full chain. Rows are never deleted or rewritten.

    ``claim_exists`` is a caller-supplied predicate used by ``attach_to_claim``
    to validate the target claim_id. The ledger does not own the claim store,
    so it cannot validate ids on its own; injecting a predicate keeps the
    coupling explicit.
    """

    def __init__(
        self,
        claim_exists: Optional[Callable[[str], bool]] = None,
    ) -> None:
        self._rows_by_content: dict[str, list[GenerationProvenance]] = {}
        self._claims_by_content: dict[str, set[str]] = {}
        self._claim_exists = claim_exists or (lambda _claim_id: False)

    # ------------------------------------------------------------------
    # REQ-2: append-only ledger
    # ------------------------------------------------------------------

    def append(self, row: GenerationProvenance) -> GenerationProvenance:
        """Append a provenance row.

        Validates that ``prior_version_id`` (when set) names an existing
        version for the same ``content_id``. Rows with the same ``version_id``
        as an already-stored row are rejected to preserve immutability.
        """
        history = self._rows_by_content.setdefault(row.content_id, [])
        if row.prior_version_id is not None:
            known = {r.version_id for r in history}
            if row.prior_version_id not in known:
                raise ValidationError(
                    f"prior_version_id {row.prior_version_id!r} not in history "
                    f"for content_id {row.content_id!r}"
                )
        if any(r.version_id == row.version_id for r in history):
            raise ValidationError(
                f"version_id {row.version_id!r} already exists for content_id "
                f"{row.content_id!r}; ledger is append-only"
            )
        history.append(row)
        return row

    def history(self, content_id: str) -> list[GenerationProvenance]:
        """Return all rows for a content_id in append order."""
        return list(self._rows_by_content.get(content_id, ()))

    def latest(self, content_id: str) -> Optional[GenerationProvenance]:
        """Return the most recent row for a content_id, or None."""
        history = self._rows_by_content.get(content_id)
        if not history:
            return None
        return history[-1]

    # ------------------------------------------------------------------
    # REQ-3: claim attachment
    # ------------------------------------------------------------------

    def attach_to_claim(self, content_id: str, claim_id: str) -> None:
        """Link a provenance content_id to a known claim_id.

        Same content_id may be attached to multiple claims (e.g. one blog
        post backing several published claims). Unknown ``claim_id`` raises
        ``UnknownClaimError``; ``content_id`` with no recorded rows raises
        ``ValidationError``.
        """
        if content_id not in self._rows_by_content:
            raise ValidationError(
                f"content_id {content_id!r} has no provenance rows"
            )
        if not self._claim_exists(claim_id):
            raise UnknownClaimError(
                f"claim_id {claim_id!r} is not registered in the claim store"
            )
        self._claims_by_content.setdefault(content_id, set()).add(claim_id)

    def claims_for(self, content_id: str) -> set[str]:
        """Return the set of claim ids linked to a content_id."""
        return set(self._claims_by_content.get(content_id, ()))
