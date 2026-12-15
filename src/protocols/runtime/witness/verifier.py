"""Witness independent verifier (WQ-ARCH-01).

A *separable* component that re-checks a produced enforcement decision / its
trust receipt through a path that does NOT depend on the gate that produced it,
and emits a Witness **VERDICT** (not a log line).

North star — Witness tetrad: the author of a claim (``EnforcementGate`` /
``build_pilot_receipt``) cannot be its own final verifier.

Independence invariant (REQ-ARCH01-006): this module MUST NOT import
``runtime.compliance.invariant.enforcement_gate`` and MUST NOT call
``build_pilot_receipt``. It forms its verdict only from:

* recomputing the receipt's own integrity hashes (``_evidence_hash`` /
  ``_lineage_hash``) over the receipt's ``to_dict()`` content and comparing to
  the stored hashes, and
* verifying an Ed25519 signature over the receipt payload using the *witness*
  public key from ``bootstrap_keypair()`` — a different authority than the
  producer.

A negative test (tamper a field -> BLOCK) is the structural proof this is not a
stub returning ``True``.
"""

from __future__ import annotations

import base64
import json
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric import ed25519

# Independent re-verification path — receipt hash recompute (NOT build_pilot_receipt).
from src.protocols.runtime.pilot.receipt import (
    PilotTrustReceipt,
    _evidence_hash,
    _lineage_hash,
)

# Separate authority source — the witness keypair, distinct from the gate.
from src.protocols.runtime.compliance.admissibility.witness_keys import (
    WITNESS_KEY_ID,
    canonicalise,
    payload_hash,
)
from src.protocols.runtime.substrate.schema import GateVerdict

logger = logging.getLogger(__name__)

# Same on-disk audit log as the other Witness emitters (fail-soft, additive).
WITNESS_LOG_RELPATH = Path("runtime_state") / "witness_events.jsonl"


@dataclass(frozen=True)
class WitnessVerdict:
    """Arbiter output of the independent verifier (REQ-ARCH01-001)."""

    verdict: GateVerdict
    receipt_id: str
    checks: tuple[tuple[str, bool], ...]
    reasons: tuple[str, ...]
    verified_at: str
    verifier_authority: str = WITNESS_KEY_ID


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _aggregate(
    receipt_id: str,
    checks: list[tuple[str, bool]],
    reasons: list[str],
) -> WitnessVerdict:
    """Verdict aggregation (REQ-ARCH01-005): PASS iff every executed check
    passed; else BLOCK (fail-closed)."""
    passed_all = all(ok for _, ok in checks) and len(checks) > 0
    verdict = GateVerdict.PASS if passed_all else GateVerdict.BLOCK
    return WitnessVerdict(
        verdict=verdict,
        receipt_id=receipt_id,
        checks=tuple(checks),
        reasons=tuple(reasons),
        verified_at=_now_iso(),
    )


