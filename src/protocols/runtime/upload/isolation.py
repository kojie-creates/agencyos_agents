"""
Org-scope isolation check — WQ-UNI-3024.

Validates that an R2 object key's second path segment matches the
authenticated org_id. Enforces the defence-in-depth isolation
layer described in architect design §8.

Consumed by both EVF upload (WQ-UNI-3009) and workflow PDF upload (WQ-UNI-3010).
"""

from __future__ import annotations

from src.protocols.runtime.upload.r2_keying import (
    InvalidKeyError,
    parse_upload_key,
    UploadKey,
)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class OrgScopeError(Exception):
    """
    Raised when an R2 object key does not belong to the authenticated org.

    Per architect design §8: this triggers a write-only
    evf_upload.isolation_violation audit event and ops alert.
    The error is NEVER surfaced to the client (no oracle for attackers).
    """


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def check_org_scope(key: str, org_id: str) -> None:
    """
    Validate that an R2 object key belongs to the given org.

    Enforces the org-segment check from architect design §8:
    key.split('/')[1] == org_id  (before parsing)

    Args:
        key   — full R2 object key
        org_id — authenticated org_id from session

    Raises:
        OrgScopeError: key does not belong to org_id

    Note:
        This check runs at the parse-worker boundary. On mismatch,
        a write-only isolation_violation event is emitted to the Witness
        ledger and an ops alert is triggered. The HTTP response to the
        client is a generic 500 — no information about the mismatch is
        exposed.
    """
    if not key or not org_id:
        raise OrgScopeError(
            "upload isolation check failed: key or org_id is empty"
        )

    segments = key.split("/")
    if len(segments) < 2:
        raise OrgScopeError(
            f"upload isolation check failed: key {key!r} has too few path segments"
        )

    key_org = segments[1]
    if key_org != org_id:
        raise OrgScopeError(
            f"upload isolation check failed: key org {key_org!r} "
            f"does not match authenticated org {org_id!r}"
        )


def validate_upload_key_for_org(
    key: str,
    org_id: str,
) -> UploadKey:
    """
    Parse an R2 object key AND validate its org segment.

    Combines parse_upload_key + check_org_scope in a single call.
    Use this at the parse-worker boundary entry point.

    Args:
        key    — full R2 object key
        org_id — authenticated org_id from session

    Returns:
        UploadKey — parsed key components

    Raises:
        InvalidKeyError: key format is invalid
        OrgScopeError: key format valid but org segment does not match
    """
    # First parse to get structured components
    parsed = parse_upload_key(key)

    # Then validate org scope
    check_org_scope(key, org_id)

    return parsed
