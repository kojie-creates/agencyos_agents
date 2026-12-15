"""
Pre-Dispatch EVF Gate — orchestration + audit integration (WQ-UNI-295.2 §1, §6).

``evaluate_brief`` loads the genesis set via :class:`LedgerReader`,
dispatches each entry to the predicate table in :mod:`evaluator`, and
returns a :class:`GatePass` or :class:`GateReject`. Synchronous audit
emission occurs before return. Emission failure raises — the gate
does not return a verdict that was not witnessed.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from src.protocols.runtime.dispatch.gate.brief import Brief
from src.protocols.runtime.dispatch.gate.evaluator import EVALUATORS, evaluate_g7
from src.protocols.runtime.dispatch.gate.ledger_reader import LedgerReader, get_default_reader
from src.protocols.runtime.dispatch.gate.rejection import (
    GatePass,
    GateReject,
    GateVerdict,
    Violation,
)
from src.protocols.runtime.dispatch.gate.testimony import emit_dispatch_admission_testimony


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _is_g7(entry: Dict[str, Any]) -> bool:
    return entry.get("invariant_id") == "G7"


def _evaluate_entry(
    brief: Brief, entry: Dict[str, Any]
) -> Optional[Violation]:
    invariant_id = entry["invariant_id"]
    predicate = entry["predicate"]
    kind = predicate["kind"]
    args = predicate.get("args", {})

    if _is_g7(entry):
        # Route G7 through the composite evaluator for the R9 short-circuit
        # and anchor/block/blacklist arms while keeping the closed-enum
        # dispatch table intact (the entry's ``kind`` remains
        # ``must_contain_section``).
        return evaluate_g7(brief, args, invariant_id)

    evaluator = EVALUATORS[kind]
    return evaluator(brief, args, invariant_id)


def evaluate_brief(
    brief: Brief,
    *,
    audit_log,
    ledger_reader: Optional[LedgerReader] = None,
    region: str = "internal",
    jurisdiction: str = "internal",
    ai_system_id: str = "orin.dispatch.gate",
) -> GateVerdict:
    """Evaluate ``brief`` against the signed genesis invariants.

    Returns ``GatePass`` if every evaluated invariant holds, else
    ``GateReject`` with one violation per failing invariant. Raises
    :class:`LedgerUnavailable` / :class:`LedgerUnsigned` on
    infrastructure failure. Audit emission happens before return; if
    emission fails the exception propagates to the caller.
    """
    reader = ledger_reader if ledger_reader is not None else get_default_reader()
    entries = reader.load_genesis()

    violations: List[Violation] = []
    evaluated_ids: List[str] = []
    for entry in entries:
        # G-meta is a ratification marker — it asserts the operative
        # floor and does not itself carry an executable gate predicate
        # over a brief body. Record it as evaluated for transparency.
        evaluated_ids.append(entry["invariant_id"])
        if entry["invariant_id"] == "G-meta":
            continue
        violation = _evaluate_entry(brief, entry)
        if violation is not None:
            violations.append(violation)

    evaluated_at = _now_iso()

    # WQ-UNI-295.3 §6.2 — construct the verdict first so the Testimony
    # helper can derive the payload from it. Event id is threaded back
    # via dataclass replace-on-return below.
    if violations:
        draft: GateVerdict = GateReject(
            brief_id=brief.brief_id,
            violations=tuple(violations),
            evaluated_invariants=tuple(evaluated_ids),
            audit_event_id="",
            evaluated_at=evaluated_at,
        )
    else:
        draft = GatePass(
            brief_id=brief.brief_id,
            evaluated_invariants=tuple(evaluated_ids),
            audit_event_id="",
            evaluated_at=evaluated_at,
        )

    event_id = emit_dispatch_admission_testimony(
        audit_log,
        brief=brief,
        verdict=draft,
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id=ai_system_id,
    )

    if isinstance(draft, GateReject):
        return GateReject(
            brief_id=draft.brief_id,
            violations=draft.violations,
            evaluated_invariants=draft.evaluated_invariants,
            audit_event_id=event_id,
            evaluated_at=draft.evaluated_at,
        )
    return GatePass(
        brief_id=draft.brief_id,
        evaluated_invariants=draft.evaluated_invariants,
        audit_event_id=event_id,
        evaluated_at=draft.evaluated_at,
    )
