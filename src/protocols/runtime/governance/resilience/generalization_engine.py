"""Generalization engine — aggregate verdicts into candidate lessons (WQ-LEARN-02).

Self-learning loop item 2/3. Item 1 (WQ-LEARN-01 outcome-feedback channel) and
the receipt -> signature resolver (WQ-LEARN-04 ``pattern_link.resolve_signature``)
are both SHIPPED + MERGED; this module CONSUMES them — it builds no adapter and
re-derives no signature logic.

Per ``team/handoffs/WQ-LEARN-02_architect_design.md`` (REQ-LEARN-02-001..012):

- For each decision receipt that carries >= 1 verdict label, read the latest
  verdict via :func:`verdict_followup.followups_for` (REQ-006), resolve its
  ``PatternSignature`` via the shipped :func:`pattern_link.resolve_signature`
  (REQ-001/002), and skip the decision when no signature resolves — never
  synthesize a placeholder (REQ-003).
- Group by EXACT equality of ``(PatternSignature.dimension_key, FollowupVerdict)``
  — no fuzzy/semantic/distance matching anywhere (REQ-004).
- Emit one candidate lesson per group of ``count >= N`` (N = 3, inclusive,
  module-level constant, not configurable; REQ-005).
- Dedup on a deterministic group-identity ``proposal_id =
  f"learn02-{dimension_key}-{verdict_value}"``; skip if the ledger already has
  it (REQ-007). The key NEVER incorporates member receipt ids or a timestamp.
- Emit ONLY via :func:`learning_lifecycle.submit_observation` (REQ-008). The
  engine never imports or calls any other lifecycle transition — author
  separation is preserved by leaving promotion/approval to the existing
  ``approve_proposal`` ``AuthorityConflictError`` invariant (REQ-009).

Pure/effect split (REQ-010): STEPS 1-5 (read-rows / group / threshold /
dedup-decision) are expressed as pure functions over already-fetched verdict
rows + resolved signatures + a ledger-existence predicate, unit-testable
without the live store — matching the ``action_memory.observe`` /
``evaluate_thresholds`` discipline. STEP 6 (``submit_observation``) is the only
side effect.

v2 (NOT built, no scaffolding; REQ-012): fuzzy/semantic clustering and
configurable/per-signature thresholds are out of scope.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Mapping, Optional

from src.protocols.runtime.decision_artifact.pattern_link import resolve_signature
from src.protocols.runtime.decision_artifact.storage.verdict_followup import (
    ACTION_TYPE as VERDICT_ACTION_TYPE,
    FollowupVerdict,
    followups_for,
)
from src.protocols.runtime.governance.infrastructure.pattern_signature import PatternSignature
from src.protocols.runtime.governance.resilience.learning_lifecycle import (
    LearningReceiptLedger,
    submit_observation as _real_submit_observation,
)
from src.protocols.runtime.governance.resilience.learning_receipt import ProposalNotFoundError

# REQ-005 — single module-level threshold constant. Inclusive at N. Not
# configurable, not per-signature (v2 deferral, REQ-012). N=3 aligns with the
# system's first confidence step (action_memory.confidence_for_count).
N = 3

SCHEMA_VERSION = "1"
LESSON_KIND = "aggregated_verdict"


# --------------------------------------------------------------------- pure core
@dataclass
class _CandidateGroup:
    """Mutable accumulator for one ``(dimension_key, verdict)`` group."""

    dimension_key: str
    verdict: FollowupVerdict
    signature: PatternSignature
    receipt_ids: list[str] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.receipt_ids)


def latest_verdict(rows: list[dict]) -> Optional[FollowupVerdict]:
    """STEP 1 (pure) — the authoritative verdict for one decision.

    ``rows`` are ``verdict_followup`` rows as returned by ``followups_for``
    (ascending by ``sequence_number``). The latest label is the last element
    (REQ-006). The verdict value lives in the row's ``decision_reason``
    canonical-JSON payload under ``followup_verdict``. Returns ``None`` when
    there are no rows (the decision carries no verdict and is skipped).
    """
    if not rows:
        return None
    latest = rows[-1]
    payload = json.loads(latest["decision_reason"])
    return FollowupVerdict(payload["followup_verdict"])


def group_decisions(
    resolved: Iterable[tuple[str, FollowupVerdict, Optional[PatternSignature]]],
) -> dict[tuple[str, FollowupVerdict], _CandidateGroup]:
    """STEPS 2-3 (pure) — exact-match grouping (REQ-003/004).

    ``resolved`` is an iterable of ``(decision_receipt_id, verdict, signature)``.
    A ``None`` signature means the receipt was unresolvable: the decision is
    excluded from all groups and NEVER given a synthesized placeholder
    (REQ-003). Grouping is exact equality on ``(dimension_key, verdict)`` only —
    no fuzzy/semantic matching (REQ-004).
    """
    groups: dict[tuple[str, FollowupVerdict], _CandidateGroup] = {}
    for decision_receipt_id, verdict, signature in resolved:
        if signature is None:  # REQ-003 skip-on-unresolved, never synthesize
            continue
        key = (signature.dimension_key, verdict)
        group = groups.get(key)
        if group is None:
            group = _CandidateGroup(
                dimension_key=signature.dimension_key,
                verdict=verdict,
                signature=signature,
            )
            groups[key] = group
        group.receipt_ids.append(decision_receipt_id)
    return groups


def proposal_id_for(dimension_key: str, verdict: FollowupVerdict) -> str:
    """REQ-007 — deterministic group-identity dedup key.

    Stable as the count grows; NEVER incorporates member receipt ids or a run
    timestamp, so a group emits exactly once.
    """
    return f"learn02-{dimension_key}-{verdict.value}"


def candidate_lesson_payload(group: _CandidateGroup, *, aggregated_at: str) -> dict[str, Any]:
    """REQ-011 — descriptive candidate-lesson payload (design §2, exact fields).

    Descriptive evidence only; contains NO executable policy mutation.
    """
    sig = group.signature
    return {
        "schema_version": SCHEMA_VERSION,
        "lesson_kind": LESSON_KIND,
        "dimension_key": group.dimension_key,
        "pattern_kind": sig.kind.value,
        "dimension_labels": list(sig.dimension_labels),
        "followup_verdict": group.verdict.value,
        "supporting_count": group.count,
        "supporting_receipt_ids": list(group.receipt_ids),
        "threshold_n": N,
        "aggregated_at": aggregated_at,
    }


def emittable_groups(
    groups: Mapping[tuple[str, FollowupVerdict], _CandidateGroup],
    *,
    ledger_has: Callable[[str], bool],
) -> list[_CandidateGroup]:
    """STEPS 4-5 (pure) — threshold + idempotency decision (REQ-005/007).

    Returns the groups that should be emitted: ``count >= N`` AND not already
    present in the ledger (per the injected ``ledger_has`` predicate). No side
    effects — the actual ``submit_observation`` call is STEP 6 in :func:`run`.
    """
    out: list[_CandidateGroup] = []
    for group in groups.values():
        if group.count < N:  # REQ-005 — inclusive threshold, skip below N
            continue
        if ledger_has(proposal_id_for(group.dimension_key, group.verdict)):
            continue  # REQ-007 — already emitted, do not double-emit
        out.append(group)
    return out


# --------------------------------------------------------------------- store reads
def enumerate_verdicted_decisions(store: Any) -> list[str]:
    """R3 (store read, kept out of the pure core) — distinct decision ids that
    carry >= 1 verdict label.

    Reads distinct ``parent_receipt_id`` over ``trust_receipts`` rows whose
    ``action_type`` is ``verdict_followup`` (the same table LEARN-01 wrote to).
    Read-only; no new store/table/column (REQ-008 non-goal).
    """
    cur = store._conn.execute(
        "SELECT DISTINCT parent_receipt_id FROM trust_receipts "
        "WHERE action_type = ? AND parent_receipt_id IS NOT NULL "
        "ORDER BY parent_receipt_id",
        (VERDICT_ACTION_TYPE,),
    )
    return [row[0] for row in cur.fetchall()]


def _ledger_has(ledger: LearningReceiptLedger) -> Callable[[str], bool]:
    """Adapt ``LearningReceiptLedger.replay`` into a presence predicate.

    ``replay`` raises ``ProposalNotFoundError`` when the proposal_id is absent
    (REQ-007).
    """

    def has(proposal_id: str) -> bool:
        try:
            ledger.replay(proposal_id)
        except ProposalNotFoundError:
            return False
        return True

    return has


# --------------------------------------------------------------------- orchestrator
def run(
    receipt_store: Any,
    *,
    emitter_id: str,
    resilience_store: Any = None,
    submit_observation: Callable[..., Any] | None = None,
) -> list[str]:
    """Run one aggregation pass and emit candidate lessons (STEPS 1-6).

    Returns the list of ``proposal_id``s emitted this pass.

    ``submit_observation`` is an injectable keyword for testing (mirrors
    ``action_memory.recommend_from_alert``); production callers leave it
    ``None`` so the real ``learning_lifecycle.submit_observation`` is used.
    ``submit_observation`` is the ONLY lifecycle entry point this engine calls
    (REQ-008); no promotion/approval is ever invoked (REQ-009).
    """
    submit_fn = submit_observation if submit_observation is not None else _real_submit_observation

    # STEP 1-2 — read verdicts + resolve signatures (impure edge).
    resolved: list[tuple[str, FollowupVerdict, Optional[PatternSignature]]] = []
    for decision_receipt_id in enumerate_verdicted_decisions(receipt_store):
        rows = followups_for(receipt_store, decision_receipt_id)
        verdict = latest_verdict(rows)
        if verdict is None:  # no verdict — skip
            continue
        signature = resolve_signature(decision_receipt_id, store=receipt_store)
        resolved.append((decision_receipt_id, verdict, signature))

    # STEP 3 — group (pure). STEP 4-5 — threshold + dedup (pure).
    groups = group_decisions(resolved)
    ledger = LearningReceiptLedger(resilience_store)
    to_emit = emittable_groups(groups, ledger_has=_ledger_has(ledger))

    # STEP 6 — the only side effect: emit via submit_observation.
    aggregated_at = datetime.now(timezone.utc).isoformat()
    emitted: list[str] = []
    for group in to_emit:
        proposal_id = proposal_id_for(group.dimension_key, group.verdict)
        submit_fn(
            proposal_id=proposal_id,
            observation_author=emitter_id,
            pattern_source=f"generalization_engine:{group.dimension_key}",
            proposed_policy_delta=candidate_lesson_payload(group, aggregated_at=aggregated_at),
            reason=(
                f"WQ-LEARN-02 exact-match aggregation: "
                f"{group.count} decisions, verdict={group.verdict.value}"
            ),
            store=resilience_store,
        )
        emitted.append(proposal_id)
    return emitted
