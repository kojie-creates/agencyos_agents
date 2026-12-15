"""
runtime.storage.uploads — R2 upload storage foundation (WQ-UNI-3030).

Subsystem-agnostic primitives shared by EVF (WQ-UNI-3009) and workflow
(WQ-UNI-3010) upload subsystems. Object key convention:

    {subsystem}-uploads/{org_id}/{session_id}/{sha256}.pdf

Public surface (per WQ-UNI-3030 architect design Amendment 1):
    r2_client, put_object, get_object, signed_url, delete_object,
    sanitize_pdf, register_retention_policy, sweep_expired,
    erase_org, emit_upload_event, emit_confirmed_event, check_and_record.

Author-cannot-be-verifier: emit_upload_event refuses kind="confirmed";
emit_confirmed_event requires from_commit_path=True.

Region/jurisdiction binding (WQ-UNI-204):
    R2_REGION env supplies `region` for the immutable event log.
    UPLOAD_JURISDICTION env (defaulting to R2_REGION) supplies
    `jurisdiction`. Production deployments SHOULD set
    UPLOAD_JURISDICTION explicitly when storage residency and legal
    jurisdiction differ (e.g. data stored in EU but processed under
    UK jurisdiction).
"""

from src.protocols.runtime.storage.uploads.client import R2Client, R2ConfigError, r2_client
from src.protocols.runtime.storage.uploads.primitives import (
    IsolationViolation,
    PutResult,
    delete_object,
    get_object,
    put_object,
    signed_url,
)
from src.protocols.runtime.storage.uploads.sanitizer import (
    CorruptPdfError,
    EncryptedPdfError,
    NotPdfError,
    SanitizeError,
    SanitizeResult,
    sanitize_pdf,
)
from src.protocols.runtime.storage.uploads.retention import (
    RetentionPolicy,
    register_retention_policy,
    sweep_expired,
)
from src.protocols.runtime.storage.uploads.erasure import erase_org
from src.protocols.runtime.storage.uploads.audit import (
    UploadEventKind,
    emit_confirmed_event,
    emit_upload_event,
)
from src.protocols.runtime.storage.uploads.rate_limit import RateLimitExceeded, check_and_record

__all__ = [
    "R2Client",
    "R2ConfigError",
    "r2_client",
    "PutResult",
    "IsolationViolation",
    "put_object",
    "get_object",
    "signed_url",
    "delete_object",
    "SanitizeResult",
    "SanitizeError",
    "EncryptedPdfError",
    "CorruptPdfError",
    "NotPdfError",
    "sanitize_pdf",
    "RetentionPolicy",
    "register_retention_policy",
    "sweep_expired",
    "erase_org",
    "UploadEventKind",
    "emit_upload_event",
    "emit_confirmed_event",
    "RateLimitExceeded",
    "check_and_record",
]
