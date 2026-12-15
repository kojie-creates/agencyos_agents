"""
runtime/upload — shared upload primitives — WQ-UNI-3024.

Modules:
    sanitizer   — hardened PDF sanitization (strip JS/actions, magic-byte sniff)
    r2_keying  — R2 object key convention + helpers
    audit      — Witness event taxonomy helpers
    isolation  — org-scope isolation check
    retention  — retention sweeper

Consumed by:
    WQ-UNI-3009 (EVF upload)
    WQ-UNI-3010 (workflow PDF upload)
"""

from src.protocols.runtime.upload.sanitizer import (
    PDFSanitizer,
    SanitizerConfig,
    SanitizerError,
    CorruptPDFError,
    EncryptedPDFError,
    MissingTextLayerError,
)
from src.protocols.runtime.upload.r2_keying import (
    UploadKey,
    build_upload_key,
    parse_upload_key,
    InvalidKeyError,
    extract_key_components,
)
from src.protocols.runtime.upload.audit import (
    UploadEventKind,
    UPLOAD_SUBSYSTEM_KINDS,
    build_received_event,
    build_parsed_event,
    build_confirmed_event,
    build_discarded_event,
    build_purged_event,
    build_isolation_violation_event,
    build_event,
)
from src.protocols.runtime.upload.isolation import (
    OrgScopeError,
    check_org_scope,
    validate_upload_key_for_org,
)
from src.protocols.runtime.upload.retention import (
    RetentionPolicy,
    UploadRetentionRecord,
    RetentionSweeper,
    RetentionError,
    SweepResult,
    PRECONFIRM_TTL,
    POSTCONFIRM_TTL,
)

__all__ = [
    # sanitizer
    "PDFSanitizer",
    "SanitizerConfig",
    "SanitizerError",
    "CorruptPDFError",
    "EncryptedPDFError",
    "MissingTextLayerError",
    # r2_keying
    "UploadKey",
    "build_upload_key",
    "parse_upload_key",
    "InvalidKeyError",
    "extract_key_components",
    # audit
    "UploadEventKind",
    "UPLOAD_SUBSYSTEM_KINDS",
    "build_received_event",
    "build_parsed_event",
    "build_confirmed_event",
    "build_discarded_event",
    "build_purged_event",
    "build_isolation_violation_event",
    "build_event",
    # isolation
    "OrgScopeError",
    "check_org_scope",
    "validate_upload_key_for_org",
    # retention
    "RetentionPolicy",
    "UploadRetentionRecord",
    "RetentionSweeper",
    "RetentionError",
    "SweepResult",
    "PRECONFIRM_TTL",
    "POSTCONFIRM_TTL",
]
