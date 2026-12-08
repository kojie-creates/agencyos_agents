"""
R2 keying convention — WQ-UNI-3024, extended WQ-UNI-492.

Convention: {subsystem}-uploads/{org_id}/{session_id}/{sha256}.{ext}

Consumed by both EVF upload (WQ-UNI-3009) and workflow PDF upload (WQ-UNI-3010).
Extension defaults to "pdf" for backward compatibility.
Supported extensions (WQ-UNI-492): pdf, docx, xlsx.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Tuple


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class InvalidKeyError(Exception):
    """Raised when an R2 object key does not conform to the upload convention."""


# ---------------------------------------------------------------------------
# Dataclass
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class UploadKey:
    """
    Parsed components of an upload R2 object key.

    Fields:
        subsystem  — e.g. "evf", "workflow"
        org_id     — tenant boundary
        session_id — work-queue session identifier
        sha256     — SHA-256 hex of the file content
        extension  — file extension (e.g. "pdf", "docx", "xlsx"); defaults to "pdf"
    """

    subsystem: str
    org_id: str
    session_id: str
    sha256: str
    extension: str = "pdf"

    def __str__(self) -> str:
        return f"{self.subsystem}-uploads/{self.org_id}/{self.session_id}/{self.sha256}.{self.extension}"


# ---------------------------------------------------------------------------
# Key building
# ---------------------------------------------------------------------------


def build_upload_key(
    subsystem: str,
    org_id: str,
    session_id: str,
    file_bytes: bytes,
    extension: str = "pdf",
) -> str:
    """
    Build an R2 object key per the upload convention.

    Args:
        subsystem  — one of "evf", "workflow" (or any subsystem label)
        org_id     — tenant/organisation identifier
        session_id — work-queue session identifier
        file_bytes — raw file bytes; SHA-256 is computed from these
        extension  — file extension (default "pdf"; also "docx", "xlsx")

    Returns:
        str: key of the form "{subsystem}-uploads/{org_id}/{session_id}/{sha256}.{ext}"
    """
    sha = hashlib.sha256(file_bytes).hexdigest()
    return f"{subsystem}-uploads/{org_id}/{session_id}/{sha}.{extension}"


# ---------------------------------------------------------------------------
# Key parsing
# ---------------------------------------------------------------------------

# Regex: {subsystem}-uploads/{org_id}/{session_id}/{sha256}.{ext}
# Supported extensions: pdf, docx, xlsx (WQ-UNI-492)
_KEY_RE = re.compile(
    r"^(?P<subsystem>[a-z][a-z0-9_]*)-uploads/"
    r"(?P<org_id>[^/]+)/"
    r"(?P<session_id>[^/]+)/"
    r"(?P<sha256>[a-f0-9]{64})"
    r"\.(?P<extension>pdf|docx|xlsx)$",
    re.IGNORECASE,
)


def parse_upload_key(key: str) -> UploadKey:
    """
    Parse an R2 object key into its components.

    Args:
        key — full R2 object key string

    Returns:
        UploadKey with subsystem, org_id, session_id, sha256, extension

    Raises:
        InvalidKeyError: key does not match the upload convention
    """
    key = key.strip()
    if not key:
        raise InvalidKeyError("key is empty")

    match = _KEY_RE.match(key)
    if not match:
        raise InvalidKeyError(
            f"key {key!r} does not match the upload convention: "
            "{subsystem}-uploads/{org_id}/{session_id}/{sha256}.{ext} "
            "(ext=pdf|docx|xlsx)"
        )

    return UploadKey(
        subsystem=match.group("subsystem").lower(),
        org_id=match.group("org_id"),
        session_id=match.group("session_id"),
        sha256=match.group("sha256").lower(),
        extension=match.group("extension").lower(),
    )


def extract_key_components(key: str) -> Tuple[str, str, str, str, str]:
    """
    Parse an R2 object key and return raw component tuple.

    Convenience wrapper around parse_upload_key for callers
    that want a plain tuple.

    Returns:
        (subsystem, org_id, session_id, sha256, extension)
    """
    parsed = parse_upload_key(key)
    return (parsed.subsystem, parsed.org_id, parsed.session_id, parsed.sha256, parsed.extension)
