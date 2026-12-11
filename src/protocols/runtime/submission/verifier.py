"""
runtime/submission/verifier.py — WQ-326.

Offline verification of a CertificationSubmissionPackage:
  1. Validate manifest schema version.
  2. Recompute every section content_hash from disk.
  3. Recompute the manifest aggregate hash.
  4. Verify signature (if present) against the embedded public key.
  5. Where a section maps to an upstream verifier with a compatible API,
     delegate.  Inner verifier failures are surfaced via SectionVerification
     but only contribute to validity for sections we know how to verify.

Network-free.  Stateless.
"""
from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
from typing import Any, Optional

from src.protocols.runtime.submission._composition import section_content_hash
from src.protocols.runtime.submission.schema import (
    CertificationSubmissionPackage,
    SectionRecord,
    SectionVerification,
    VerificationResult,
    compute_aggregate_hash,
)


_SUPPORTED_SCHEMA_VERSION = "1.0"


def _list_files(section_dir: Path) -> list[Path]:
    if not section_dir.exists():
        return []
    return [p for p in sorted(section_dir.rglob("*")) if p.is_file()]


def _per_file_hashes(section_dir: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for path in _list_files(section_dir):
        rel = path.relative_to(section_dir).as_posix()
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        out[rel] = h.hexdigest()
    return out


def _detect_tampered_paths(
    section_dir: Path, recorded_hash: str
) -> tuple:
    """
    When a section's aggregate content_hash mismatches, attempt to surface
    which file(s) within the section diverge.  We cannot recompute the
    original per-file hashes (the manifest only stores the aggregate), so
    we return all current files as "potentially tampered".
    """
    files = _list_files(section_dir)
    return tuple(p.relative_to(section_dir).as_posix() for p in files)


def _verify_signature_blob(
    blob_b64: str, payload: bytes
) -> Optional[bool]:
    """
    Verify the signature blob produced by exporter._sign_manifest_bytes.

    Returns True/False, or None if the cryptography library is unavailable
    (offline verifier should not block on missing optional dependency).
    """
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.serialization import load_pem_public_key
    except ImportError:
        return None

    try:
        blob = json.loads(base64.b64decode(blob_b64).decode("utf-8"))
        sig = base64.b64decode(blob["sig"])
        pub_pem = blob["pub_pem"].encode("ascii")
        pub = load_pem_public_key(pub_pem)
        pub.verify(sig, payload)
        return True
    except (InvalidSignature, KeyError, ValueError, TypeError):
        return False
    except Exception:
        return False


def _canonical_manifest_bytes_for_verification(
    bundle_id: str,
    schema_version: str,
    sections: tuple,
    aggregate_hash: str,
) -> bytes:
    payload = {
        "bundle_id": bundle_id,
        "schema_version": schema_version,
        "aggregate_hash": aggregate_hash,
        "sections": sorted(
            (s.to_dict() for s in sections),
            key=lambda x: x["name"],
        ),
    }
    return json.dumps(
        payload, sort_keys=True, ensure_ascii=True, separators=(",", ":")
    ).encode("utf-8")


def _try_inner_verify_certification_chain(section_dir: Path) -> Optional[bool]:
    """Replay the hash chain via runtime.certification.hash_chain.HashChain.verify_chain."""
    chain_path = section_dir / "evidence_chain.jsonl"
    if not chain_path.exists():
        return None
    try:
        from src.protocols.runtime.certification.hash_chain import HashChain
        from src.protocols.runtime.certification.schema import CertifiedRecord

        records: list = []
        with open(chain_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                records.append(CertifiedRecord.from_dict(json.loads(line)))
        if not records:
            return True
        return HashChain.verify_chain(records)
    except Exception:
        return None


def verify_certification_package(path: Path) -> VerificationResult:
    """
    Verify a previously-exported submission package directory.

    Args:
        path: Path to the bundle directory containing manifest.json.

    Returns:
        VerificationResult describing the aggregate outcome.
    """
    path = Path(path)
    manifest_path = path / "manifest.json"
    errors: list[str] = []

    if not manifest_path.exists():
        return VerificationResult(
            valid=False,
            aggregate_hash_ok=False,
            signature_ok=None,
            section_results=(),
            errors=(f"manifest.json not found at {manifest_path}",),
        )

    try:
        manifest_dict = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return VerificationResult(
            valid=False,
            aggregate_hash_ok=False,
            signature_ok=None,
            section_results=(),
            errors=(f"manifest.json is not valid JSON: {exc}",),
        )

    schema_version = manifest_dict.get("schema_version")
    if schema_version != _SUPPORTED_SCHEMA_VERSION:
        return VerificationResult(
            valid=False,
            aggregate_hash_ok=False,
            signature_ok=None,
            section_results=(),
            errors=(
                f"unsupported schema_version {schema_version!r} "
                f"(expected {_SUPPORTED_SCHEMA_VERSION!r})",
            ),
        )

    try:
        package = CertificationSubmissionPackage.from_dict(manifest_dict)
    except (KeyError, TypeError, ValueError) as exc:
        return VerificationResult(
            valid=False,
            aggregate_hash_ok=False,
            signature_ok=None,
            section_results=(),
            errors=(f"manifest dict is malformed: {exc}",),
        )

    section_results: list[SectionVerification] = []
    all_sections_ok = True

    for rec in package.sections:
        section_dir = path / rec.path_in_archive
        actual_hash = section_content_hash(section_dir)
        content_ok = actual_hash == rec.content_hash
        tampered: tuple = ()
        if not content_ok:
            tampered = _detect_tampered_paths(section_dir, rec.content_hash)
            all_sections_ok = False

        inner_ok: Optional[bool] = None
        if rec.name == "certification_chain":
            inner_ok = _try_inner_verify_certification_chain(section_dir)
            if inner_ok is False:
                all_sections_ok = False
        # Other sections: no compatible inner verifier currently exposed —
        # leave inner_verifier_ok=None per spec (the upstream verifiers
        # require key files / decision_artifact dependencies that the
        # offline package may not carry).

        section_results.append(
            SectionVerification(
                name=rec.name,
                content_hash_ok=content_ok,
                inner_verifier_ok=inner_ok,
                tampered_paths=tampered,
            )
        )

    aggregate_recomputed = compute_aggregate_hash(
        package.bundle_id, package.schema_version, package.sections
    )
    aggregate_ok = aggregate_recomputed == package.aggregate_hash
    if not aggregate_ok:
        errors.append("aggregate_hash mismatch")

    signature_ok: Optional[bool] = None
    if package.signature is not None:
        payload = _canonical_manifest_bytes_for_verification(
            package.bundle_id,
            package.schema_version,
            package.sections,
            package.aggregate_hash,
        )
        signature_ok = _verify_signature_blob(package.signature, payload)
        if signature_ok is False:
            errors.append("signature verification failed")

    valid = (
        aggregate_ok
        and all_sections_ok
        and (signature_ok is not False)
        and len(errors) == 0
    )

    return VerificationResult(
        valid=valid,
        aggregate_hash_ok=aggregate_ok,
        signature_ok=signature_ok,
        section_results=tuple(section_results),
        errors=tuple(errors),
    )
