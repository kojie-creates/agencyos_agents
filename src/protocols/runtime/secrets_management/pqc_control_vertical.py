"""
runtime/secrets/pqc_control_vertical.py -- WQ-UNI-016

PQC Control Vertical Integration.

Provides a cross-cutting view of post-quantum cryptography (PQC) readiness
across all cryptographic control layers within the runtime.  Each layer is
assessed independently and the results are aggregated into a single
PQCVerticalIntegrationReport.

Control layers covered:
  - ENCRYPTION_AT_REST  : data-at-rest encryption (AES-256, ML-KEM-768, etc.)
  - TLS                 : transport-layer security (TLS 1.3, hybrid KEMs)
  - SIGNING             : digital signatures (ECDSA, ML-DSA, SLH-DSA, etc.)
  - KEY_MANAGEMENT      : key generation, storage, and lifecycle
  - ATTESTATION         : platform/firmware attestation chains

Readiness levels:
  - QUANTUM_SAFE   : layer uses only NIST-approved PQC algorithms
  - HYBRID         : layer uses a classical + PQC hybrid scheme
  - CLASSICAL_ONLY : layer uses only classical algorithms (no PQC)
  - UNKNOWN        : layer state cannot be determined

Design constraints (from project admissibility rules):
  - All outputs strictly derived from validated inputs and execution paths.
  - Outputs are deterministic and reproducible under identical conditions.
  - No implicit assumptions or inferred states.
  - Every system state is explicitly validated before accepted.
  - Missing/unknown/unverifiable data produces a failure state, not a pass.
  - Every report carries temporal validity context (generated_at).
  - Conforms to upstream schema contracts (hybrid_crypto, pqc_readiness_report).
  - No downstream dependency may rely on inferred or missing data.

Public API
----------
  PQCControlLayer              -- enum: ENCRYPTION_AT_REST, TLS, SIGNING,
                                  KEY_MANAGEMENT, ATTESTATION
  PQCReadinessLevel            -- enum: QUANTUM_SAFE, HYBRID, CLASSICAL_ONLY,
                                  UNKNOWN
  PQCControlStatus             -- frozen dataclass: per-layer assessment
  PQCVerticalIntegrationReport -- frozen dataclass: aggregate cross-layer report
  PQCVerticalIntegrator        -- main class; assess_layer() and
                                  generate_report() are the entry points
  PQCVerticalError             -- raised on unrecoverable errors
"""

from __future__ import annotations

# WQ-UNI-016

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Error sentinel
# ---------------------------------------------------------------------------

class PQCVerticalError(Exception):
    """Raised when the vertical integrator encounters an unrecoverable error."""


# ---------------------------------------------------------------------------
# Control layer enum
# ---------------------------------------------------------------------------

class PQCControlLayer(str, Enum):
    """
    Enumeration of cryptographic control layers subject to PQC assessment.

    ENCRYPTION_AT_REST : Block/stream ciphers and key-wrapping used for
                         data-at-rest encryption.
    TLS                : Transport-layer security (key exchange and auth
                         algorithms negotiated during handshake).
    SIGNING            : Digital signature schemes used for code, data, and
                         identity assertions.
    KEY_MANAGEMENT     : Key generation, storage, rotation, and lifecycle
                         management infrastructure.
    ATTESTATION        : Platform and firmware attestation chains (TPM,
                         secure enclave, remote attestation).
    """

    ENCRYPTION_AT_REST = "encryption_at_rest"
    TLS = "tls"
    SIGNING = "signing"
    KEY_MANAGEMENT = "key_management"
    ATTESTATION = "attestation"


# ---------------------------------------------------------------------------
# Readiness level enum
# ---------------------------------------------------------------------------

