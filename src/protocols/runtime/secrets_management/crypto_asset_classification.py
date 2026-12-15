"""
runtime/secrets/crypto_asset_classification.py -- WQ-UNI-022

Cryptographic Asset Classification.

Classifies cryptographic assets (algorithms, keys, protocols) by:
  - Asset type    (symmetric / asymmetric / hash / mac / kdf / pqc / tls_protocol)
  - Strength tier (quantum_safe / strong / adequate / weak / deprecated)
  - Usage context (at_rest / in_transit / signing / authentication / key_derivation)
  - Compliance alignment (FIPS 140-3, NIST SP 800-131A, CNSA 2.0, etc.)

Design constraints (from WQ-UNI-022 admissibility criteria):
  - All outputs strictly derived from validated inputs and execution paths.
  - Outputs are deterministic and reproducible under identical conditions.
  - No implicit assumptions or inferred states are allowed in final outputs.
  - All system states must be explicitly validated before being accepted.
  - Any missing, unknown, or unverifiable data results in a failure state, not a pass.
  - All outputs include temporal validity context where applicable.
  - Outputs conform to any defined upstream or downstream schema contracts.
  - No downstream system dependency may rely on inferred or missing data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Error sentinel
# ---------------------------------------------------------------------------

class UnknownAlgorithmError(Exception):
    """
    Raised when CryptoAssetClassifier receives an algorithm / key-size / usage
    combination that has no defined classification.

    Per WQ-UNI-022 admissibility: missing or unverifiable data must produce a
    failure state, never a silent pass.
    """


class DuplicateAssetError(Exception):
    """Raised when a duplicate asset_id is registered in CryptoAssetRegistry."""


# ---------------------------------------------------------------------------
# Classification enums
# ---------------------------------------------------------------------------

class CryptoAssetType(str, Enum):
    """The cryptographic primitive category of an asset."""

    SYMMETRIC     = "symmetric"       # e.g. AES, ChaCha20
    ASYMMETRIC    = "asymmetric"      # e.g. RSA, EC
    HASH          = "hash"            # e.g. SHA-256, SHA-3
    MAC           = "mac"             # e.g. HMAC-SHA256, CMAC
    KDF           = "kdf"             # e.g. PBKDF2, HKDF, Argon2
    PQC           = "pqc"             # post-quantum cryptography (e.g. ML-KEM, ML-DSA)
    TLS_PROTOCOL  = "tls_protocol"    # TLS version token


class StrengthTier(str, Enum):
    """
    Security strength classification.

    QUANTUM_SAFE  — Provides security against both classical and quantum adversaries
                    (CNSA 2.0 / NIST PQC Round 3+ finalists).
    STRONG        — Provides ≥ 128-bit classical security; not yet quantum-safe.
    ADEQUATE      — Provides 80–112 bit classical security; acceptable for limited contexts.
    WEAK          — Below 80-bit classical security equivalent; avoid in new designs.
    DEPRECATED    — Cryptographically broken or withdrawn by standards body.
    """

    QUANTUM_SAFE  = "quantum_safe"
    STRONG        = "strong"
    ADEQUATE      = "adequate"
    WEAK          = "weak"
    DEPRECATED    = "deprecated"


class UsageContext(str, Enum):
    """The operational role in which a crypto asset is employed."""

    AT_REST         = "at_rest"         # data encryption at rest
    IN_TRANSIT      = "in_transit"      # transport layer / channel encryption
    SIGNING         = "signing"         # digital signatures / integrity proofs
    AUTHENTICATION  = "authentication"  # credential hashing, token generation
    KEY_DERIVATION  = "key_derivation"  # deriving keys from key material or passwords


# ---------------------------------------------------------------------------
# CryptoAsset dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CryptoAsset:
    """
    Immutable, fully-typed descriptor of a classified cryptographic asset.

    Fields
    ------
    asset_id        : Stable, unique identifier (e.g. "aes-256", "rsa-2048").
    algorithm       : Human-readable algorithm name (e.g. "AES-256-GCM").
    asset_type      : CryptoAssetType enum value.
    strength_tier   : StrengthTier enum value.
    usage_contexts  : Non-empty list of UsageContext values this asset may serve.
    key_size_bits   : Nominal key or security-parameter size in bits, or None if
                      not applicable (e.g. hash functions, TLS protocol tokens).
    compliance_refs : Standards / framework references (e.g. "FIPS 140-3",
                      "NIST SP 800-131A", "CNSA 2.0").
    notes           : Human-readable classification rationale.
    classified_at   : UTC timestamp at which classification was recorded.
    """

    asset_id       : str
    algorithm      : str
    asset_type     : CryptoAssetType
    strength_tier  : StrengthTier
    usage_contexts : list[UsageContext]
    key_size_bits  : Optional[int]
    compliance_refs: list[str]
    notes          : str
    classified_at  : datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    def __post_init__(self) -> None:
        if not self.asset_id or not self.asset_id.strip():
            raise ValueError("CryptoAsset: asset_id must not be empty")
        if not self.algorithm or not self.algorithm.strip():
            raise ValueError("CryptoAsset: algorithm must not be empty")
        if not self.usage_contexts:
            raise ValueError("CryptoAsset: usage_contexts must not be empty")
        if self.classified_at.tzinfo is None:
            raise ValueError("CryptoAsset: classified_at must be timezone-aware")
        if self.key_size_bits is not None and self.key_size_bits <= 0:
            raise ValueError("CryptoAsset: key_size_bits must be a positive integer")


# ---------------------------------------------------------------------------
# CryptoAssetClassifier
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Internal lookup table — each entry is a tuple:
#   (asset_id, algorithm_display, asset_type, strength_tier,
#    usage_contexts, key_size_bits, compliance_refs, notes)
#
# Key format used for lookup: algorithm_canonical (lower-case, stripped).
# Where key size matters, the lookup key encodes the size.
# ---------------------------------------------------------------------------

_CLASSIFICATION_TABLE: dict[str, tuple] = {
    # ---- Symmetric -------------------------------------------------------
    "aes-256": (
        "aes-256",
        "AES-256-GCM",
        CryptoAssetType.SYMMETRIC,
        StrengthTier.STRONG,
        [UsageContext.AT_REST, UsageContext.IN_TRANSIT],
        256,
        ["FIPS 197", "NIST SP 800-38D", "FIPS 140-3"],
        "AES-256 with GCM provides 128-bit security margin; approved for "
        "sensitive data at rest and in transit. Not quantum-safe at full "
        "256-bit strength against Grover's algorithm (effective ~128-bit QC).",
    ),

    # ---- Asymmetric — RSA ------------------------------------------------
    "rsa-2048": (
        "rsa-2048",
        "RSA-2048",
        CryptoAssetType.ASYMMETRIC,
        StrengthTier.ADEQUATE,
        [UsageContext.SIGNING, UsageContext.IN_TRANSIT],
        2048,
        ["NIST SP 800-131A Rev 2", "FIPS 186-5"],
        "RSA-2048 provides ~112-bit classical security. Adequate for legacy "
        "use until 2030 per NIST SP 800-131A; must migrate to RSA-3072+ or "
        "PQC before then. Not quantum-safe.",
    ),
    "rsa-4096": (
        "rsa-4096",
        "RSA-4096",
        CryptoAssetType.ASYMMETRIC,
        StrengthTier.STRONG,
        [UsageContext.SIGNING, UsageContext.IN_TRANSIT],
        4096,
        ["NIST SP 800-131A Rev 2", "FIPS 186-5"],
        "RSA-4096 provides ~140-bit classical security. Stronger than "
        "RSA-2048 but still not quantum-safe; suitable for medium-term use.",
    ),

    # ---- Hash ------------------------------------------------------------
    "sha-256": (
        "sha-256",
        "SHA-256",
        CryptoAssetType.HASH,
        StrengthTier.STRONG,
        [UsageContext.SIGNING, UsageContext.AUTHENTICATION, UsageContext.AT_REST],
        256,
        ["FIPS 180-4", "NIST SP 800-107"],
        "SHA-256 provides 128-bit collision resistance. Approved for all "
        "general-purpose hashing; effective 128-bit security against quantum "
        "collision attacks (Brassard-Hoyer-Tapp).",
    ),
    "sha-3": (
        "sha-3",
        "SHA-3",
        CryptoAssetType.HASH,
        StrengthTier.QUANTUM_SAFE,
        [UsageContext.SIGNING, UsageContext.AUTHENTICATION, UsageContext.AT_REST],
        256,
        ["FIPS 202", "NIST SP 800-107", "CNSA 2.0"],
        "SHA-3 (Keccak) is NIST-approved and recommended under CNSA 2.0. "
        "Provides quantum-resistant collision resistance at 256-bit output.",
    ),

    # ---- MAC -------------------------------------------------------------
    "hmac-sha256": (
        "hmac-sha256",
        "HMAC-SHA256",
        CryptoAssetType.MAC,
        StrengthTier.STRONG,
        [UsageContext.AUTHENTICATION, UsageContext.SIGNING],
        256,
        ["FIPS 198-1", "NIST SP 800-107", "RFC 2104"],
        "HMAC-SHA256 provides 128-bit security when keyed with ≥256-bit "
        "key material. Widely approved for integrity and authentication.",
    ),

    # ---- KDF -------------------------------------------------------------
    "pbkdf2": (
        "pbkdf2",
        "PBKDF2",
        CryptoAssetType.KDF,
        StrengthTier.ADEQUATE,
        [UsageContext.KEY_DERIVATION, UsageContext.AUTHENTICATION],
        None,
        ["NIST SP 800-132", "RFC 8018", "FIPS 140-3"],
        "PBKDF2 is NIST-approved for password-based key derivation. "
        "Adequate when configured with ≥310,000 iterations and SHA-256 "
        "(OWASP 2023 guidance). Argon2id preferred for new designs.",
    ),
    "hkdf": (
        "hkdf",
        "HKDF",
        CryptoAssetType.KDF,
        StrengthTier.STRONG,
        [UsageContext.KEY_DERIVATION],
        None,
        ["NIST SP 800-56C Rev 2", "RFC 5869"],
        "HKDF (HMAC-based Key Derivation Function) is NIST-approved for "
        "deriving keys from high-entropy input key material (IKM). "
        "Not suitable for password-based derivation.",
    ),

    # ---- Asymmetric — EdDSA / ECDH ---------------------------------------
    "ed25519": (
        "ed25519",
        "Ed25519",
        CryptoAssetType.ASYMMETRIC,
        StrengthTier.STRONG,
        [UsageContext.SIGNING, UsageContext.AUTHENTICATION],
        255,
        ["RFC 8032", "FIPS 186-5", "NIST SP 800-186"],
        "Ed25519 provides ~128-bit classical security using the Edwards "
        "Curve 25519. FIPS 186-5 approved. Not quantum-safe; migrate to "
        "ML-DSA (CRYSTALS-Dilithium) under CNSA 2.0.",
    ),
    "x25519": (
        "x25519",
        "X25519",
        CryptoAssetType.ASYMMETRIC,
        StrengthTier.STRONG,
        [UsageContext.IN_TRANSIT, UsageContext.KEY_DERIVATION],
        255,
        ["RFC 7748", "NIST SP 800-186"],
        "X25519 (ECDH on Curve25519) provides ~128-bit classical security "
        "for key agreement. Not quantum-safe; CNSA 2.0 mandates transition "
        "to ML-KEM for key encapsulation.",
    ),

    # ---- PQC — ML-KEM (CRYSTALS-Kyber) -----------------------------------
    "ml-kem-768": (
        "ml-kem-768",
        "ML-KEM-768",
        CryptoAssetType.PQC,
        StrengthTier.QUANTUM_SAFE,
        [UsageContext.IN_TRANSIT, UsageContext.KEY_DERIVATION],
        768,
        ["FIPS 203", "CNSA 2.0", "NIST PQC Round 3"],
        "ML-KEM-768 (CRYSTALS-Kyber Level 3) is a NIST FIPS 203 finalized "
        "post-quantum key encapsulation mechanism. Provides NIST security "
        "level 3 (~AES-192 equivalent). Required by CNSA 2.0 for key "
        "agreement in new systems.",
    ),

    # ---- TLS Protocol Tokens ---------------------------------------------
    "tls-1.2": (
        "tls-1.2",
        "TLS 1.2",
        CryptoAssetType.TLS_PROTOCOL,
        StrengthTier.ADEQUATE,
        [UsageContext.IN_TRANSIT],
        None,
        ["RFC 5246", "NIST SP 800-52 Rev 2"],
        "TLS 1.2 is acceptable with strong cipher suites (ECDHE + AES-256-GCM "
        "+ SHA-384). NIST SP 800-52 Rev 2 permits TLS 1.2 as minimum; "
        "TLS 1.3 preferred. Weak cipher suites must be disabled.",
    ),
    "tls-1.3": (
        "tls-1.3",
        "TLS 1.3",
        CryptoAssetType.TLS_PROTOCOL,
        StrengthTier.STRONG,
        [UsageContext.IN_TRANSIT],
        None,
        ["RFC 8446", "NIST SP 800-52 Rev 2", "FIPS 140-3"],
        "TLS 1.3 removes legacy weak cipher suites, mandates forward secrecy, "
        "and reduces handshake latency. Recommended minimum for all new "
        "deployments per NIST SP 800-52 Rev 2.",
    ),
}

# Canonical normalization map for common alternate spellings
_ALGORITHM_ALIASES: dict[str, str] = {
    "aes256":          "aes-256",
    "aes-256-gcm":     "aes-256",
    "aes256gcm":       "aes-256",
    "rsa2048":         "rsa-2048",
    "rsa4096":         "rsa-4096",
    "sha256":          "sha-256",
    "sha-256":         "sha-256",
    "sha3":            "sha-3",
    "sha3-256":        "sha-3",
    "hmacsha256":      "hmac-sha256",
    "hmac-sha-256":    "hmac-sha256",
    "hkdf-sha256":     "hkdf",
    "pbkdf2-sha256":   "pbkdf2",
    "tls1.2":          "tls-1.2",
    "tls1.3":          "tls-1.3",
    "tls 1.2":         "tls-1.2",
    "tls 1.3":         "tls-1.3",
    "mlkem768":        "ml-kem-768",
    "ml_kem_768":      "ml-kem-768",
    "kyber768":        "ml-kem-768",
}


class CryptoAssetClassifier:
    """
    Stateless classifier that maps algorithm identifiers to CryptoAsset descriptors.

    All classification data is derived from the internal lookup table which is
    grounded in current NIST / FIPS / CNSA 2.0 guidance (as of 2026-04-14).

    Usage::

        classifier = CryptoAssetClassifier()
        asset = classifier.classify("AES-256", key_size=256, usage=UsageContext.AT_REST)

    Raises UnknownAlgorithmError for any algorithm not in the classification table,
    ensuring no unknown asset silently passes classification.
    """

    def classify(
        self,
        algorithm: str,
        key_size: Optional[int] = None,
        usage: Optional[UsageContext] = None,
        *,
        now: Optional[datetime] = None,
    ) -> CryptoAsset:
        """
        Classify a cryptographic algorithm.

        Args:
            algorithm : Algorithm name (case-insensitive; common aliases accepted).
            key_size  : Key size in bits — used to disambiguate RSA variants when
                        the algorithm string alone is ambiguous (e.g. "RSA").
                        Pass None if the algorithm string is already fully specified
                        (e.g. "RSA-2048").
            usage     : Caller-declared usage context.  Verified against the
                        asset's permitted usage_contexts; raises UnknownAlgorithmError
                        if incompatible.  Pass None to skip usage validation.
            now       : UTC datetime for classified_at (defaults to utcnow).

        Returns:
            CryptoAsset with all classification fields populated.

        Raises:
            UnknownAlgorithmError: if the algorithm is not in the classification
                                   table, or if the declared usage is not in the
                                   asset's permitted usage_contexts.
        """
        if not algorithm or not algorithm.strip():
            raise UnknownAlgorithmError(
                "CryptoAssetClassifier.classify: algorithm must not be empty"
            )

        if now is None:
            now = datetime.now(timezone.utc)

        if now.tzinfo is None:
            raise ValueError(
                "CryptoAssetClassifier.classify: 'now' must be timezone-aware"
            )

        canonical = self._canonicalize(algorithm, key_size)
        entry = _CLASSIFICATION_TABLE.get(canonical)

        if entry is None:
            raise UnknownAlgorithmError(
                f"CryptoAssetClassifier: algorithm '{algorithm}' "
                f"(canonical: '{canonical}') is not in the classification table. "
                "Per WQ-UNI-022 admissibility: missing data produces a failure state."
            )

        (
            asset_id,
            alg_display,
            asset_type,
            strength_tier,
            usage_contexts,
            key_size_bits,
            compliance_refs,
            notes,
        ) = entry

        asset = CryptoAsset(
            asset_id=asset_id,
            algorithm=alg_display,
            asset_type=asset_type,
            strength_tier=strength_tier,
            usage_contexts=list(usage_contexts),
            key_size_bits=key_size_bits,
            compliance_refs=list(compliance_refs),
            notes=notes,
            classified_at=now,
        )

        if usage is not None and usage not in asset.usage_contexts:
            raise UnknownAlgorithmError(
                f"CryptoAssetClassifier: algorithm '{algorithm}' is not "
                f"classified for usage '{usage.value}'. "
                f"Permitted usages: {[u.value for u in asset.usage_contexts]}. "
                "Per WQ-UNI-022: incompatible usage context produces a failure state."
            )

        return asset

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _canonicalize(algorithm: str, key_size: Optional[int]) -> str:
        """
        Normalize algorithm name to the lookup-table key.

        Normalization steps:
          1. Strip whitespace, lower-case.
          2. Try alias table.
          3. Synthesize RSA key with explicit key_size if algorithm is bare "rsa".
          4. Return as-is (direct table key lookup).
        """
        normalized = algorithm.strip().lower()

        # Check alias table first
        if normalized in _ALGORITHM_ALIASES:
            normalized = _ALGORITHM_ALIASES[normalized]

        # Handle bare "rsa" + explicit key_size
        if normalized == "rsa" and key_size is not None:
            normalized = f"rsa-{key_size}"

        return normalized


# ---------------------------------------------------------------------------
# CryptoAssetRegistry
# ---------------------------------------------------------------------------

class CryptoAssetRegistry:
    """
    Mutable registry of classified CryptoAsset instances.

    Provides:
      - register(asset)                    — add an asset
      - get(asset_id)                      — retrieve by ID
      - list_by_strength_tier(tier)        — filter by StrengthTier
      - list_deprecated()                  — shorthand for DEPRECATED tier
      - list_by_type(asset_type)           — filter by CryptoAssetType
      - list_by_usage(usage)               — filter by UsageContext

    All query methods return deterministic output (sorted by asset_id) to ensure
    reproducible results per WQ-UNI-022 admissibility criteria.

    Usage::

        registry = CryptoAssetRegistry()
        registry.register(classifier.classify("AES-256"))
        deprecated = registry.list_deprecated()
    """

    def __init__(self) -> None:
        self._assets: dict[str, CryptoAsset] = {}

    def register(self, asset: CryptoAsset) -> None:
        """
        Register a CryptoAsset.

        Args:
            asset: CryptoAsset to register.

        Raises:
            DuplicateAssetError: if an asset with the same asset_id is already
                                 registered.
        """
        if asset.asset_id in self._assets:
            raise DuplicateAssetError(
                f"CryptoAssetRegistry: asset_id '{asset.asset_id}' is already "
                "registered. Duplicate registrations are not permitted."
            )
        self._assets[asset.asset_id] = asset

    def get(self, asset_id: str) -> Optional[CryptoAsset]:
        """
        Retrieve an asset by asset_id.

        Returns None if no asset with the given ID is registered.
        """
        return self._assets.get(asset_id)

    def list_by_strength_tier(self, tier: StrengthTier) -> list[CryptoAsset]:
        """
        Return all assets with the given StrengthTier, sorted by asset_id.

        Args:
            tier: StrengthTier to filter by.

        Returns:
            Sorted list of CryptoAsset instances (may be empty).
        """
        return sorted(
            (a for a in self._assets.values() if a.strength_tier == tier),
            key=lambda a: a.asset_id,
        )

    def list_deprecated(self) -> list[CryptoAsset]:
        """
        Return all assets classified as DEPRECATED, sorted by asset_id.

        Convenience wrapper over list_by_strength_tier(StrengthTier.DEPRECATED).
        """
        return self.list_by_strength_tier(StrengthTier.DEPRECATED)

    def list_by_type(self, asset_type: CryptoAssetType) -> list[CryptoAsset]:
        """
        Return all assets of the given CryptoAssetType, sorted by asset_id.

        Args:
            asset_type: CryptoAssetType to filter by.

        Returns:
            Sorted list of CryptoAsset instances (may be empty).
        """
        return sorted(
            (a for a in self._assets.values() if a.asset_type == asset_type),
            key=lambda a: a.asset_id,
        )

    def list_by_usage(self, usage: UsageContext) -> list[CryptoAsset]:
        """
        Return all assets whose usage_contexts include the given UsageContext,
        sorted by asset_id.

        Args:
            usage: UsageContext to filter by.

        Returns:
            Sorted list of CryptoAsset instances (may be empty).
        """
        return sorted(
            (a for a in self._assets.values() if usage in a.usage_contexts),
            key=lambda a: a.asset_id,
        )

    def all_assets(self) -> list[CryptoAsset]:
        """Return all registered assets sorted by asset_id."""
        return sorted(self._assets.values(), key=lambda a: a.asset_id)


# ---------------------------------------------------------------------------
# Convenience: build a pre-populated registry of all known assets
# ---------------------------------------------------------------------------

def build_default_registry(*, now: Optional[datetime] = None) -> CryptoAssetRegistry:
    """
    Build and return a CryptoAssetRegistry pre-populated with all assets
    defined in the classification table.

    All assets are classified at `now` (defaults to utcnow).  The returned
    registry is deterministic and reproducible given the same `now`.

    Returns:
        CryptoAssetRegistry with one CryptoAsset per classification table entry.
    """
    if now is None:
        now = datetime.now(timezone.utc)

    classifier = CryptoAssetClassifier()
    registry = CryptoAssetRegistry()

    # Canonical keys that map directly into the table (not aliases)
    canonical_keys = list(_CLASSIFICATION_TABLE.keys())

    for key in canonical_keys:
        asset = classifier.classify(key, now=now)
        registry.register(asset)

    return registry
