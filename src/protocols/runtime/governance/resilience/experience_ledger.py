"""Experience Ledger — the Continuity Layer (WQ-LEARN-03).

A read-only, time-ordered PROJECTION over the existing learning lifecycle
receipt chain (``learning_receipts.jsonl``). It surfaces the lessons the system
has already approved/applied — "what have we learned and applied, in order,
across cycles" — WITHOUT a new store, WITHOUT a new approval path, and WITHOUT
re-implementing the lifecycle.

Design: ``team/handoffs/WQ-LEARN-03_architect_design.md`` (REQ-LEARN-03-001..013).

Reader-only discipline (REQ-003 / REQ-010): this module imports NO lifecycle
transition function (``submit_observation``/``promote_*``/``approve_proposal``/
``apply_approved``/``reject``/``withdraw``). Its only lifecycle dependency is the
READ-side ``LearningReceiptLedger`` plus the read schema symbols. It appends
nothing; it approves nothing.

The ONE honest constraint (REQ-007, design §2.1): ``LearningReceiptLedger.replay``
does NOT retain the original ``proposed_policy_delta`` — only its hash
(``learning_lifecycle.py:323-331``). The rich LEARN-02 evidence body
(``supporting_receipt_ids``, ``dimension_labels``, verdict text) is therefore NOT
reconstructable from the receipt stream and is an explicit non-goal. The
``dimension_key`` IS recoverable because the LEARN-02 ``proposal_id`` deterministic
format ``learn02-<dimension_key>-<verdict>`` is itself stored in the receipt;
parsing it is derive-on-read. Fields that cannot be sourced from receipts are left
``None`` — never fabricated.
"""
from __future__ import annotations

from dataclasses import dataclass

from .learning_lifecycle import LearningReceiptLedger
from .learning_receipt import (
    LearningProposal,
    LearningState,
    ProposalNotFoundError,
)
from .store import ResilienceStore

# LEARN-02 proposal_id format prefix (generalization_engine.proposal_id_for):
# f"learn02-{dimension_key}-{verdict.value}". REQ-007.
_LEARN02_PREFIX = "learn02-"


@dataclass(frozen=True)
class Lesson:
    """Immutable projection of one approved/applied learning proposal (design §2).

    A view object projected from receipts — NOT a stored row. Never persisted.
    """

    proposal_id: str
    state: LearningState
    lesson_author: str
    proposed_at: str
    approved_by: str
    approved_at: str
    applied_at: str | None
    applied_by: str | None
    payload_hash: str
    pattern_source: str
    dimension_key: str | None
    history_receipt_ids: tuple[str, ...]


def _parse_dimension_key(proposal_id: str) -> str | None:
    """REQ-007 — recover dimension_key from the LEARN-02 proposal_id ONLY.

    Format is ``learn02-<dimension_key>-<verdict>``; the verdict is the final
    hyphen segment, so dimension_key is everything between the prefix and the
    last hyphen. Returns ``None`` when the id does not match the LEARN-02 format.
    Never reconstructs the LEARN-02 payload body.
    """
    if not proposal_id.startswith(_LEARN02_PREFIX):
        return None
    remainder = proposal_id[len(_LEARN02_PREFIX):]
    dimension_key, sep, _verdict = remainder.rpartition("-")
    if not sep or not dimension_key:
        return None
    return dimension_key


