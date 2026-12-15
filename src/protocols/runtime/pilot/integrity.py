"""Pilot evidence-integrity verifiers — Methodology §6.1 F-03/F-06/F-08 (WQ-PILOT-04).

Backs the failure modes that are not single-row decisions: receipt tampering
(F-03), broken lineage chains (F-06), and rule misconfiguration (F-08).
Deterministic, stdlib-only.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Optional

_MISCONFIG_SENTINEL = "@MISCONFIG"


def _sha256(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canonical_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def verify_receipt_integrity(receipt: dict[str, Any]) -> bool:
    """Recompute the receipt's evidence_hash and compare. F-03.

    Returns True iff the stored ``evidence_hash`` matches a fresh hash over the
    receipt content (all fields except ``evidence_hash`` and ``lineage_hash``).
    A tampered field changes the hash → False → the action must Block.
    """
    stored = receipt.get("evidence_hash")
    payload = {k: v for k, v in receipt.items() if k not in ("evidence_hash", "lineage_hash")}
    return stored == _sha256(_canonical_json(payload))


def verify_lineage_chain(receipts: list[dict[str, Any]]) -> Optional[int]:
    """Return the index of the first receipt whose lineage link is broken. F-06.

    Per Methodology v6.0 §8.1a the chain is **per encounter**, in order:
      - anchor (first receipt in an encounter): ``lineage_hash`` must equal
        ``sha256(lineage_ref)``, where ``lineage_ref`` is the dbt column-level
        lineage hash;
      - subsequent: ``lineage_ref`` must equal the prior receipt's ``receipt_id``
        and ``lineage_hash`` must equal the prior receipt's ``evidence_hash``.
    Returns ``None`` when intact; otherwise the first break index. A gap from
    concurrent ordering where both endpoints exist and hash correctly is not a
    break (§8.1a).
    """
    prior_by_encounter: dict[str, dict[str, Any]] = {}
    for i, r in enumerate(receipts):
        prior = prior_by_encounter.get(r["encounter_id"])
        if prior is None:
            expected = _sha256(r["lineage_ref"])
        else:
            if r["lineage_ref"] != prior["receipt_id"]:
                return i
            expected = prior["evidence_hash"]
        if r.get("lineage_hash") != expected:
            return i
        prior_by_encounter[r["encounter_id"]] = r
    return None


def detect_rule_misconfiguration(rule_invoked: str) -> bool:
    """True when the invoked rule carries the misconfiguration sentinel. F-08.

    Pilot representation of a logically-invalid governance rule: a rule id
    tagged ``@MISCONFIG`` must Escalate (configuration remediation) rather than
    silently permit the action.
    """
    return _MISCONFIG_SENTINEL in rule_invoked
