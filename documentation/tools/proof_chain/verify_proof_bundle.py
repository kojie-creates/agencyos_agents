"""Standalone offline verifier for a WQ-PROOF-04 proof bundle.

    python verify_proof_bundle.py <bundle_dir>

Exit 0 = every signature claim verifies (public-key-only) AND the SHA-256 hash chain
is intact AND the bundle integrity digest matches. Non-zero = at least one FAIL.

INDEPENDENCE (design RISK-1): this script depends on NOTHING from the AGENCYOS codebase.
It needs only the Python standard library plus ``pynacl`` (a public Ed25519 library) and
the bundle's own files (including the bundled public key under ``keys/``). No private key,
no network, no running service, no AGENCYOS import. The canonical-bytes reconstruction and
the SHA-256 chain recompute are vendored inline here so a skeptic can read exactly what is
checked — and re-implement it in any language per VERIFY_INSTRUCTIONS.md.

TWO CLAIMS, kept separate:
  * ed25519_signature  — PUBLIC-KEY-ONLY. Verified with the bundled public key.
  * sha256_hash_chain  — RECOMPUTED integrity, NOT a public-key signature. The receipts
    are NOT signed; verifying re-runs the SHA-256 chain algorithm.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

_UNIT_SEP = "\x1f"


# ---------------------------------------------------------------------------
# Claim 1 — Ed25519 signature (PUBLIC-KEY-ONLY), vendored canonical bytes
# ---------------------------------------------------------------------------


def _canonical_artifact_bytes(a: dict[str, Any]) -> bytes:
    """Reconstruct the signed canonical bytes (mirrors VERIFY_INSTRUCTIONS.md)."""
    rule_set_json = json.dumps(
        list(a.get("rule_set", [])), sort_keys=True, ensure_ascii=True
    )
    exec_meta = json.dumps(
        a.get("execution_metadata", {}), sort_keys=True, ensure_ascii=True
    )
    art_meta = json.dumps(
        a.get("artifact_metadata", {}), sort_keys=True, ensure_ascii=True
    )
    doc_refs = a.get("document_refs")
    doc_refs_str = (
        json.dumps(doc_refs, sort_keys=True, ensure_ascii=True) if doc_refs else ""
    )
    parts = [
        f"{a['decision_id']}\n",
        f"{a['timestamp']}\n",
        f"{a['input_hash']}\n",
        f"{rule_set_json}\n",
        f"{a['trace_hash']}\n",
        f"{a['decision']}\n",
        f"{exec_meta}\n",
        f"{art_meta}\n",
        f"{a.get('issuer_id', '')}\n",
        f"{a.get('key_id', '')}\n",
        f"{a.get('algorithm', 'Ed25519')}\n",
        f"{a.get('evaluation_chain_tip') or ''}\n",
    ]
    if doc_refs_str:
        parts.append(f"{doc_refs_str}\n")
    return "".join(parts).encode("utf-8")


def _verify_signature(
    artifact: dict[str, Any], public_key_bytes: bytes
) -> tuple[bool, str]:
    import nacl.exceptions
    import nacl.signing

    signature = artifact.get("signature")
    if not signature:
        return False, "signature field is empty — artifact not signed"
    try:
        canonical = _canonical_artifact_bytes(artifact)
        sig_bytes = bytes.fromhex(signature)
        nacl.signing.VerifyKey(public_key_bytes).verify(canonical, sig_bytes)
        return True, "Ed25519 signature valid (public-key-only)"
    except nacl.exceptions.CryptoError:
        return False, "Ed25519 signature verification FAILED — artifact tampered"
    except (ValueError, KeyError) as exc:
        return False, f"malformed artifact: {exc}"


# ---------------------------------------------------------------------------
# Claim 2 — SHA-256 hash chain (RECOMPUTED integrity, NOT public-key)
# ---------------------------------------------------------------------------

_CANONICAL_FIELDS = (
    "receipt_id",
    "sequence_number",
    "action_hash",
    "decision",
    "timestamp",
    "policy_version",
    "consent_hash",
    "status",
    "provisional",
    "offline",
)


def _canonical_receipt_fields(row: dict[str, Any]) -> str:
    parts: list[str] = []
    for name in _CANONICAL_FIELDS:
        value = row.get(name)
        if value is None:
            parts.append("")
        elif isinstance(value, bool):
            parts.append("1" if value else "0")
        else:
            parts.append(str(value))
    return _UNIT_SEP.join(parts)


def _recompute_receipt_hash(row: dict[str, Any], previous_hash: str | None) -> str:
    canonical = _canonical_receipt_fields(row)
    h = hashlib.sha256()
    h.update(canonical.encode("utf-8"))
    h.update(_UNIT_SEP.encode("utf-8"))
    h.update((previous_hash or "").encode("utf-8"))
    return h.hexdigest()


def _verify_hash_chain(receipts_payload: dict[str, Any]) -> tuple[bool, str]:
    receipts = receipts_payload.get("receipts", [])
    if not receipts:
        return False, "no receipts present"
    receipts = sorted(receipts, key=lambda r: r["sequence_number"])
    previous_hash: str | None = None
    for row in receipts:
        expected = _recompute_receipt_hash(row, previous_hash)
        if expected != row.get("receipt_hash"):
            return (
                False,
                f"chain BROKEN at receipt {row.get('receipt_id')!r} (recomputed SHA-256 mismatch)",
            )
        if (row.get("previous_receipt_hash") or None) != previous_hash:
            return (
                False,
                f"chain LINK broken at receipt {row.get('receipt_id')!r} (previous_receipt_hash mismatch)",
            )
        previous_hash = row["receipt_hash"]
    return True, "SHA-256 hash chain intact (recomputed; NOT a public-key signature)"


# ---------------------------------------------------------------------------
# Bundle integrity digest (mirrors build_bundle_content_hash over all but manifest)
# ---------------------------------------------------------------------------


def _bundle_content_hash(bundle_dir: Path) -> str:
    hasher = hashlib.sha256()
    manifest_path = bundle_dir / "manifest.json"
    for file_path in sorted(bundle_dir.rglob("*")):
        if not file_path.is_file():
            continue
        if file_path == manifest_path:
            continue
        rel = file_path.relative_to(bundle_dir)
        hasher.update(str(rel).encode("utf-8"))
        if file_path.suffix == ".json":
            with open(file_path, "r", encoding="utf-8") as fh:
                content = json.load(fh)
            canonical = json.dumps(content, sort_keys=True, ensure_ascii=True)
            hasher.update(canonical.encode("utf-8"))
        else:
            hasher.update(file_path.read_bytes())
    return hasher.hexdigest()


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------


def verify_bundle(bundle_dir: Path) -> tuple[bool, list[tuple[str, bool, str]]]:
    """Return (all_passed, [(label, passed, message), ...])."""
    bundle_dir = Path(bundle_dir)
    results: list[tuple[str, bool, str]] = []

    pub_path = bundle_dir / "keys" / "orin-decision-artifact-verification.pub"
    public_key_bytes = bytes.fromhex(pub_path.read_text(encoding="utf-8").strip())

    # Claim 1 — Ed25519 signatures (public-key-only).
    signed_dir = bundle_dir / "signed_artifacts"
    signed_files = sorted(signed_dir.glob("*.json")) if signed_dir.exists() else []
    if not signed_files:
        results.append(("ed25519_signature", False, "no signed artifacts present"))
    for artifact_path in signed_files:
        with open(artifact_path, "r", encoding="utf-8") as fh:
            artifact = json.load(fh)
        ok, msg = _verify_signature(artifact, public_key_bytes)
        results.append((f"ed25519_signature:{artifact_path.name}", ok, msg))

    # Claim 2 — SHA-256 hash chain (recomputed integrity, NOT public-key).
    receipts_path = bundle_dir / "receipts" / "receipts.json"
    with open(receipts_path, "r", encoding="utf-8") as fh:
        receipts_payload = json.load(fh)
    ok, msg = _verify_hash_chain(receipts_payload)
    results.append(("sha256_hash_chain", ok, msg))

    # Bundle integrity digest.
    with open(bundle_dir / "manifest.json", "r", encoding="utf-8") as fh:
        manifest = json.load(fh)
    recomputed = _bundle_content_hash(bundle_dir)
    digest_ok = recomputed == manifest.get("bundle_content_hash")
    results.append(
        (
            "bundle_content_hash",
            digest_ok,
            (
                "bundle integrity digest matches"
                if digest_ok
                else "bundle digest MISMATCH — files tampered"
            ),
        )
    )

    all_passed = all(passed for _, passed, _ in results)
    return all_passed, results


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: python verify_proof_bundle.py <bundle_dir>", file=sys.stderr)
        return 2
    bundle_dir = Path(argv[1])
    if not bundle_dir.is_dir():
        print(f"not a directory: {bundle_dir}", file=sys.stderr)
        return 2

    all_passed, results = verify_bundle(bundle_dir)
    print(
        "WQ-PROOF-04 proof-bundle verification (OFFLINE, public-key-only for Ed25519)"
    )
    print(
        "NOTE: sha256_hash_chain is RECOMPUTED integrity, NOT a public-key signature; receipts are NOT signed."
    )
    print("-" * 78)
    for label, passed, msg in results:
        print(f"[{'PASS' if passed else 'FAIL'}] {label}: {msg}")
    print("-" * 78)
    print(f"RESULT: {'PASS' if all_passed else 'FAIL'}")
    return 0 if all_passed else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main(sys.argv))
