"""
runtime/submission/exporter.py — WQ-326.

Composes a CertificationSubmissionPackage by invoking each section builder,
computing the aggregate hash, optionally signing the manifest, and writing
the manifest.json file into the bundle directory.
"""
from __future__ import annotations

import base64
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from src.protocols.runtime.submission._composition import (
    build_auditor_bundle,
    build_certification_chain,
    build_compliance_reports,
    build_regulator_proofs,
    build_report_registry_index,
    build_rule_versions,
)
from src.protocols.runtime.submission.schema import (
    CertificationSubmissionPackage,
    SectionRecord,
    compute_aggregate_hash,
)


# Stable ordering for builder dispatch.  Builder names match source dict keys.
_BUILDER_REGISTRY = (
    ("auditor_bundle", build_auditor_bundle, "auditor_bundle"),
    ("regulator_proofs", build_regulator_proofs, "regulator_proofs"),
    ("compliance_reports", build_compliance_reports, "compliance_reports"),
    ("certification_chain", build_certification_chain, "certification_chain"),
    ("rule_versions", build_rule_versions, "rule_versions"),
    ("report_registry", build_report_registry_index, "report_registry_index"),
)


def _canonical_manifest_bytes_for_signing(
    bundle_id: str,
    schema_version: str,
    sections: tuple,
    aggregate_hash: str,
) -> bytes:
    """
    Canonical bytes of the manifest minus the signature field.
    Used as the signing payload.
    """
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


def _sign_manifest_bytes(payload: bytes, signer: Any) -> str:
    """
    Sign the canonical payload using an Ed25519 private key.

    `signer` may be one of:
      - A path-like / str pointing to a PEM Ed25519 private key file.
      - An object exposing a callable `sign(payload: bytes) -> bytes` and
        a `public_key_pem` (str) attribute.
      - A dict {"private_key_path": <path>}.

    The Ed25519 private-key path branch matches the convention used by
    runtime.certification.signer.ExportSigner.  ExportSigner's own
    public sign_export() API is shaped around CertifiedRecord chains and
    cannot sign arbitrary manifest bytes directly, so we reuse the same
    underlying cryptography primitives instead.

    Returns:
        Base64 of the JSON {"sig":<b64>, "pub_pem":<pem>} signature blob.
    """
    pem_path: Optional[Path] = None
    custom_sign = None
    public_key_pem: Optional[str] = None

    if isinstance(signer, (str, Path)):
        pem_path = Path(signer)
    elif isinstance(signer, dict) and "private_key_path" in signer:
        pem_path = Path(signer["private_key_path"])
    elif hasattr(signer, "sign") and callable(getattr(signer, "sign")):
        custom_sign = signer.sign
        public_key_pem = getattr(signer, "public_key_pem", None)
    elif hasattr(signer, "private_key_path"):
        pem_path = Path(signer.private_key_path)
    else:
        raise ValueError(
            "Unsupported signer: pass a PEM path, a dict with "
            "'private_key_path', or an object exposing sign()/public_key_pem."
        )

    if pem_path is not None:
        from cryptography.hazmat.primitives.serialization import (
            Encoding,
            PublicFormat,
            load_pem_private_key,
        )

        priv = load_pem_private_key(pem_path.read_bytes(), password=None)
        raw_sig = priv.sign(payload)
        public_key_pem = priv.public_key().public_bytes(
            Encoding.PEM, PublicFormat.SubjectPublicKeyInfo
        ).decode("ascii")
    else:
        raw_sig = custom_sign(payload)

    if public_key_pem is None:
        raise ValueError("signer did not provide a public_key_pem")

    blob = {
        "sig": base64.b64encode(raw_sig).decode("ascii"),
        "pub_pem": public_key_pem,
    }
    return base64.b64encode(
        json.dumps(blob, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).decode("ascii")


def export_certification_package(
    *,
    output_path: Path,
    bundle_id: Optional[str] = None,
    sign: bool = False,
    signer: Any = None,
    sources: Optional[dict] = None,
) -> CertificationSubmissionPackage:
    """
    Compose, write, and return the CertificationSubmissionPackage.

    Args:
        output_path: Directory under which the bundle directory will be created.
        bundle_id:   Optional override; defaults to a fresh UUID4.
        sign:        If True, the manifest is signed and `signer` is required.
        signer:      Signer descriptor (see _sign_manifest_bytes).
        sources:     Per-section source map.  Builders return None when their
                     source is missing or empty.  An empty dict yields an
                     empty bundle, which is a valid (verifiable) state.

    Returns:
        CertificationSubmissionPackage describing the written bundle.
    """
    output_path = Path(output_path)
    bundle_id = bundle_id or str(uuid.uuid4())
    sources = sources or {}

    bundle_dir = output_path / bundle_id
    bundle_dir.mkdir(parents=True, exist_ok=True)

    section_records: list[SectionRecord] = []
    for source_key, builder, dir_name in _BUILDER_REGISTRY:
        section_dir = bundle_dir / dir_name
        rec = builder(section_dir, sources.get(source_key))
        if rec is not None:
            section_records.append(rec)

    sections = tuple(sorted(section_records, key=lambda s: s.name))
    aggregate_hash = compute_aggregate_hash(bundle_id, "1.0", sections)

    signature: Optional[str] = None
    if sign:
        if signer is None:
            raise ValueError("sign=True requires a signer argument")
        payload = _canonical_manifest_bytes_for_signing(
            bundle_id=bundle_id,
            schema_version="1.0",
            sections=sections,
            aggregate_hash=aggregate_hash,
        )
        signature = _sign_manifest_bytes(payload, signer)

    package = CertificationSubmissionPackage(
        bundle_id=bundle_id,
        exported_at=datetime.now(timezone.utc).isoformat(),
        schema_version="1.0",
        sections=sections,
        aggregate_hash=aggregate_hash,
        signature=signature,
    )

    manifest_path = bundle_dir / "manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as fh:
        json.dump(package.to_dict(), fh, indent=2, sort_keys=True, ensure_ascii=True)
        fh.write("\n")

    return package
