# WQ-UNI-021
"""
CBOM Expander — enumerates newly identified cryptographic surfaces CBOM-031 through CBOM-036.

These six surfaces were identified during the WQ-UNI-021 CBOM expansion audit and cover
cryptographic operations that were present in the codebase but absent from the original
WQ-UNI-001 CBOM baseline.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class CBOMEntry:
    """Immutable record of a single cryptographic surface."""
    cbom_id: str       # e.g. "CBOM-031"
    surface: str       # human-readable surface name / module path
    algorithm: str     # e.g. "SHA-256", "Ed25519", "AES-256-GCM"
    library: str       # e.g. "hashlib (stdlib)", "cryptography (PyPI)"
    key_size: str      # e.g. "256 bits", "N/A — hash only"
    usage: str         # concise description of how the primitive is used
    risk_level: str    # "low" | "medium" | "high"
    wq_ticket: str     # originating work-queue ticket reference


class CBOMExpander:
    """
    Enumerates and validates CBOM surfaces added in the WQ-UNI-021 expansion pass.

    Usage
    -----
    expander = CBOMExpander()
    entries = expander.enumerate_new_surfaces()
    for entry in entries:
        assert expander.validate_entry(entry)
    """

    _REQUIRED_FIELDS = (
        "cbom_id",
        "surface",
        "algorithm",
        "library",
        "key_size",
        "usage",
        "risk_level",
        "wq_ticket",
    )

    def enumerate_new_surfaces(self) -> List[CBOMEntry]:
        """Return the six new CBOM surfaces identified in WQ-UNI-021."""
        return [
            CBOMEntry(
                cbom_id="CBOM-031",
                surface="runtime.diagnostics.causal_trace",
                algorithm="SHA-256",
                library="hashlib (stdlib)",
                key_size="N/A — hash only",
                usage=(
                    "hashlib.sha256(canonical_event_bytes).hexdigest() — "
                    "causal trace event fingerprinting for tamper-evident chain linkage"
                ),
                risk_level="low",
                wq_ticket="WQ-UNI-021",
            ),
            CBOMEntry(
                cbom_id="CBOM-032",
                surface="runtime.compliance.attestation (HMAC key rotation)",
                algorithm="HMAC-SHA-256",
                library="hmac (stdlib), hashlib (stdlib)",
                key_size="256 bits (HMAC key)",
                usage=(
                    "hmac.new(rotated_secret, canonical.encode(), hashlib.sha256).hexdigest() — "
                    "attestation HMAC re-keyed via key-store rotation; "
                    "surface extends CBOM-016 to cover the rotated-key path"
                ),
                risk_level="medium",
                wq_ticket="WQ-UNI-021",
            ),
            CBOMEntry(
                cbom_id="CBOM-033",
                surface="runtime.secrets_management.crypto_asset_classification",
                algorithm="SHA-256",
                library="hashlib (stdlib)",
                key_size="N/A — hash only",
                usage=(
                    "hashlib.sha256(asset_descriptor.encode('utf-8')).hexdigest() — "
                    "crypto asset classification record fingerprint"
                ),
                risk_level="low",
                wq_ticket="WQ-UNI-021",
            ),
            CBOMEntry(
                cbom_id="CBOM-034",
                surface="runtime.secrets_management.hndl_risk",
                algorithm="SHA-256",
                library="hashlib (stdlib)",
                key_size="N/A — hash only",
                usage=(
                    "hashlib.sha256(risk_record_bytes).hexdigest() — "
                    "Harvest-Now-Decrypt-Later (HNDL) risk assessment record integrity hash"
                ),
                risk_level="low",
                wq_ticket="WQ-UNI-021",
            ),
            CBOMEntry(
                cbom_id="CBOM-035",
                surface="runtime.secrets_management.hybrid_crypto",
                algorithm="AES-256-GCM + Ed25519",
                library="cryptography.hazmat (PyPI)",
                key_size="256 bits (AES key); 256-bit curve (Ed25519)",
                usage=(
                    "AESGCM(session_key).encrypt(nonce, plaintext, None) combined with "
                    "Ed25519PrivateKey.sign(ciphertext) — hybrid encryption envelope for "
                    "post-quantum transition readiness layer"
                ),
                risk_level="medium",
                wq_ticket="WQ-UNI-021",
            ),
            CBOMEntry(
                cbom_id="CBOM-036",
                surface="runtime.secrets_management.pqc_readiness_report",
                algorithm="SHA-256 (inventory hash)",
                library="hashlib (stdlib)",
                key_size="N/A — hash only",
                usage=(
                    "hashlib.sha256(report_canonical.encode('utf-8')).hexdigest() — "
                    "post-quantum cryptography readiness report content fingerprint"
                ),
                risk_level="low",
                wq_ticket="WQ-UNI-021",
            ),
        ]

    def validate_entry(self, entry: CBOMEntry) -> bool:
        """
        Return True iff the entry is a valid CBOMEntry with all required fields populated.

        Raises
        ------
        TypeError
            If *entry* is not a CBOMEntry instance.
        ValueError
            If any required field is empty or None.
        """
        if not isinstance(entry, CBOMEntry):
            raise TypeError(f"Expected CBOMEntry, got {type(entry).__name__}")

        for field in self._REQUIRED_FIELDS:
            value = getattr(entry, field, None)
            if not value:
                raise ValueError(
                    f"CBOMEntry field '{field}' is required but was empty or None "
                    f"(entry: {entry.cbom_id!r})"
                )

        return True
