"""Enforcement bridge — inputs -> engine -> evidence + integrity (WQ-PILOT-14).

Reads governance_inputs ONLY. Runs the existing pilot engine with the full
v6.0 routing (scenario_decision). Writes decisions + 24-field receipts, then
verifies the lineage chain (F-06) and every receipt's integrity (F-03).
Imports no answer-key helper; run_proof takes no answer-key path — the grade
is computed elsewhere, by score.py.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional, Union

from src.protocols.runtime.pilot.integrity import verify_lineage_chain, verify_receipt_integrity
from src.protocols.runtime.pilot.runner import run_batch
from src.protocols.runtime.pilot.scenarios import scenario_decision
from tools.pilot_proof import warehouse


def run_proof(
    inputs_path: Union[str, Path],
    evidence_path: Union[str, Path],
    *,
    timestamp: Optional[str] = None,
    index_path: Optional[Union[str, Path]] = None,
) -> int:
    """Enforce over the inputs store, persist evidence, verify integrity. Returns row count.

    ``index_path`` is optional (default ``None`` = no indexing): when supplied, the
    derived query index is batch-built AFTER the append-only ``commit()``/``close()``
    (WQ-PILOT-30, post-commit hook). Indexing is a second sequential read of
    already-committed rows — it performs ZERO work inside the per-row enforcement
    loop, so the hot path is never throttled (REQ-4/REQ-17).
    """
    ic = warehouse.connect(inputs_path)
    warehouse.init_inputs(ic)
    rows = warehouse.read_inputs(ic)
    ic.close()  # release the file handle (Windows blocks unlink on open handles)

    receipts = run_batch(rows, decide=scenario_decision, timestamp=timestamp)

    ev = warehouse.connect(evidence_path)
    warehouse.init_evidence(ev)
    receipt_dicts = []
    for r in receipts:
        d = r.to_dict()
        receipt_dicts.append(d)
        warehouse.insert_decision(
            ev, d["ai_action_id"], d["scenario"], d["enforcement_state"], d["evidence_hash"]
        )
        warehouse.insert_receipt(
            ev, d["ai_action_id"], json.dumps(d, ensure_ascii=False, sort_keys=True)
        )
    ev.commit()
    ev.close()

    # WQ-PILOT-30 post-commit batch index hook: runs only when an index path is
    # given, AFTER the source-of-truth commit/close — never inside the loop above.
    if index_path is not None:
        from tools.pilot_proof import receipt_index
        receipt_index.index_batch(evidence_path, index_path)

    break_idx = verify_lineage_chain(receipt_dicts)
    if break_idx is not None:
        raise RuntimeError(f"lineage chain broken at receipt index {break_idx}")
    for d in receipt_dicts:
        if not verify_receipt_integrity(d):
            raise RuntimeError(f"receipt integrity failed: {d['ai_action_id']}")
    return len(receipts)
