"""Third-party-runnable signed proof bundle builder — WQ-PROOF-04 (ASSEMBLY ONLY).

Assembles a self-contained, internally-producible proof bundle that a skeptic can
verify offline using ONLY a public key. The bundle carries TWO cryptographic claims,
SEPARATELY LABELED — never conflated:

  1. ``ed25519_signature``  — a public-key-only claim. An Ed25519-signed
     ``CanonicalDecisionArtifact`` produced by the SHIPPED
     ``runtime.decision_artifact.generator.DecisionArtifactGenerator`` and verifiable by
     the SHIPPED ``runtime.decision_artifact.verifier.verify_artifact_dict`` against the
     bundled public key. No private key, no network, no running service.

  2. ``sha256_hash_chain`` — a tamper-evidence claim, NOT public-key. The persisted
     ``LocalReceipt`` rows written via the SHIPPED ``LocalReceiptStore.write_receipt``
     (``runtime.decision_artifact.storage.hash_chain.ReceiptHashChain``). Verifying it
     RECOMPUTES SHA-256 over canonical fields — it re-runs the chain algorithm. This is
     integrity evidence, NOT a public-key signature. The bundle and the verifier SAY SO.

This module introduces NO crypto. It DRIVES shipped write-primitives into a PERSISTENT
bundle path (Option C, design §2.3) — never re-implementing the PROOF-01 harness proof
logic. Receipt fixtures are single-sourced by import from the harness module constants
(``_CUSTODY_ROW``, ``DEFAULT_TIMESTAMP``) so they cannot drift (REQ-PROOF-04-004).

DISCLOSURE: this builder writes only to a local path. It NEVER publishes, uploads,
emails, or transmits the bundle anywhere external (REQ-PROOF-04-012). External sharing
is a separate Amelie-gated decision.
"""

from __future__ import annotations

import json
import os
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

# --- shipped components (imported, never modified) -------------------------
from src.protocols.runtime.audit.bundle_export import build_bundle_content_hash
from src.protocols.runtime.decision_artifact.generator import DecisionArtifactGenerator
from src.protocols.runtime.decision_artifact.schema import CanonicalDecisionArtifact
from src.protocols.runtime.decision_artifact.storage.hash_chain import _CANONICAL_FIELDS
from src.protocols.runtime.decision_artifact.storage.local_receipt import (
    LocalReceipt,
    ReceiptDecision,
)
from src.protocols.runtime.decision_artifact.storage.sqlite_store import LocalReceiptStore

# Single-source the fixtures from the CLOSED harness module (REQ-PROOF-04-004).
from tools.proof_chain.harness import (
    DEFAULT_TIMESTAMP,
    _CUSTODY_ROW,
    run_chain,
)

# Claim-type labels — the two distinct cryptographic surfaces (REQ-PROOF-04-009).
CLAIM_ED25519_SIGNATURE = "ed25519_signature"
CLAIM_SHA256_HASH_CHAIN = "sha256_hash_chain"

# The committed verification key whose copy is shipped in the bundle.
_COMMITTED_PUBKEY_PATH = Path("context/keys/orin-decision-artifact-verification.pub")
_BUNDLED_PUBKEY_NAME = "orin-decision-artifact-verification.pub"


# ---------------------------------------------------------------------------
# Deterministic rule-version fixture for the shipped generator
# ---------------------------------------------------------------------------


class _PinnedVersionStore:
    """Minimal deterministic version store feeding the SHIPPED generator.

    Provides exactly the two methods ``DecisionArtifactGenerator.generate`` calls
    (``list_rule_ids`` / ``get_current_version``). This is a fixture/adapter — the
    REAL Ed25519 signing is done by the shipped generator. Using the production
    ``RuleVersionStore`` would read/persist a shared, non-deterministic on-disk file;
    a pinned in-memory store keeps the bundle byte-stable and self-contained.
    """

    class _Entry:
        __slots__ = ("version",)

        def __init__(self, version: str) -> None:
            self.version = version

    def __init__(self, rules: dict[str, str]) -> None:
        self._rules = dict(rules)

    def list_rule_ids(self) -> list[str]:
        return list(self._rules.keys())

    def get_current_version(
        self, rule_id: str
    ) -> Optional["_PinnedVersionStore._Entry"]:
        version = self._rules.get(rule_id)
        return self._Entry(version) if version is not None else None


# The custody decision's rule set — pinned to the harness's invoked rule (F-02)
# and its registered control (UCL-003), so the signed artifact is deterministic
# in rule_set (its timestamp/signature remain generator-stamped, see build()).
_RULE_SET = {"F-02": "1.0", "UCL-003": "1.0"}


# ---------------------------------------------------------------------------
# Receipt fixture — single-sourced shape, persisted (Option C)
# ---------------------------------------------------------------------------