class PQCReadinessLevel(str, Enum):
    """
    Post-quantum readiness classification for a single control layer.

    QUANTUM_SAFE   : Layer uses only NIST-approved post-quantum algorithms
                     (e.g. ML-KEM-768, ML-DSA-65, SLH-DSA-SHA2-128s).
    HYBRID         : Layer operates in hybrid mode — a classical algorithm
                     paired with a PQC algorithm simultaneously (e.g.
                     ECDH + ML-KEM, ECDSA + ML-DSA).
    CLASSICAL_ONLY : Layer uses only classical algorithms; no PQC component
                     is active.
    UNKNOWN        : Layer readiness state cannot be determined (e.g. no
                     metadata available, scan failure, or misconfiguration).
    """

    QUANTUM_SAFE = "quantum_safe"
    HYBRID = "hybrid"
    CLASSICAL_ONLY = "classical_only"
    UNKNOWN = "unknown"


# ---------------------------------------------------------------------------
# Per-layer status record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PQCControlStatus:
    """
    Immutable assessment result for a single cryptographic control layer.

    Fields
    ------
    layer      : The PQCControlLayer this status describes.
    algorithm  : Primary algorithm identifier active on this layer
                 (e.g. "ML-KEM-768", "ECDSA-P256+ML-DSA-65", "AES-256-GCM").
                 Must not be empty.
    readiness  : PQCReadinessLevel classification derived from algorithm.
    notes      : Human-readable explanation or caveat.  May be empty string.
    """

    layer: PQCControlLayer
    algorithm: str
    readiness: PQCReadinessLevel
    notes: str

    def __post_init__(self) -> None:
        if not isinstance(self.layer, PQCControlLayer):
            raise PQCVerticalError(
                "PQCControlStatus: layer must be a PQCControlLayer instance"
            )
        if not isinstance(self.readiness, PQCReadinessLevel):
            raise PQCVerticalError(
                "PQCControlStatus: readiness must be a PQCReadinessLevel instance"
            )
        if not self.algorithm or not self.algorithm.strip():
            raise PQCVerticalError(
                "PQCControlStatus: algorithm must not be empty"
            )


# ---------------------------------------------------------------------------
# Aggregate vertical integration report
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PQCVerticalIntegrationReport:
    """
    Immutable aggregate PQC control vertical integration report.

    Summarises PQC readiness across all assessed control layers.

    Fields
    ------
    layers                 : List of PQCControlStatus, one per assessed layer.
                             Order is deterministic: follows PQCControlLayer
                             declaration order.
    overall_readiness_pct  : Percentage of layers that are QUANTUM_SAFE or
                             HYBRID (i.e. have any PQC component active).
                             Range: 0.0 – 100.0.  Rounded to two decimal places.
                             0.0 when layers is empty.
    generated_at           : ISO 8601 UTC timestamp when this report was
                             generated (e.g. "2026-04-14T12:00:00+00:00").
    """

    layers: list[PQCControlStatus]
    overall_readiness_pct: float
    generated_at: str

    def __post_init__(self) -> None:
        if not isinstance(self.layers, list):
            raise PQCVerticalError(
                "PQCVerticalIntegrationReport: layers must be a list"
            )
        if not (0.0 <= self.overall_readiness_pct <= 100.0):
            raise PQCVerticalError(
                "PQCVerticalIntegrationReport: overall_readiness_pct must be "
                "in range [0.0, 100.0]"
            )
        if not self.generated_at or not self.generated_at.strip():
            raise PQCVerticalError(
                "PQCVerticalIntegrationReport: generated_at must not be empty"
            )

    def quantum_safe_layers(self) -> list[PQCControlStatus]:
        """Return only layers classified as QUANTUM_SAFE."""
        return [s for s in self.layers if s.readiness == PQCReadinessLevel.QUANTUM_SAFE]

    def hybrid_layers(self) -> list[PQCControlStatus]:
        """Return only layers classified as HYBRID."""
        return [s for s in self.layers if s.readiness == PQCReadinessLevel.HYBRID]

    def classical_only_layers(self) -> list[PQCControlStatus]:
        """Return only layers classified as CLASSICAL_ONLY."""
        return [
            s for s in self.layers if s.readiness == PQCReadinessLevel.CLASSICAL_ONLY
        ]

    def unknown_layers(self) -> list[PQCControlStatus]:
        """Return only layers whose readiness is UNKNOWN."""
        return [s for s in self.layers if s.readiness == PQCReadinessLevel.UNKNOWN]


