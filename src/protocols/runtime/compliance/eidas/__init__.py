"""
eIDAS 2.0 compliance modules.

WQ-UNI-442  — Digital Identity Framework
WQ-UNI-443  — Qualified Signatures
WQ-UNI-3238 — Testimony Signing Adapter (attestation signing only)
"""

from src.protocols.runtime.compliance.eidas.testimony_signer import (
    sign_testimony,
    verify_signed_testimony,
)

__all__ = ["sign_testimony", "verify_signed_testimony"]
