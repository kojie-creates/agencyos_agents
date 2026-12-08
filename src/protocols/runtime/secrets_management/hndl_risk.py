"""
runtime/secrets/hndl_risk.py -- WQ-UNI-020

HNDL (Harvest-Now-Decrypt-Later) Risk Detection and Enforcement.

Identifies long-lived data assets protected by quantum-vulnerable encryption
and classifies the risk of harvest-now-decrypt-later attack exposure.

Design constraints (inherited from project admissibility rules):
- All outputs are deterministic and reproducible under identical conditions.
- No implicit assumptions; every state is explicitly validated.
- Missing or unverifiable data produces a failure state, not a silent pass.
- Every enforcement result carries temporal validity context.
- Schema contracts with upstream modules (crypto_timeline, key_schema) are explicit.

Threat model:
  An adversary captures ciphertext today, intending to decrypt it once a
  cryptographically-relevant quantum computer (CRQC) is available.  A data
  asset is HNDL-exposed if BOTH conditions hold simultaneously:
    (1) The asset has a confidentiality lifetime that extends past the
        estimated CRQC availability horizon.
    (2) The asset is encrypted with a quantum-vulnerable algorithm (i.e. an
        algorithm whose quantum_vulnerable flag is True in the
        QuantumAlgorithmProfile registry).

Public API
----------
  QuantumVulnerabilityLevel   -- enum: SAFE, UNKNOWN, VULNERABLE, CRITICAL
  QuantumAlgorithmProfile     -- immutable record describing an algorithm's
                                 quantum exposure
  QuantumProfileRegistry      -- in-memory registry of QuantumAlgorithmProfile
                                 entries (keyed by algorithm_id)
  DataAsset                   -- immutable record representing a data asset to
                                 be scanned (algorithm_id + longevity metadata)
  HNDLRiskResult              -- immutable result of scanning one DataAsset
  HNDLEnforcementReport       -- aggregate report over a scan run
  HNDLRiskScanner             -- main class; scan() produces HNDLEnforcementReport
  HNDLScanError               -- raised on unrecoverable scan configuration error

Algorithm profiles for well-known algorithms are available via
``QuantumProfileRegistry.with_defaults(crqc_horizon_year)``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Default estimated year by which a cryptographically-relevant quantum
# computer (CRQC) is expected to break current public-key algorithms.
# This is a conservative upper bound used in risk classification.
# The NIST PQC timeline (2024) and NSA CNSA 2.0 (2022) inform this value.
DEFAULT_CRQC_HORIZON_YEAR: int = 2035


# ---------------------------------------------------------------------------
# Quantum vulnerability levels
# ---------------------------------------------------------------------------

class QuantumVulnerabilityLevel(str, Enum):
    """
    Classification of a cryptographic algorithm's exposure to quantum attack.

    SAFE       -- Algorithm is considered quantum-resistant (e.g. AES-256,
                  CRYSTALS-Kyber, CRYSTALS-Dilithium, SPHINCS+).
    UNKNOWN    -- Algorithm quantum exposure cannot be determined; treated as
                  a failure state for enforcement purposes.
    VULNERABLE -- Algorithm is known to be broken by Grover's algorithm
                  (symmetric) or Shor's algorithm (asymmetric/hash-based),
                  but with degraded (not total) security loss.
    CRITICAL   -- Algorithm is fully broken by a CRQC (e.g. RSA, ECC,
                  DSA, DH, classic Diffie-Hellman).  Data encrypted today
                  is fully readable post-CRQC.
    """

    SAFE = "safe"
    UNKNOWN = "unknown"
    VULNERABLE = "vulnerable"
    CRITICAL = "critical"


# ---------------------------------------------------------------------------
# Algorithm profile
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class QuantumAlgorithmProfile:
    """
    Immutable descriptor of a cryptographic algorithm's quantum exposure.

    Fields
    ------
    algorithm_id        : Canonical identifier matching AlgorithmRegistry
                          (e.g. "RSA-2048", "AES-256-GCM").
    display_name        : Human-readable name.
    vulnerability_level : QuantumVulnerabilityLevel for this algorithm.
    quantum_vulnerable  : Derived convenience flag; True when level is
                          VULNERABLE or CRITICAL.
    rationale           : Human-readable explanation of the classification.
    """

    algorithm_id: str
    display_name: str
    vulnerability_level: QuantumVulnerabilityLevel
    rationale: str

    @property
    def quantum_vulnerable(self) -> bool:
        """True when the algorithm offers insufficient post-quantum security."""
        return self.vulnerability_level in (
            QuantumVulnerabilityLevel.VULNERABLE,
            QuantumVulnerabilityLevel.CRITICAL,
        )


# ---------------------------------------------------------------------------
# Quantum profile registry
# ---------------------------------------------------------------------------

class QuantumProfileRegistry:
    """
    In-memory registry of QuantumAlgorithmProfile entries.

    An algorithm_id not present in the registry produces an UNKNOWN result
    during scanning, which is treated as a failure state.
    """

    def __init__(self) -> None:
        self._profiles: dict[str, QuantumAlgorithmProfile] = {}

    def register(self, profile: QuantumAlgorithmProfile) -> None:
        """
        Register a quantum algorithm profile.

        Raises:
            ValueError: if algorithm_id is already registered.
        """
        if profile.algorithm_id in self._profiles:
            raise ValueError(
                f"QuantumProfileRegistry: algorithm_id '{profile.algorithm_id}' "
                "is already registered"
            )
        self._profiles[profile.algorithm_id] = profile

    def get(self, algorithm_id: str) -> Optional[QuantumAlgorithmProfile]:
        """Return the profile for algorithm_id, or None if not registered."""
        return self._profiles.get(algorithm_id)

    def all_profiles(self) -> list[QuantumAlgorithmProfile]:
        """Return all profiles sorted by algorithm_id for determinism."""
        return sorted(self._profiles.values(), key=lambda p: p.algorithm_id)

    @classmethod
    def with_defaults(
        cls,
        crqc_horizon_year: int = DEFAULT_CRQC_HORIZON_YEAR,
    ) -> "QuantumProfileRegistry":
        """
        Return a registry pre-populated with profiles for well-known algorithms.

        These classifications are derived from:
        - NIST Post-Quantum Cryptography Standardization (FIPS 203/204/205, 2024)
        - NSA CNSA 2.0 (2022)
        - ETSI GR QSC 006 (2020)
        - NIST SP 800-131A Rev 3 (draft 2024)

        Args:
            crqc_horizon_year: Estimated year of CRQC availability (informational
                               only; stored in profile rationale).  Does not affect
                               classification logic — that is handled in
                               HNDLRiskScanner using the DataAsset's longevity
                               metadata.

        Returns:
            Pre-populated QuantumProfileRegistry.
        """
        registry = cls()
        horizon = crqc_horizon_year

        _defaults: list[tuple[str, str, QuantumVulnerabilityLevel, str]] = [
            # ----------------------------------------------------------------
            # CRITICAL: fully broken by Shor's algorithm on a CRQC
            # ----------------------------------------------------------------
            (
                "RSA-1024",
                "RSA 1024-bit",
                QuantumVulnerabilityLevel.CRITICAL,
                "Fully broken by Shor's algorithm on a CRQC; "
                f"CRQC horizon estimated {horizon}.",
            ),
            (
                "RSA-2048",
                "RSA 2048-bit",
                QuantumVulnerabilityLevel.CRITICAL,
                "Fully broken by Shor's algorithm on a CRQC; "
                f"CRQC horizon estimated {horizon}.",
            ),
            (
                "RSA-4096",
                "RSA 4096-bit",
                QuantumVulnerabilityLevel.CRITICAL,
                "Fully broken by Shor's algorithm on a CRQC regardless of key size; "
                f"CRQC horizon estimated {horizon}.",
            ),
            (
                "ECC-P256",
                "ECDSA/ECDH P-256",
                QuantumVulnerabilityLevel.CRITICAL,
                "Fully broken by Shor's algorithm on a CRQC; "
                "smaller key sizes are faster to attack; "
                f"CRQC horizon estimated {horizon}.",
            ),
            (
                "ECC-P384",
                "ECDSA/ECDH P-384",
                QuantumVulnerabilityLevel.CRITICAL,
                "Fully broken by Shor's algorithm on a CRQC; "
                f"CRQC horizon estimated {horizon}.",
            ),
            (
                "ECC-P521",
                "ECDSA/ECDH P-521",
                QuantumVulnerabilityLevel.CRITICAL,
                "Fully broken by Shor's algorithm on a CRQC; "
                f"CRQC horizon estimated {horizon}.",
            ),
            (
                "DH-2048",
                "Diffie-Hellman 2048-bit",
                QuantumVulnerabilityLevel.CRITICAL,
                "Fully broken by Shor's algorithm on a CRQC; "
                f"CRQC horizon estimated {horizon}.",
            ),
            (
                "DSA-2048",
                "DSA 2048-bit",
                QuantumVulnerabilityLevel.CRITICAL,
                "Fully broken by Shor's algorithm on a CRQC; "
                f"CRQC horizon estimated {horizon}.",
            ),
            # ----------------------------------------------------------------
            # VULNERABLE: weakened (not broken) by Grover's algorithm
            # ----------------------------------------------------------------
            (
                "AES-128-CBC",
                "AES-128 CBC",
                QuantumVulnerabilityLevel.VULNERABLE,
                "AES-128 effective security reduced to ~64 bits by Grover's "
                "algorithm; below NIST minimum recommendation of 128-bit "
                f"post-quantum security; CRQC horizon estimated {horizon}.",
            ),
            (
                "AES-128-GCM",
                "AES-128 GCM",
                QuantumVulnerabilityLevel.VULNERABLE,
                "AES-128 effective security reduced to ~64 bits by Grover's "
                "algorithm; below NIST minimum recommendation of 128-bit "
                f"post-quantum security; CRQC horizon estimated {horizon}.",
            ),
            (
                "3DES",
                "Triple DES (3DES)",
                QuantumVulnerabilityLevel.VULNERABLE,
                "3DES already deprecated (NIST SP 800-131A); "
                "Grover further halves effective key length; "
                f"CRQC horizon estimated {horizon}.",
            ),
            (
                "SHA-1",
                "SHA-1",
                QuantumVulnerabilityLevel.VULNERABLE,
                "SHA-1 classically broken; Grover further weakens; "
                "NIST deprecated 2011, disallowed 2014; "
                f"CRQC horizon estimated {horizon}.",
            ),
            (
                "SHA-256",
                "SHA-256",
                QuantumVulnerabilityLevel.VULNERABLE,
                "SHA-256 effective collision resistance reduced to ~128 bits "
                "by Grover; acceptable for many uses but below PQC targets "
                "for long-lived integrity; "
                f"CRQC horizon estimated {horizon}.",
            ),
            # ----------------------------------------------------------------
            # SAFE: quantum-resistant algorithms
            # ----------------------------------------------------------------
            (
                "AES-256-GCM",
                "AES-256 GCM",
                QuantumVulnerabilityLevel.SAFE,
                "AES-256 retains ~128-bit post-quantum security under Grover; "
                "meets NIST CNSA 2.0 symmetric encryption requirement.",
            ),
            (
                "AES-256-CBC",
                "AES-256 CBC",
                QuantumVulnerabilityLevel.SAFE,
                "AES-256 retains ~128-bit post-quantum security under Grover; "
                "CBC mode acceptable for data-at-rest; "
                "prefer GCM for authenticated encryption.",
            ),
            (
                "SHA-384",
                "SHA-384",
                QuantumVulnerabilityLevel.SAFE,
                "SHA-384 retains sufficient security margin post-Grover; "
                "meets CNSA 2.0 hash function requirement.",
            ),
            (
                "SHA-512",
                "SHA-512",
                QuantumVulnerabilityLevel.SAFE,
                "SHA-512 retains ~256-bit post-quantum security under Grover; "
                "meets CNSA 2.0 hash function requirement.",
            ),
            (
                "CRYSTALS-Kyber",
                "CRYSTALS-Kyber (ML-KEM, FIPS 203)",
                QuantumVulnerabilityLevel.SAFE,
                "NIST-standardised post-quantum KEM (FIPS 203, 2024); "
                "quantum-resistant by design.",
            ),
            (
                "CRYSTALS-Dilithium",
                "CRYSTALS-Dilithium (ML-DSA, FIPS 204)",
                QuantumVulnerabilityLevel.SAFE,
                "NIST-standardised post-quantum signature scheme (FIPS 204, 2024); "
                "quantum-resistant by design.",
            ),
            (
                "SPHINCS+",
                "SPHINCS+ (SLH-DSA, FIPS 205)",
                QuantumVulnerabilityLevel.SAFE,
                "NIST-standardised stateless hash-based signature scheme "
                "(FIPS 205, 2024); quantum-resistant by design.",
            ),
            (
                "FALCON",
                "FALCON (FN-DSA)",
                QuantumVulnerabilityLevel.SAFE,
                "NIST-selected post-quantum signature scheme; "
                "quantum-resistant by design.",
            ),
        ]

        for algorithm_id, display_name, level, rationale in _defaults:
            registry.register(
                QuantumAlgorithmProfile(
                    algorithm_id=algorithm_id,
                    display_name=display_name,
                    vulnerability_level=level,
                    rationale=rationale,
                )
            )

        return registry


# ---------------------------------------------------------------------------
# Data asset
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DataAsset:
    """
    Immutable descriptor of a data asset to be evaluated for HNDL risk.

    Fields
    ------
    asset_id            : Unique identifier for this data asset.
    description         : Human-readable description.
    algorithm_id        : Cryptographic algorithm used to protect this asset.
                          Must match an entry in QuantumProfileRegistry.
    confidentiality_until: UTC datetime until which the asset must remain
                           confidential.  If the asset must remain secret
                           beyond the CRQC horizon, HNDL risk is present.
    created_at          : UTC datetime when the asset was created / first
                          encrypted.  Used to compute asset age for
                          long-lived data classification.
    data_classification : Optional label (e.g. "PII", "PHI", "SECRET").
    """

    asset_id: str
    description: str
    algorithm_id: str
    confidentiality_until: datetime
    created_at: datetime
    data_classification: Optional[str] = None

    def __post_init__(self) -> None:
        if self.confidentiality_until.tzinfo is None:
            raise ValueError(
                f"DataAsset '{self.asset_id}': confidentiality_until must be "
                "timezone-aware"
            )
        if self.created_at.tzinfo is None:
            raise ValueError(
                f"DataAsset '{self.asset_id}': created_at must be timezone-aware"
            )
        if self.confidentiality_until <= self.created_at:
            raise ValueError(
                f"DataAsset '{self.asset_id}': confidentiality_until must be "
                "after created_at"
            )


# ---------------------------------------------------------------------------
# HNDL risk result (per asset)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class HNDLRiskResult:
    """
    Immutable result of evaluating one DataAsset for HNDL risk.

    Fields
    ------
    asset_id            : DataAsset identifier.
    algorithm_id        : Algorithm used by this asset.
    vulnerability_level : QuantumVulnerabilityLevel of the algorithm (or
                          UNKNOWN if algorithm is not registered).
    long_lived          : True if the asset's confidentiality_until exceeds
                          the CRQC horizon datetime.
    hndl_exposed        : True if BOTH quantum_vulnerable AND long_lived.
    risk_summary        : Human-readable summary of the risk determination.
    evaluated_at        : UTC timestamp of this evaluation (temporal validity).
    crqc_horizon        : UTC datetime used as the CRQC availability horizon.
    failure_reason      : Non-None when evaluation could not be completed
                          (e.g. algorithm not registered).
    """

    asset_id: str
    algorithm_id: str
    vulnerability_level: QuantumVulnerabilityLevel
    long_lived: bool
    hndl_exposed: bool
    risk_summary: str
    evaluated_at: datetime
    crqc_horizon: datetime
    failure_reason: Optional[str]

    @property
    def succeeded(self) -> bool:
        """True if the evaluation completed without a failure state."""
        return self.failure_reason is None


# ---------------------------------------------------------------------------
# Aggregate enforcement report
# ---------------------------------------------------------------------------

@dataclass
class HNDLEnforcementReport:
    """
    Aggregate report produced by HNDLRiskScanner.scan().

    Fields
    ------
    scan_id         : Unique identifier for this scan run.
    scanned_at      : UTC timestamp when the scan was executed.
    crqc_horizon    : UTC datetime used as the CRQC availability horizon
                      for all assets in this scan.
    total_assets    : Number of DataAssets submitted.
    exposed_count   : Number of assets classified as HNDL-exposed.
    long_lived_count: Number of assets with long-lived data flag.
    vulnerable_count: Number of assets with quantum-vulnerable algorithms.
    failure_count   : Number of assets that could not be evaluated.
    results         : Per-asset HNDLRiskResult list (same order as input).
    """

    scan_id: str
    scanned_at: datetime
    crqc_horizon: datetime
    total_assets: int
    exposed_count: int
    long_lived_count: int
    vulnerable_count: int
    failure_count: int
    results: list[HNDLRiskResult] = field(default_factory=list)

    @property
    def all_succeeded(self) -> bool:
        """True if every asset was evaluated without failure."""
        return self.failure_count == 0

    def exposed_assets(self) -> list[HNDLRiskResult]:
        """Return only results classified as HNDL-exposed."""
        return [r for r in self.results if r.hndl_exposed]

    def failed_assets(self) -> list[HNDLRiskResult]:
        """Return only results that encountered a failure state."""
        return [r for r in self.results if not r.succeeded]


# ---------------------------------------------------------------------------
# Scanner error
# ---------------------------------------------------------------------------

class HNDLScanError(Exception):
    """Raised when the scanner encounters an unrecoverable configuration error."""


# ---------------------------------------------------------------------------
# HNDL risk scanner
# ---------------------------------------------------------------------------

class HNDLRiskScanner:
    """
    Evaluates DataAssets for harvest-now-decrypt-later (HNDL) risk.

    An asset is classified as HNDL-exposed when BOTH conditions hold:
      1. Its algorithm is quantum-vulnerable (VULNERABLE or CRITICAL).
      2. Its confidentiality_until extends past the CRQC horizon.

    Usage::

        registry = QuantumProfileRegistry.with_defaults(crqc_horizon_year=2035)
        scanner = HNDLRiskScanner(
            profile_registry=registry,
            crqc_horizon_year=2035,
        )
        report = scanner.scan(assets, now=datetime.now(timezone.utc))
    """

    def __init__(
        self,
        profile_registry: QuantumProfileRegistry,
        crqc_horizon_year: int = DEFAULT_CRQC_HORIZON_YEAR,
        scan_id: Optional[str] = None,
    ) -> None:
        """
        Args:
            profile_registry: QuantumProfileRegistry mapping algorithm_id →
                               QuantumAlgorithmProfile.
            crqc_horizon_year: Estimated year of CRQC availability.  Defines
                               the long-lived data threshold.  Defaults to
                               DEFAULT_CRQC_HORIZON_YEAR (2035).
            scan_id:           Optional stable identifier for this scanner
                               instance; appears in every report it produces.
                               Defaults to a UTC-derived string.
        """
        if crqc_horizon_year < 2024:
            raise HNDLScanError(
                f"HNDLRiskScanner: crqc_horizon_year must be >= 2024, "
                f"got {crqc_horizon_year}"
            )
        self._registry = profile_registry
        self._crqc_horizon_year = crqc_horizon_year
        self._scan_id = scan_id or f"hndl-scan-{crqc_horizon_year}"

    @property
    def crqc_horizon(self) -> datetime:
        """UTC datetime representing the start of the CRQC availability year."""
        return datetime(self._crqc_horizon_year, 1, 1, tzinfo=timezone.utc)

    def scan(
        self,
        assets: list[DataAsset],
        *,
        now: Optional[datetime] = None,
    ) -> HNDLEnforcementReport:
        """
        Scan a list of DataAssets and return an HNDLEnforcementReport.

        Args:
            assets: DataAsset records to evaluate.
            now:    UTC datetime to use as the scan timestamp.  Provided
                    explicitly in tests for deterministic replay.

        Returns:
            HNDLEnforcementReport with per-asset results and aggregate counts.

        Raises:
            HNDLScanError: if ``now`` is not timezone-aware.
        """
        if now is None:
            now = datetime.now(timezone.utc)

        if now.tzinfo is None:
            raise HNDLScanError(
                "HNDLRiskScanner.scan: 'now' must be a timezone-aware datetime"
            )

        crqc_horizon = self.crqc_horizon
        results: list[HNDLRiskResult] = []

        for asset in assets:
            result = self._evaluate_asset(asset, now=now, crqc_horizon=crqc_horizon)
            results.append(result)

        exposed_count = sum(1 for r in results if r.hndl_exposed)
        long_lived_count = sum(1 for r in results if r.long_lived)
        vulnerable_count = sum(
            1 for r in results
            if r.vulnerability_level in (
                QuantumVulnerabilityLevel.VULNERABLE,
                QuantumVulnerabilityLevel.CRITICAL,
            )
        )
        failure_count = sum(1 for r in results if not r.succeeded)

        return HNDLEnforcementReport(
            scan_id=self._scan_id,
            scanned_at=now,
            crqc_horizon=crqc_horizon,
            total_assets=len(assets),
            exposed_count=exposed_count,
            long_lived_count=long_lived_count,
            vulnerable_count=vulnerable_count,
            failure_count=failure_count,
            results=results,
        )

    def _evaluate_asset(
        self,
        asset: DataAsset,
        *,
        now: datetime,
        crqc_horizon: datetime,
    ) -> HNDLRiskResult:
        """
        Evaluate a single DataAsset for HNDL risk.

        Failure states:
        - Algorithm not registered in the profile registry.
        - Algorithm has UNKNOWN vulnerability level.
        Both produce failure_reason set and hndl_exposed=False (conservative:
        unknown algorithms cannot be cleared; downstream must not infer safety).
        """
        profile = self._registry.get(asset.algorithm_id)

        if profile is None:
            return HNDLRiskResult(
                asset_id=asset.asset_id,
                algorithm_id=asset.algorithm_id,
                vulnerability_level=QuantumVulnerabilityLevel.UNKNOWN,
                long_lived=asset.confidentiality_until > crqc_horizon,
                hndl_exposed=False,
                risk_summary=(
                    f"FAILURE: algorithm_id '{asset.algorithm_id}' is not "
                    "registered in the QuantumProfileRegistry; "
                    "HNDL exposure cannot be determined"
                ),
                evaluated_at=now,
                crqc_horizon=crqc_horizon,
                failure_reason=(
                    f"algorithm_id '{asset.algorithm_id}' not registered; "
                    "register an explicit QuantumAlgorithmProfile before scanning"
                ),
            )

        if profile.vulnerability_level == QuantumVulnerabilityLevel.UNKNOWN:
            return HNDLRiskResult(
                asset_id=asset.asset_id,
                algorithm_id=asset.algorithm_id,
                vulnerability_level=QuantumVulnerabilityLevel.UNKNOWN,
                long_lived=asset.confidentiality_until > crqc_horizon,
                hndl_exposed=False,
                risk_summary=(
                    f"FAILURE: algorithm '{asset.algorithm_id}' has UNKNOWN "
                    "vulnerability level; HNDL exposure cannot be determined"
                ),
                evaluated_at=now,
                crqc_horizon=crqc_horizon,
                failure_reason=(
                    f"algorithm '{asset.algorithm_id}' has UNKNOWN vulnerability; "
                    "an explicit QuantumVulnerabilityLevel must be assigned"
                ),
            )

        long_lived: bool = asset.confidentiality_until > crqc_horizon
        hndl_exposed: bool = profile.quantum_vulnerable and long_lived

        if hndl_exposed:
            risk_summary = (
                f"HNDL-EXPOSED: asset '{asset.asset_id}' is encrypted with "
                f"quantum-vulnerable algorithm '{asset.algorithm_id}' "
                f"({profile.vulnerability_level.value}) and must remain "
                f"confidential until {asset.confidentiality_until.isoformat()}, "
                f"which extends past the CRQC horizon "
                f"({crqc_horizon.isoformat()}). "
                "Adversaries may harvest ciphertext today for future decryption."
            )
        elif profile.quantum_vulnerable and not long_lived:
            risk_summary = (
                f"QUANTUM-VULNERABLE (low HNDL risk): algorithm "
                f"'{asset.algorithm_id}' is quantum-vulnerable "
                f"({profile.vulnerability_level.value}) but confidentiality "
                f"expires {asset.confidentiality_until.isoformat()}, before "
                f"the CRQC horizon ({crqc_horizon.isoformat()}). "
                "Migrate algorithm before confidentiality window extends."
            )
        elif long_lived and not profile.quantum_vulnerable:
            risk_summary = (
                f"LONG-LIVED (safe algorithm): asset '{asset.asset_id}' "
                f"requires confidentiality until "
                f"{asset.confidentiality_until.isoformat()} (post-CRQC) "
                f"but algorithm '{asset.algorithm_id}' is quantum-resistant "
                f"({profile.vulnerability_level.value}). No HNDL risk."
            )
        else:
            risk_summary = (
                f"SAFE: algorithm '{asset.algorithm_id}' is quantum-resistant "
                f"({profile.vulnerability_level.value}) and asset confidentiality "
                f"expires {asset.confidentiality_until.isoformat()} (pre-CRQC). "
                "No HNDL risk."
            )

        return HNDLRiskResult(
            asset_id=asset.asset_id,
            algorithm_id=asset.algorithm_id,
            vulnerability_level=profile.vulnerability_level,
            long_lived=long_lived,
            hndl_exposed=hndl_exposed,
            risk_summary=risk_summary,
            evaluated_at=now,
            crqc_horizon=crqc_horizon,
            failure_reason=None,
        )