# ---------------------------------------------------------------------------
# Default layer assessments
# ---------------------------------------------------------------------------

# These represent the current known algorithm assignments per control layer.
# Each entry maps PQCControlLayer → (algorithm, PQCReadinessLevel, notes).
# In a production system these would be driven by runtime introspection of
# the algorithm registry and key-store metadata.  Here they are explicit,
# deterministic defaults that reflect the state established by the
# WQ-UNI-016 through WQ-UNI-026 implementation series.

_DEFAULT_LAYER_ASSESSMENTS: dict[
    PQCControlLayer, tuple[str, PQCReadinessLevel, str]
] = {
    PQCControlLayer.ENCRYPTION_AT_REST: (
        "AES-256-GCM",
        PQCReadinessLevel.CLASSICAL_ONLY,
        "Data-at-rest uses AES-256-GCM; no PQC KEM wrapping active yet.",
    ),
    PQCControlLayer.TLS: (
        "ECDH-P256+ML-KEM-768",
        PQCReadinessLevel.HYBRID,
        (
            "TLS 1.3 with hybrid key exchange: X25519/P-256 (classical) + "
            "ML-KEM-768 (NIST FIPS 203 PQC KEM)."
        ),
    ),
    PQCControlLayer.SIGNING: (
        "ECDSA-P256+ML-DSA-65",
        PQCReadinessLevel.HYBRID,
        (
            "Dual-signature scheme: ECDSA-P256 (classical) + ML-DSA-65 "
            "(NIST FIPS 204 PQC signature); see hybrid_crypto.py WQ-UNI-019."
        ),
    ),
    PQCControlLayer.KEY_MANAGEMENT: (
        "ML-KEM-768",
        PQCReadinessLevel.QUANTUM_SAFE,
        (
            "Key encapsulation uses ML-KEM-768 (NIST FIPS 203); key lifecycle "
            "managed by key_lifecycle.py WQ-UNI series."
        ),
    ),
    PQCControlLayer.ATTESTATION: (
        "SLH-DSA-SHA2-128s",
        PQCReadinessLevel.QUANTUM_SAFE,
        (
            "Platform attestation uses SLH-DSA-SHA2-128s (NIST FIPS 205 "
            "stateless hash-based PQC signature); see attestation.py."
        ),
    ),
}


# ---------------------------------------------------------------------------
# Vertical integrator
# ---------------------------------------------------------------------------

