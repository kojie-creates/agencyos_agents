"""
Closure-proof artifact generator for WQ-UNI-295 epic (WQ-UNI-295.4 §4).

Collects per-ticket replay results, produces a signed JSON document
attesting to the epic's meta-governance compliance, and persists it
atomically under ``runtime_state/dispatch_ledger/closure_proofs/``.

Does NOT import ``runtime/compliance/invariant/``.

Design authority: team/handoffs/WQ-UNI-295.4_architect_design.md §4.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

from src.protocols.runtime.dispatch.ledger.replay import (
    BriefSource,
    ReplayTicketResult,
    brief_source_from_on_disk,
    replay_epic_tickets,
)
from src.protocols.runtime.state.role_keys import get_role_signer


# ---------------------------------------------------------------------------
# Artifact schema version
# ---------------------------------------------------------------------------

ARTIFACT_VERSION: str = "1.0"
ARTIFACT_SCHEMA: str = "dispatch_closure_proof.v1"


# ---------------------------------------------------------------------------
# Ledger snapshot hash (§4.3)
# ---------------------------------------------------------------------------

LEDGER_DEFAULT_PATH: Path = (
    Path(__file__).resolve().parents[2]
    / "runtime_state"
    / "dispatch_ledger"
    / "ledger.jsonl"
)


def _ledger_snapshot_hash(log_path: Optional[Path] = None) -> str:
    """Compute a sha256 hex digest of the first 512 bytes of ``ledger.jsonl``."""
    path = log_path or LEDGER_DEFAULT_PATH
    if not path.exists():
        return "ledger_absent"
    with open(path, "rb") as fh:
        chunk = fh.read(512)
    if not chunk:
        return "ledger_empty"
    return hashlib.sha256(chunk).hexdigest()


# ---------------------------------------------------------------------------
# Per-ticket closure proof slice
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PerTicketClosureProof:
    """Closure proof slice for one ticket (design §4.2 in_scope_tickets item)."""

    ticket_id: str
    stage_at_closure: str
    decision: str
    evaluated_invariants: Tuple[str, ...]
    violations: Tuple[Dict[str, Any], ...]
    gate_evidence: str  # audit_event_id


def _from_replay_result(result: ReplayTicketResult) -> PerTicketClosureProof:
    """Project a ``ReplayTicketResult`` into a ``PerTicketClosureProof``."""
    violations = tuple(v.to_dict() for v in result.violations)
    return PerTicketClosureProof(
        ticket_id=result.ticket_id,
        stage_at_closure="closed",
        decision=result.decision,
        evaluated_invariants=result.evaluated_invariants,
        violations=violations,
        gate_evidence=result.brief_id,
    )


# ---------------------------------------------------------------------------
# ClosureProof artifact
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ClosureProof:
    """The full closure-proof artifact (§4.2)."""

    artifact_version: str
    epic_id: str
    tickets_in_scope: Tuple[str, ...]
    gate_version: str
    replay_timestamp: str
    ledger_snapshot_hash: str
    aggregated: Dict[str, Any]
    per_ticket_reports: Tuple[Dict[str, Any], ...]
    witness_tetrad_mapping: Dict[str, str]
    architect_signature: str
    signature_role: str


def build_closure_proof(
    replay_results: List[ReplayTicketResult],
    gate_version: str,
    ledger_log_path: Optional[Path] = None,
    epic_id: str = "WQ-UNI-295",
    tickets_in_scope: Optional[List[str]] = None,
) -> ClosureProof:
    """Assemble a closure-proof artifact from per-ticket replay results.

    The artifact is NOT signed here — call :meth:`sign` to sign it.

    Args:
        replay_results: One ``ReplayTicketResult`` per ticket.
        gate_version: Git hash of the gate module at evaluation time.
        ledger_log_path: Path to ledger.jsonl. Defaults to the canonical path.
        epic_id: Identifier of the epic being closed.
        tickets_in_scope: Ordered list of ticket IDs; defaults to the IDs in
            ``replay_results``.

    Returns a ``ClosureProof``.
    """
    if tickets_in_scope is None:
        tickets_in_scope = [r.ticket_id for r in replay_results]

    proof_slices: List[PerTicketClosureProof] = []
    pass_count = 0
    for result in replay_results:
        proof_slices.append(_from_replay_result(result))
        if result.decision == "pass":
            pass_count += 1

    total = len(replay_results)
    reject_count = total - pass_count

    per_ticket_reports: List[Dict[str, Any]] = []
    for result, slice_ in zip(replay_results, proof_slices):
        per_ticket_reports.append({
            "ticket_id": result.ticket_id,
            "stage_at_closure": "closed",
            "closure_proof": {
                "decision": slice_.decision,
                "evaluated_invariants": list(slice_.evaluated_invariants),
                "violations": list(slice_.violations),
                "gate_evidence": slice_.gate_evidence,
            },
        })

    aggregated: Dict[str, Any] = {
        "total_tickets": total,
        "pass_count": pass_count,
        "reject_count": reject_count,
        "all_passed": pass_count == total,
    }

    replay_timestamp = datetime.now(timezone.utc).isoformat()
    ledger_hash = _ledger_snapshot_hash(ledger_log_path)

    witness_tetrad: Dict[str, str] = {
        "deed": "PS-authored briefs for WQ-UNI-295.0-295.3",
        "witness": "Dispatch Invariant Ledger G1-G7",
        "testimony": "Per-ticket gate evaluation audit events",
        "arbiter": "Replay engine + Architect + Product Steward closure review",
    }

    return ClosureProof(
        artifact_version=ARTIFACT_VERSION,
        epic_id=epic_id,
        tickets_in_scope=tuple(tickets_in_scope),
        gate_version=gate_version,
        replay_timestamp=replay_timestamp,
        ledger_snapshot_hash=ledger_hash,
        aggregated=aggregated,
        per_ticket_reports=tuple(per_ticket_reports),
        witness_tetrad_mapping=witness_tetrad,
        architect_signature="",
        signature_role="architect",
    )


def _canonical_artifact_json(proof: ClosureProof) -> bytes:
    """Render ``proof`` as canonical UTF-8 JSON for signing (§4.4)."""
    payload = {
        "artifact_version": proof.artifact_version,
        "epic_id": proof.epic_id,
        "tickets_in_scope": list(proof.tickets_in_scope),
        "gate_version": proof.gate_version,
        "replay_timestamp": proof.replay_timestamp,
        "ledger_snapshot_hash": proof.ledger_snapshot_hash,
        "aggregated": proof.aggregated,
        "per_ticket_reports": list(proof.per_ticket_reports),
        "witness_tetrad_mapping": proof.witness_tetrad_mapping,
    }
    return json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")


def sign(proof: ClosureProof) -> ClosureProof:
    """Sign ``proof`` with the architect role key.

    Uses ``get_role_signer("architect")``. The canonical artifact JSON
    (without the signature field) is signed; the resulting 128-hex
    signature is embedded in a new ``ClosureProof`` and returned.

    Raises ``RoleKeyNotProvisioned`` from :func:`runtime.state.role_keys`
    if the architect key material is absent.
    """
    canonical_bytes = _canonical_artifact_json(proof)
    signer = get_role_signer("architect")
    signature = signer.sign(canonical_bytes)

    return ClosureProof(
        artifact_version=proof.artifact_version,
        epic_id=proof.epic_id,
        tickets_in_scope=proof.tickets_in_scope,
        gate_version=proof.gate_version,
        replay_timestamp=proof.replay_timestamp,
        ledger_snapshot_hash=proof.ledger_snapshot_hash,
        aggregated=proof.aggregated,
        per_ticket_reports=proof.per_ticket_reports,
        witness_tetrad_mapping=proof.witness_tetrad_mapping,
        architect_signature=signature,
        signature_role="architect",
    )


# ---------------------------------------------------------------------------
# Artifact persistence
# ---------------------------------------------------------------------------

def proof_storage_dir() -> Path:
    """Return the canonical closure proofs directory."""
    base = Path(__file__).resolve().parents[3] / "runtime_state" / "dispatch_ledger"
    return base / "closure_proofs"


def write_proof(
    proof: ClosureProof,
    target_dir: Optional[Path] = None,
) -> Path:
    """Persist ``proof`` atomically to the closure proofs directory.

    Uses a tempfile in the same directory + ``os.replace`` (design §4.5).
    The file is written once and never modified after.

    Returns the final path.
    """
    target = target_dir or proof_storage_dir()
    target.mkdir(parents=True, exist_ok=True)

    filename = f"{proof.epic_id}-{proof.artifact_version}-proof.json"
    tmp_path = target / f"{filename}.tmp"
    final_path = target / filename

    doc = {
        "$schema": ARTIFACT_SCHEMA,
        "artifact_version": proof.artifact_version,
        "epic_id": proof.epic_id,
        "tickets_in_scope": list(proof.tickets_in_scope),
        "gate_version": proof.gate_version,
        "replay_timestamp": proof.replay_timestamp,
        "ledger_snapshot_hash": proof.ledger_snapshot_hash,
        "aggregated": proof.aggregated,
        "per_ticket_reports": list(proof.per_ticket_reports),
        "witness_tetrad_mapping": proof.witness_tetrad_mapping,
        "architect_signature": proof.architect_signature,
        "signer_role": proof.signature_role,
    }

    tmp_path.write_text(
        json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(str(tmp_path), str(final_path))
    return final_path


# ---------------------------------------------------------------------------
# Top-level generate function
# ---------------------------------------------------------------------------

def generate_closure_proof(
    ticket_ids: List[str],
    handoff_dir: str | Path,
    ledger_reader=None,
    audit_log=None,
    *,
    epic_id: str = "WQ-UNI-295",
    gate_version: str,
    ledger_log_path: Optional[Path] = None,
) -> ClosureProof:
    """Generate a signed closure-proof artifact for the given epic tickets.

    This is the primary entry point. It:
      1. Replays each ticket via :func:`replay_epic_tickets`.
      2. Builds the closure-proof artifact.
      3. Signs it with the architect role key.
      4. Persists it to ``runtime_state/dispatch_ledger/closure_proofs/``.

    Returns the signed ``ClosureProof``.
    """
    # Replay all tickets.
    results = replay_epic_tickets(
        ticket_ids,
        handoff_dir=handoff_dir,
        ledger_reader=ledger_reader,
        audit_log=audit_log,
    )

    # Build artifact.
    proof = build_closure_proof(
        replay_results=results,
        gate_version=gate_version,
        ledger_log_path=ledger_log_path,
        epic_id=epic_id,
        tickets_in_scope=ticket_ids,
    )

    # Sign with architect key.
    proof = sign(proof)

    # Persist.
    write_proof(proof)

    return proof
