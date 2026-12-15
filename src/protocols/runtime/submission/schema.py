"""
runtime/submission/schema.py — WQ-326.

Frozen dataclasses and canonical-hash helpers for the certification submission
package.  Standard library only.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class SectionRecord:
    """
    Manifest entry describing a single composed section of the bundle.

    Fields:
        name:             Logical section name (e.g. "auditor_bundle").
        source_module:    Dotted module path that produced the section.
        path_in_archive:  Relative directory path inside the bundle.
        content_hash:     SHA-256 hex digest over the section's files
                          (see compute_section_content_hash).
        artifact_count:   Number of files written under the section dir.
    """

    name: str
    source_module: str
    path_in_archive: str
    content_hash: str
    artifact_count: int

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "source_module": self.source_module,
            "path_in_archive": self.path_in_archive,
            "content_hash": self.content_hash,
            "artifact_count": self.artifact_count,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "SectionRecord":
        return cls(
            name=d["name"],
            source_module=d["source_module"],
            path_in_archive=d["path_in_archive"],
            content_hash=d["content_hash"],
            artifact_count=d["artifact_count"],
        )


@dataclass(frozen=True)
class CertificationSubmissionPackage:
    """
    Top-level manifest of a certification submission bundle.

    Fields:
        bundle_id:       Stable UUID4 of the bundle.
        exported_at:     ISO-8601 UTC timestamp of export.
        schema_version:  Manifest schema version (currently "1.0").
        sections:        Tuple of SectionRecord, one per composed section.
        aggregate_hash:  SHA-256 over canonical {bundle_id, schema_version,
                         sections[name+content_hash]} payload.
        signature:       Optional JSON-encoded {sig, pub_key_pem} string for
                         offline signature verification, or None if unsigned.
    """

    bundle_id: str
    exported_at: str
    schema_version: str = "1.0"
    sections: tuple = ()  # tuple[SectionRecord, ...]
    aggregate_hash: str = ""
    signature: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "bundle_id": self.bundle_id,
            "exported_at": self.exported_at,
            "schema_version": self.schema_version,
            "sections": [s.to_dict() for s in self.sections],
            "aggregate_hash": self.aggregate_hash,
            "signature": self.signature,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "CertificationSubmissionPackage":
        sections = tuple(SectionRecord.from_dict(s) for s in d.get("sections", []))
        return cls(
            bundle_id=d["bundle_id"],
            exported_at=d["exported_at"],
            schema_version=d.get("schema_version", "1.0"),
            sections=sections,
            aggregate_hash=d.get("aggregate_hash", ""),
            signature=d.get("signature"),
        )


@dataclass(frozen=True)
class SectionVerification:
    """Per-section verification outcome."""

    name: str
    content_hash_ok: bool
    inner_verifier_ok: Optional[bool]
    tampered_paths: tuple = ()  # tuple[str, ...]


@dataclass(frozen=True)
class VerificationResult:
    """Aggregate verification result for a submission package."""

    valid: bool
    aggregate_hash_ok: bool
    signature_ok: Optional[bool]
    section_results: tuple = ()  # tuple[SectionVerification, ...]
    errors: tuple = ()           # tuple[str, ...]


def compute_aggregate_hash(
    bundle_id: str,
    schema_version: str,
    sections: tuple,
) -> str:
    """
    SHA-256 over canonical JSON of the manifest minus volatile fields.

    Payload: {
      "bundle_id":      bundle_id,
      "schema_version": schema_version,
      "sections": [
        {"name": ..., "content_hash": ...},  sorted by name
      ],
    }
    """
    payload = {
        "bundle_id": bundle_id,
        "schema_version": schema_version,
        "sections": sorted(
            ({"name": s.name, "content_hash": s.content_hash} for s in sections),
            key=lambda x: x["name"],
        ),
    }
    canonical = json.dumps(
        payload, sort_keys=True, ensure_ascii=True, separators=(",", ":")
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
