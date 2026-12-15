"""
Upload primitives — put/get/signed_url/delete with cross-org isolation guard.

Object key convention:  {subsystem}-uploads/{org_id}/{session_id}/{sha256}.{ext}
Per WQ-UNI-3030 architect design §2, extended WQ-UNI-492.

Supported content types (WQ-UNI-492): application/pdf, DOCX, XLSX.

Local-dev fallback: when R2 env vars are absent, operations transparently use
runtime_state/workflow_uploads/ on the local filesystem. This means zero
external dependency setup to run the upload pipeline in development.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from src.protocols.runtime.storage.uploads.client import R2Client, R2ConfigError, r2_client

_PDF_MAGIC = b"%PDF-"
_PKG_MAGIC = b"PK\x03\x04"  # DOCX / XLSX (Office Open XML)
_MAX_SIGNED_URL_TTL = 300
_PDF_CONTENT_TYPE = "application/pdf"
_DOCX_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
)
_XLSX_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)
# Content type allowlist (WQ-UNI-492)
_ALLOWED_CONTENT_TYPES = {_PDF_CONTENT_TYPE, _DOCX_CONTENT_TYPE, _XLSX_CONTENT_TYPE}

# Extension-to-content-type mapping for key building
_EXTENSION_CONTENT_TYPES = {
    "pdf": _PDF_CONTENT_TYPE,
    "docx": _DOCX_CONTENT_TYPE,
    "xlsx": _XLSX_CONTENT_TYPE,
}


@dataclass(frozen=True)
class PutResult:
    object_key: str
    sha256: str
    size: int


class IsolationViolation(Exception):
    """Raised when the org_id segment of an object_key does not match expected_org_id."""


def _build_key(subsystem: str, org_id: str, session_id: str, sha256: str, extension: str = "pdf") -> str:
    return f"{subsystem}-uploads/{org_id}/{session_id}/{sha256}.{extension}"


def _key_org_id(object_key: str) -> str:
    parts = object_key.split("/")
    if len(parts) < 4:
        raise IsolationViolation(f"Malformed object_key: {object_key!r}")
    return parts[1]


def _key_subsystem(object_key: str) -> str:
    parts = object_key.split("/")
    if not parts or not parts[0].endswith("-uploads"):
        return "unknown"
    return parts[0][: -len("-uploads")]


_LOCAL_STORAGE_ROOT = Path(os.environ.get(
    "ORIN_STORAGE_ROOT",
    Path(__file__).resolve().parent.parent.parent.parent / "runtime_state" / "workflow_uploads",
))


def _local_path(object_key: str) -> Path:
    """Map an object key to a local filesystem path under the storage root."""
    # Strip leading slash if present for safe join, ensure no path traversal.
    safe_key = object_key.lstrip("/")
    resolved = (_LOCAL_STORAGE_ROOT / safe_key).resolve()
    if not str(resolved).startswith(str(_LOCAL_STORAGE_ROOT.resolve())):
        raise IsolationViolation(f"Path traversal detected in object_key: {object_key!r}")
    return resolved


def _check_isolation(object_key: str, expected_org_id: str) -> None:
    """Hard-fail isolation guard. Emits isolation_violation event then raises."""
    actual = _key_org_id(object_key)
    if actual != expected_org_id:
        # Emit BEFORE raising so the audit trail records the attempt.
        from src.protocols.runtime.storage.uploads.audit import emit_upload_event, UploadEventKind

        emit_upload_event(
            subsystem=_key_subsystem(object_key),
            kind=UploadEventKind.isolation_violation,
            org_id=actual,
            payload={
                "object_key": object_key,
                "attempted_org_id": expected_org_id,
            },
        )
        raise IsolationViolation(
            f"Cross-org access denied: key segment {actual!r} != "
            f"expected_org_id {expected_org_id!r}"
        )


def put_object(
    *,
    subsystem: str,
    org_id: str,
    session_id: str,
    file_bytes: bytes,
    content_type: str,
    client: Optional[R2Client] = None,
) -> PutResult:
    """
    Upload bytes to R2 with AES-256 SSE.

    Falls back to local filesystem (runtime_state/workflow_uploads/) when R2
    env vars are absent — no-op for development with zero config.

    content_type must be one of the allowed types (PDF, DOCX, XLSX);
    magic-bytes are sniffed per format.
    sha256 is computed over the input bytes; key built per convention.
    """
    if content_type not in _ALLOWED_CONTENT_TYPES:
        raise ValueError(
            f"content_type must be one of {_ALLOWED_CONTENT_TYPES}, got {content_type!r}"
        )

    # Map content type to expected magic bytes
    if content_type == _PDF_CONTENT_TYPE and not file_bytes.startswith(_PDF_MAGIC):
        raise ValueError("file_bytes does not start with %PDF- magic header")
    if content_type in (_DOCX_CONTENT_TYPE, _XLSX_CONTENT_TYPE) and not file_bytes[:4] == _PKG_MAGIC:
        raise ValueError(
            f"file_bytes does not start with PK\\x03\\x04 magic header "
            f"expected for content_type {content_type!r}"
        )

    sha256 = hashlib.sha256(file_bytes).hexdigest()
    # Derive extension from content type
    ext = "pdf"
    if content_type == _DOCX_CONTENT_TYPE:
        ext = "docx"
    elif content_type == _XLSX_CONTENT_TYPE:
        ext = "xlsx"
    key = _build_key(subsystem, org_id, session_id, sha256, extension=ext)

    try:
        cli = client or r2_client()
        cli.s3.put_object(
            Bucket=cli.bucket,
            Key=key,
            Body=file_bytes,
            ContentType=content_type,
            ServerSideEncryption="AES256",
        )
    except R2ConfigError:
        # Local-filesystem fallback for development.
        dst = _local_path(key)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(file_bytes)
    try:
        from monitor.usage import set_storage_bytes as _ssb
        _ssb(org_id, len(file_bytes))
    except Exception:
        pass
    return PutResult(object_key=key, sha256=sha256, size=len(file_bytes))


def get_object(
    object_key: str,
    *,
    expected_org_id: str,
    client: Optional[R2Client] = None,
) -> bytes:
    """Round-trip retrieval. Hard-fail on org mismatch; emits isolation_violation."""
    _check_isolation(object_key, expected_org_id)
    try:
        cli = client or r2_client()
        resp = cli.s3.get_object(Bucket=cli.bucket, Key=object_key)
        body = resp["Body"]
        # boto3 stream — read fully.
        if hasattr(body, "read"):
            return body.read()
        return bytes(body)
    except R2ConfigError:
        return _local_path(object_key).read_bytes()


def signed_url(
    object_key: str,
    *,
    expected_org_id: str,
    ttl_seconds: int = 300,
    client: Optional[R2Client] = None,
) -> str:
    """
    Presigned GET URL. TTL is clamped to the 300s ceiling per 3009 §8.

    Falls back to local file:// URI when R2 is not configured.
    Per-object scope; no bucket-list permission granted.
    """
    if ttl_seconds <= 0:
        raise ValueError("ttl_seconds must be positive")
    _check_isolation(object_key, expected_org_id)
    try:
        ttl = min(ttl_seconds, _MAX_SIGNED_URL_TTL)
        cli = client or r2_client()
        return cli.s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": cli.bucket, "Key": object_key},
            ExpiresIn=ttl,
        )
    except R2ConfigError:
        return _local_path(object_key).as_uri()


def delete_object(
    object_key: str,
    *,
    expected_org_id: str,
    client: Optional[R2Client] = None,
) -> None:
    """Idempotent delete. Hard-fail isolation guard. No raise on missing key."""
    _check_isolation(object_key, expected_org_id)
    try:
        cli = client or r2_client()
        cli.s3.delete_object(Bucket=cli.bucket, Key=object_key)
    except R2ConfigError:
        _local_path(object_key).unlink(missing_ok=True)