def verify_receipt(
    receipt: PilotTrustReceipt,
    *,
    witness_public_key: Optional[ed25519.Ed25519PublicKey] = None,
    signature_b64: Optional[str] = None,
    prior_evidence_hash: Optional[str] = None,
) -> WitnessVerdict:
    """Independently re-verify a single trust receipt.

    REQ-ARCH01-002: recompute ``_evidence_hash`` over the receipt's content
    (the function itself excludes the two hash fields) and compare to
    ``receipt.evidence_hash``.

    REQ-ARCH01-003: recompute ``_lineage_hash(receipt.lineage_ref,
    prior_evidence_hash)`` and compare to ``receipt.lineage_hash``
    (``prior_evidence_hash=None`` => anchor case).

    REQ-ARCH01-004: when ``signature_b64`` is provided, verify the Ed25519
    signature over ``payload_hash(canonicalise(receipt.to_dict()))`` using the
    *witness* authority (``witness_public_key``), NOT the gate.

    REQ-ARCH01-005: PASS iff every executed check passed; else BLOCK.
    """
    content = receipt.to_dict()
    checks: list[tuple[str, bool]] = []
    reasons: list[str] = []

    # (a) evidence-hash recompute — independent integrity re-check.
    recomputed_evidence = _evidence_hash(content)
    evidence_ok = recomputed_evidence == receipt.evidence_hash
    checks.append(("evidence_hash", evidence_ok))
    if not evidence_ok:
        reasons.append(
            f"evidence_hash mismatch: recomputed {recomputed_evidence} != "
            f"stored {receipt.evidence_hash}"
        )

    # (b) lineage-hash recompute — independent chain-link re-check.
    recomputed_lineage = _lineage_hash(receipt.lineage_ref, prior_evidence_hash)
    lineage_ok = recomputed_lineage == receipt.lineage_hash
    checks.append(("lineage_hash", lineage_ok))
    if not lineage_ok:
        reasons.append(
            f"lineage_hash mismatch: recomputed {recomputed_lineage} != "
            f"stored {receipt.lineage_hash}"
        )

    # (c) authority re-check — Ed25519 signature under the WITNESS key.
    if signature_b64 is not None:
        if witness_public_key is None:
            checks.append(("authority_signature", False))
            reasons.append(
                "signature supplied but no witness_public_key provided "
                "(fail-closed)"
            )
        else:
            signed_payload = payload_hash(canonicalise(content)).encode("utf-8")
            try:
                witness_public_key.verify(
                    _b64url_decode(signature_b64), signed_payload
                )
                checks.append(("authority_signature", True))
            except InvalidSignature:
                checks.append(("authority_signature", False))
                reasons.append("authority_signature invalid under witness key")

    return _aggregate(receipt.receipt_id, checks, reasons)


def _b64url_decode(signature_b64: str) -> bytes:
    """Decode a base64url signature, restoring stripped ``=`` padding
    (``witness_keys.sign`` strips padding via ``_b64url``)."""
    pad = "=" * (-len(signature_b64) % 4)
    return base64.urlsafe_b64decode(signature_b64 + pad)


def verify_chain_independently(store) -> WitnessVerdict:
    """Chain-level verifier (REQ-ARCH01-007).

    Delegates to ``store.verify_chain()`` (which recomputes the SHA-256 chain
    independently of the gate). Empty mismatch list => PASS; otherwise BLOCK
    listing the mismatched ``receipt_id``s in ``reasons``.
    """
    mismatches = store.verify_chain()
    if not mismatches:
        return WitnessVerdict(
            verdict=GateVerdict.PASS,
            receipt_id="<chain>",
            checks=(("chain_integrity", True),),
            reasons=(),
            verified_at=_now_iso(),
        )
    return WitnessVerdict(
        verdict=GateVerdict.BLOCK,
        receipt_id="<chain>",
        checks=(("chain_integrity", False),),
        reasons=tuple(f"chain mismatch at receipt_id={rid}" for rid in mismatches),
        verified_at=_now_iso(),
    )


def emit_witness_verdict(
    verdict: WitnessVerdict,
    *,
    project_root: Optional[Path] = None,
) -> str:
    """Emit a ``witness.verdict`` event to the Witness JSONL audit log
    (REQ-ARCH01-008).

    Additive, fail-soft sibling of ``runtime.witness.emitter`` helpers: appends
    one JSONL line, logs but never raises on write failure. Returns the
    generated ``event_id``.
    """
    event_id = str(uuid.uuid4())
    event = {
        "event_id": event_id,
        "event_type": "witness.verdict",
        "emitted_at": _now_iso(),
        "emitted_by": "runtime.witness.verifier",
        "ticket_ref": "WQ-ARCH-01",
        "verdict": verdict.verdict.value,
        "receipt_id": verdict.receipt_id,
        "checks": [list(c) for c in verdict.checks],
        "reasons": list(verdict.reasons),
        "verifier_authority": verdict.verifier_authority,
        "verified_at": verdict.verified_at,
    }
    witness_path = (project_root or Path.cwd()) / WITNESS_LOG_RELPATH
    try:
        witness_path.parent.mkdir(parents=True, exist_ok=True)
        with open(witness_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
    except Exception as exc:  # pragma: no cover - fail-soft I/O guard
        logger.error("[witness-verdict] witness log write failed (%s)", exc)

    return event_id