def _build_custody_receipt(timestamp: str) -> LocalReceipt:
    """The deny receipt for the custody chain, mirroring harness.py:436.

    The action identity is derived from the imported ``_CUSTODY_ROW`` fixture so
    the bundle's receipt cannot drift from the harness's input (REQ-PROOF-04-004).
    """
    return LocalReceipt(
        receipt_id="receipt-custody-deny",
        layer_id="proof-chain",
        action_hash="hash-custody-action",
        action_type=_CUSTODY_ROW["decision_point"],
        decision=ReceiptDecision.deny,
        policy_version="methodology-v6.0",
        policy_hash="policyhash-custody",
        evaluator_id="agencyos",
        device_site_id="site-nz",
        decision_reason=f"{_CUSTODY_ROW['rule_invoked']} missing authority",
        timestamp=timestamp,
    )


def _serialize_receipt_row(row: dict[str, Any]) -> dict[str, Any]:
    """Project a persisted receipt row into a JSON-stable dict.

    Includes the chain fields (``sequence_number``, ``previous_receipt_hash``,
    ``receipt_hash``) plus every field in ``_CANONICAL_FIELDS`` so a third party can
    recompute the SHA-256 chain independently per VERIFY_INSTRUCTIONS.md.
    """
    # Booleans persist as 0/1 integers in SQLite; normalize for canonical recompute.
    out: dict[str, Any] = {
        "receipt_id": row["receipt_id"],
        "sequence_number": int(row["sequence_number"]),
        "action_hash": row["action_hash"],
        "decision": row["decision"],
        "timestamp": row["timestamp"],
        "policy_version": row["policy_version"],
        "consent_hash": row["consent_hash"],
        "status": row["status"],
        "provisional": bool(row["provisional"]),
        "offline": bool(row["offline"]),
        "previous_receipt_hash": row["previous_receipt_hash"],
        "receipt_hash": row["receipt_hash"],
    }
    return out


def _write_json(path: Path, payload: Any) -> None:
    """Byte-stable JSON: sorted keys, 2-space indent, trailing newline."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )


# ---------------------------------------------------------------------------
# VERIFY_INSTRUCTIONS.md — language-independent prose spec (REQ-PROOF-04-010)
# ---------------------------------------------------------------------------


def _verify_instructions_text() -> str:
    field_order = " | ".join(_CANONICAL_FIELDS)
    return f"""\
# WQ-PROOF-04 — Independent Verification Instructions

## DISCLOSURE (read first)
- status: internal_only
- external_publication: requires_separate_approval
- approver: Amelie

This bundle is producible internally and runnable by the team at will. Sharing it
outside the organization is a SEPARATE, human-gated decision (Amelie). The builder
performs NO external publication, upload, email, or transmission.

## What this bundle proves — TWO DISTINCT CLAIMS, kept separate

This bundle carries two cryptographic claims with DIFFERENT trust properties. They
are labeled distinctly and must not be conflated:

1. **Ed25519 signature claim ({CLAIM_ED25519_SIGNATURE}) — PUBLIC-KEY-ONLY.**
   Each file under `signed_artifacts/` is a CanonicalDecisionArtifact signed with
   Ed25519. It is verifiable with ONLY the bundled public key
   (`keys/{_BUNDLED_PUBKEY_NAME}`). No private key, no network, no running service.

2. **SHA-256 hash-chain claim ({CLAIM_SHA256_HASH_CHAIN}) — RECOMPUTED INTEGRITY,
   NOT A PUBLIC-KEY SIGNATURE.** The rows in `receipts/receipts.json` form a
   tamper-evident SHA-256 hash chain. Verifying this claim RECOMPUTES SHA-256 over
   the canonical fields and re-checks the links. This is integrity evidence; it
   RE-RUNS THE CHAIN ALGORITHM and is NOT a public-key signature. The receipts are
   NOT signed.

## Convenience path
    python verify/verify_proof_bundle.py <bundle_dir>
Exit 0 = all claims PASS; non-zero = at least one FAIL. This shipped CLI is a
convenience. The trust anchor is the prose spec below: re-implement it in any
language and you do not need any AGENCYOS code.

## Claim 1 — Ed25519 signature, re-implementable in any language
For each `signed_artifacts/<id>.json`:
1. Read the 32-byte Ed25519 public key from `keys/{_BUNDLED_PUBKEY_NAME}`
   (the file is lowercase hex; decode hex to 32 bytes).
2. Reconstruct the canonical bytes that were signed. Fields are concatenated in
   THIS order, each terminated by a single newline (\\n):
     decision_id, timestamp, input_hash,
     rule_set  (JSON array of {{"rule_id","version"}} objects, sort_keys=True, ensure_ascii=True),
     trace_hash, decision,
     execution_metadata (JSON object, sort_keys=True, ensure_ascii=True),
     artifact_metadata  (JSON object, sort_keys=True, ensure_ascii=True),
     issuer_id, key_id, algorithm,
     evaluation_chain_tip (empty string if null),
     and IF document_refs is present and non-empty:
       document_refs (JSON object, sort_keys=True, ensure_ascii=True).