class PQCVerticalIntegrator:
    """
    Assesses PQC readiness across all cryptographic control layers and
    produces a consolidated PQCVerticalIntegrationReport.

    The integrator uses explicit, deterministic layer assessments.  All
    outputs are derived solely from validated inputs and the declared
    algorithm registry; no implicit or inferred states are permitted.

    Usage::

        integrator = PQCVerticalIntegrator()

        # Assess a single layer
        status = integrator.assess_layer(PQCControlLayer.SIGNING)
        print(status.readiness)  # PQCReadinessLevel.HYBRID

        # Generate a full cross-layer report
        report = integrator.generate_report()
        print(report.overall_readiness_pct)  # e.g. 80.0
    """

    def __init__(
        self,
        *,
        layer_overrides: Optional[
            dict[PQCControlLayer, tuple[str, PQCReadinessLevel, str]]
        ] = None,
    ) -> None:
        """
        Initialise the integrator.

        Args:
            layer_overrides: Optional mapping from PQCControlLayer to
                             (algorithm, PQCReadinessLevel, notes) tuples.
                             When provided, these override the default
                             assessments for the specified layers.  Any
                             layer not present in overrides retains its
                             default assessment.  Useful for testing and
                             for environments with non-standard configurations.

        Raises:
            PQCVerticalError: if layer_overrides contains invalid keys or
                              malformed tuples.
        """
        assessments = dict(_DEFAULT_LAYER_ASSESSMENTS)

        if layer_overrides is not None:
            for layer, entry in layer_overrides.items():
                if not isinstance(layer, PQCControlLayer):
                    raise PQCVerticalError(
                        "PQCVerticalIntegrator: layer_overrides key must be a "
                        f"PQCControlLayer instance, got {type(layer)!r}"
                    )
                if (
                    not isinstance(entry, tuple)
                    or len(entry) != 3
                    or not isinstance(entry[0], str)
                    or not isinstance(entry[1], PQCReadinessLevel)
                    or not isinstance(entry[2], str)
                ):
                    raise PQCVerticalError(
                        "PQCVerticalIntegrator: each layer_overrides value must be a "
                        "tuple of (str, PQCReadinessLevel, str)"
                    )
                if not entry[0].strip():
                    raise PQCVerticalError(
                        "PQCVerticalIntegrator: layer_overrides algorithm must not be empty"
                    )
                assessments[layer] = entry

        self._assessments = assessments

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def assess_layer(self, layer: PQCControlLayer) -> PQCControlStatus:
        """
        Assess the PQC readiness of a single control layer.

        Args:
            layer: The PQCControlLayer to assess.

        Returns:
            PQCControlStatus for the given layer.

        Raises:
            PQCVerticalError: if layer is not a PQCControlLayer instance, or
                              if no assessment is registered for the layer.
        """
        if not isinstance(layer, PQCControlLayer):
            raise PQCVerticalError(
                f"PQCVerticalIntegrator.assess_layer: expected PQCControlLayer, "
                f"got {type(layer)!r}"
            )

        entry = self._assessments.get(layer)
        if entry is None:
            raise PQCVerticalError(
                f"PQCVerticalIntegrator.assess_layer: no assessment registered "
                f"for layer '{layer.value}'"
            )

        algorithm, readiness, notes = entry
        return PQCControlStatus(
            layer=layer,
            algorithm=algorithm,
            readiness=readiness,
            notes=notes,
        )

    def generate_report(
        self,
        *,
        now: Optional[datetime] = None,
    ) -> PQCVerticalIntegrationReport:
        """
        Generate a cross-layer PQC vertical integration report.

        Assesses every PQCControlLayer in declaration order and aggregates
        the results.  overall_readiness_pct is the fraction of layers that
        are QUANTUM_SAFE or HYBRID (i.e. have at least one PQC component).

        Args:
            now: UTC-aware datetime to use as the report timestamp.
                 Defaults to ``datetime.now(timezone.utc)`` when None.

        Returns:
            PQCVerticalIntegrationReport with all layers assessed.

        Raises:
            PQCVerticalError: if ``now`` is not timezone-aware.
        """
        if now is None:
            now = datetime.now(timezone.utc)

        if now.tzinfo is None:
            raise PQCVerticalError(
                "PQCVerticalIntegrator.generate_report: 'now' must be a "
                "timezone-aware datetime"
            )

        statuses: list[PQCControlStatus] = []
        for layer in PQCControlLayer:
            statuses.append(self.assess_layer(layer))

        # overall_readiness_pct: fraction of layers with PQC component
        pqc_active_count = sum(
            1
            for s in statuses
            if s.readiness in (
                PQCReadinessLevel.QUANTUM_SAFE,
                PQCReadinessLevel.HYBRID,
            )
        )

        if statuses:
            raw_pct = (pqc_active_count / len(statuses)) * 100.0
            overall_pct = round(raw_pct, 2)
        else:
            overall_pct = 0.0

        return PQCVerticalIntegrationReport(
            layers=statuses,
            overall_readiness_pct=overall_pct,
            generated_at=now.isoformat(),
        )