class ExperienceLedger:
    """Read-only projection over LearningReceiptLedger — the Continuity Layer.

    Constructs nothing in the receipt stream; appends nothing; approves nothing
    (design §4/§5, REQ-003/010).
    """

    def __init__(self, store: ResilienceStore | None = None) -> None:
        # Reader-only: hold the replay-capable ledger. No transition function
        # is imported or referenced (REQ-003).
        self._ledger = LearningReceiptLedger(store=store)

    # ----------------------------------------------------------- internal pure
    def _proposal_ids(self) -> list[str]:
        """Distinct proposal_ids present in the receipt stream (pure read)."""
        seen: dict[str, None] = {}
        for receipt in self._ledger._all_receipts():
            seen.setdefault(receipt.proposal_id, None)
        return list(seen)

    def _project(self, proposal: LearningProposal) -> Lesson:
        """REQ-004 — pure projector: pull each §2 field from history receipts
        by matching ``to_state``. ``approved``/``applied`` facts come from their
        respective transition receipts; ``payload_hash`` is stable across the
        chain (``_check_hash_invariant``)."""
        first = proposal.history[0]  # submit_observation receipt
        approved = next(
            r for r in proposal.history if r.to_state is LearningState.approved
        )
        applied = next(
            (r for r in proposal.history if r.to_state is LearningState.applied),
            None,
        )
        return Lesson(
            proposal_id=proposal.proposal_id,
            state=proposal.current_state,
            lesson_author=proposal.observation_author,
            proposed_at=first.recorded_at,
            approved_by=approved.actor_id,
            approved_at=approved.recorded_at,
            applied_at=applied.recorded_at if applied is not None else None,
            applied_by=applied.actor_id if applied is not None else None,
            payload_hash=proposal.history[-1].payload_hash,
            pattern_source=proposal.pattern_source,
            dimension_key=_parse_dimension_key(proposal.proposal_id),
            history_receipt_ids=tuple(r.receipt_id for r in proposal.history),
        )

    # ------------------------------------------------------------- read API
    def lessons(self, *, since: str | None = None) -> list[Lesson]:
        """REQ-005 — all APPLIED lessons, time-ordered ascending by
        ``(applied_at, last receipt_id)``. Inclusion rule: ``current_state ==
        LearningState.applied`` ONLY. ``since`` filters on ``applied_at >= since``.
        """
        out: list[Lesson] = []
        for proposal_id in self._proposal_ids():
            proposal = self._ledger.replay(proposal_id)
            if proposal.current_state is not LearningState.applied:
                continue
            lesson = self._project(proposal)
            if since is not None and (
                lesson.applied_at is None or lesson.applied_at < since
            ):
                continue
            out.append(lesson)
        out.sort(key=lambda x: (x.applied_at, x.history_receipt_ids[-1]))
        return out

    def pending_lessons(self) -> list[Lesson]:
        """REQ-006 — APPROVED-but-not-yet-APPLIED proposals, time-ordered by
        ``(approved_at, last receipt_id)``. Inclusion rule: ``current_state ==
        LearningState.approved`` ONLY. ``applied_at``/``applied_by`` are ``None``.
        NEVER merged with ``lessons()``."""
        out: list[Lesson] = []
        for proposal_id in self._proposal_ids():
            proposal = self._ledger.replay(proposal_id)
            if proposal.current_state is not LearningState.approved:
                continue
            out.append(self._project(proposal))
        out.sort(key=lambda x: (x.approved_at, x.history_receipt_ids[-1]))
        return out

    def lessons_for(self, dimension_key: str) -> list[Lesson]:
        """REQ-008 — applied lessons whose parsed ``dimension_key`` exactly
        equals the argument. Subset of ``lessons()``; same ordering. Lessons
        whose ``dimension_key`` is ``None`` are never returned here."""
        return [
            lesson
            for lesson in self.lessons()
            if lesson.dimension_key is not None
            and lesson.dimension_key == dimension_key
        ]

    def lesson(self, proposal_id: str) -> Lesson | None:
        """REQ-009 — single-proposal projection. Delegates to
        ``LearningReceiptLedger.replay``; ``ProposalNotFoundError`` -> ``None``.
        Returns ``None`` if the replayed state is neither ``applied`` nor
        ``approved``."""
        try:
            proposal = self._ledger.replay(proposal_id)
        except ProposalNotFoundError:
            return None
        if proposal.current_state not in (
            LearningState.applied,
            LearningState.approved,
        ):
            return None
        return self._project(proposal)