3. Decode the artifact's `signature` field from hex to 64 bytes.
4. Verify with Ed25519: VerifyKey(public_key).verify(canonical_bytes, signature).
   Success = the signature claim PASSES for that artifact.

## Claim 2 — SHA-256 hash chain, re-implementable in any language
The receipts in `receipts/receipts.json` carry `sequence_number`,
`previous_receipt_hash`, and `receipt_hash`. To independently recompute each
`receipt_hash` (this RE-RUNS the chain algorithm — it is NOT a public-key check):
1. Build a canonical string by joining these field values with the unit-separator
   byte 0x1F (\\x1f), in THIS order:
     {field_order}
   Rules: a null value serializes as the empty string; a boolean serializes as
   "1" (true) or "0" (false); sequence_number serializes as its decimal string.
2. Compute: SHA-256( utf8(canonical_string) || 0x1F || utf8(previous_receipt_hash or "") ).
3. The hex digest MUST equal the row's `receipt_hash`. For the first row,
   previous_receipt_hash is null (empty string). For each later row,
   previous_receipt_hash MUST equal the prior row's `receipt_hash`.
   Any mismatch = the chain claim FAILS (tamper detected).

## Bundle integrity
`manifest.json` carries `bundle_content_hash`: a SHA-256 over every bundle file
(relative path + canonical JSON for .json files, raw bytes otherwise), files sorted
by relative path. Recompute and compare to detect file-level tampering. The
`bundle_id` and `exported_at` manifest fields are the only non-deterministic fields.
"""


# ---------------------------------------------------------------------------
# Public entry — build the bundle
# ---------------------------------------------------------------------------


def build_bundle(
    bundle_dir: Path | str,
    *,
    timestamp: Optional[str] = None,
) -> dict[str, Any]:
    """Assemble the full proof bundle at ``bundle_dir`` and return the manifest.

    Drives shipped primitives only (Option C). Writes exclusively to the local
    ``bundle_dir`` — NO external publication (REQ-PROOF-04-012).

    Raises ``ValueError`` (from the shipped generator) if the Ed25519 signing key
    env var ``ORIN_DECISION_ARTIFACT_SIGNING_KEY`` is unset — the build FAILS LOUD
    rather than emitting an unsigned artifact (design RISK-5).
    """
    bundle_dir = Path(bundle_dir)
    ts = timestamp or DEFAULT_TIMESTAMP

    # Clean re-create so a rebuild is deterministic (no stale files in the digest).
    if bundle_dir.exists():
        shutil.rmtree(bundle_dir)
    bundle_dir.mkdir(parents=True, exist_ok=True)

    # --- 1. PROOF-01 transcript, captured VERBATIM (REQ-PROOF-04-002) ---------
    transcript_dir = bundle_dir / "transcript"
    run_chain(transcript_dir, timestamp=ts)  # writes transcript/refusal_chain.json

    # --- 2. Fixtures, single-sourced from the harness (REQ-PROOF-04-004) ------
    _write_json(bundle_dir / "fixtures" / "custody_row.json", dict(_CUSTODY_ROW))
    (bundle_dir / "fixtures" / "timestamp.txt").write_text(ts + "\n", encoding="utf-8")

    # --- 3. Hash-chain claim: persist receipts via shipped write-primitive ----
    receipts_db = bundle_dir / "receipts" / "receipts.sqlite"
    receipt = _build_custody_receipt(ts)
    with LocalReceiptStore(receipts_db) as store:
        store.write_receipt(receipt)
        chain_mismatches = store.verify_chain()
        row = store.get_receipt(receipt.receipt_id)
        anchor = store.get_chain_anchor()
    # The persistent .sqlite is an implementation detail of the write — the
    # portable, recomputable evidence is receipts.json. Remove the binary so the
    # bundle digest is over canonical JSON only.
    receipts_db.unlink()
    wal = receipts_db.with_name(receipts_db.name + "-wal")
    shm = receipts_db.with_name(receipts_db.name + "-shm")
    for side in (wal, shm):
        if (
            side.exists()
        ):  # pragma: no cover - WAL/SHM sidecars are checkpointed away on close; defensive cleanup for platforms/configs where they linger
            side.unlink()

    receipts_payload = {
        "claim_type": CLAIM_SHA256_HASH_CHAIN,
        "claim_note": (
            "This claim is RECOMPUTED SHA-256 hash-chain integrity. Verifying it "
            "re-runs the chain algorithm over canonical fields. It is NOT a "
            "public-key signature; these receipts are NOT signed."
        ),
        "canonical_field_order": list(_CANONICAL_FIELDS),
        "chain_intact": not chain_mismatches,
        "receipts": [_serialize_receipt_row(row)],
    }
    _write_json(bundle_dir / "receipts" / "receipts.json", receipts_payload)
    if anchor is not None:  # pragma: no cover - no eviction in a fresh single-row store
        _write_json(bundle_dir / "receipts" / "chain_anchor.json", anchor)

    # --- 4. Signature claim: Ed25519-signed CanonicalDecisionArtifact ---------
    generator = DecisionArtifactGenerator(version_store=_PinnedVersionStore(_RULE_SET))
    artifact: CanonicalDecisionArtifact = generator.generate(
        raw_inputs=dict(_CUSTODY_ROW),
        trace_id="trace-custody",
        decision_outcome="block",
        decision_id="decision-custody-blocked-hard",
        extra_metadata={"proof_family": "WQ-PROOF-04"},
    )
    artifact_dict = artifact.for_export()
    _write_json(
        bundle_dir / "signed_artifacts" / f"{artifact.decision_id}.json", artifact_dict
    )

    # --- 5. Bundled public key (self-contained) (REQ-PROOF-04-006) ------------
    # The bundle ships the public key whose private seed signed the artifact above.
    # We derive it from the active signing seed so the bundle is internally
    # consistent regardless of which key is configured.
    import nacl.signing

    seed_hex = os.environ["ORIN_DECISION_ARTIFACT_SIGNING_KEY"]
    verify_key_bytes = bytes(
        nacl.signing.SigningKey(bytes.fromhex(seed_hex)).verify_key
    )
    keys_dir = bundle_dir / "keys"
    keys_dir.mkdir(parents=True, exist_ok=True)
    (keys_dir / _BUNDLED_PUBKEY_NAME).write_text(
        verify_key_bytes.hex() + "\n", encoding="utf-8"
    )

    # --- 6. Standalone verify CLI shipped INSIDE the bundle -------------------
    verify_src = Path(__file__).with_name("verify_proof_bundle.py")
    verify_dst = bundle_dir / "verify" / "verify_proof_bundle.py"
    verify_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(verify_src, verify_dst)

    # --- 7. VERIFY_INSTRUCTIONS.md (REQ-PROOF-04-010/011) ---------------------
    (bundle_dir / "VERIFY_INSTRUCTIONS.md").write_text(
        _verify_instructions_text(), encoding="utf-8"
    )

    # --- 8. Manifest (digest + verification index + disclosure) ---------------
    # Write a placeholder manifest first so build_bundle_content_hash covers a
    # stable file set, then stamp the hash. The digest excludes the manifest's own
    # mutable fields by computing over all OTHER files (manifest written last).
    verification_index = [
        {
            "file": f"signed_artifacts/{artifact.decision_id}.json",
            "decision_id": artifact.decision_id,
            "key_id": artifact.key_id,
            "algorithm": artifact.algorithm,
            "claim_type": CLAIM_ED25519_SIGNATURE,
            "public_key_only": True,
        },
        {
            "file": "receipts/receipts.json",
            "claim_type": CLAIM_SHA256_HASH_CHAIN,
            "public_key_only": False,
            "note": (
                "Recomputed SHA-256 hash chain; integrity evidence, NOT a "
                "public-key signature. Receipts are NOT signed."
            ),
        },
    ]
    content_hash = build_bundle_content_hash(bundle_dir)
    manifest = {
        "bundle_id": str(uuid.uuid4()),
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "exported_by": "AGENCYOS runtime",
        "ticket": "WQ-PROOF-04",
        "pinned_timestamp": ts,
        "bundled_public_key": f"keys/{_BUNDLED_PUBKEY_NAME}",
        "claims": {
            CLAIM_ED25519_SIGNATURE: "public-key-only Ed25519 signature over a CanonicalDecisionArtifact",
            CLAIM_SHA256_HASH_CHAIN: "recomputed SHA-256 hash-chain integrity (NOT a public-key signature; receipts are NOT signed)",
        },
        "verification_index": verification_index,
        "bundle_content_hash": content_hash,
        "disclosure": {
            "status": "internal_only",
            "external_publication": "requires_separate_approval",
            "approver": "Amelie",
        },
    }
    _write_json(bundle_dir / "manifest.json", manifest)
    return manifest


def main() -> int:  # pragma: no cover - thin CLI wrapper
    out = Path("runtime_state/proof_bundle/WQ-PROOF-04")
    manifest = build_bundle(out, timestamp=DEFAULT_TIMESTAMP)
    print(
        json.dumps(
            {"bundle_dir": str(out), "bundle_id": manifest["bundle_id"]}, indent=2
        )
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    import sys

    sys.exit(main())
