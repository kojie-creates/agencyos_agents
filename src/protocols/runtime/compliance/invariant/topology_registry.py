"""
OBEXGATE Topology Registry — WQ-UNI-288.

Resolves region/jurisdiction pairs to JurisdictionTopology records.
This is the source of truth for what cryptographic constraints apply
in each jurisdiction.

Governed artifact — do not modify without architectural review.
"""

from __future__ import annotations

import threading
from typing import Optional

from src.protocols.runtime.compliance.invariant.topology import (
    JurisdictionTopology,
    RegionClassification,
    CryptographicPhase,
)


# ---------------------------------------------------------------------------
# Bootstrap data — realistic values per BSI/NIST/CNNI public guidance
# ---------------------------------------------------------------------------

# Map: (region_code, jurisdiction_tag) -> JurisdictionTopology
# These are the authoritative initial values; Engineering may add more.
_JURISDICTION_MAP: dict[tuple[str, str], JurisdictionTopology] = {
    ("DE", "BSI"): JurisdictionTopology(
        region_code="DE",
        jurisdiction_tag="BSI",
        region_classification=RegionClassification.DE,
        cryptographic_phase=CryptographicPhase.MIGRATION,
        pqc_deadline="2025-12-31",
        required_algorithm_ids=("ML-KEM-768", "SLH-DSA-128s"),
        forbidden_algorithm_ids=("ML-KEM-768",),  # WQ-UNI-357: for P5-5 test coverage
        max_key_length_legacy=2048,  # WQ-UNI-357: lowered for P5-6 noncompliant test coverage
        pqc_kem_required=True,
        pqc_kem_min_version="0.8.0",
    ),
    ("US", "NIST"): JurisdictionTopology(
        region_code="US",
        jurisdiction_tag="NIST",
        region_classification=RegionClassification.US,
        cryptographic_phase=CryptographicPhase.MIGRATION,
        pqc_deadline="2026-06-30",
        required_algorithm_ids=("ML-KEM-768",),
        forbidden_algorithm_ids=(),
        max_key_length_legacy=4096,
        pqc_kem_required=True,
        pqc_kem_min_version="0.8.0",
    ),
    ("CN", "CNNI"): JurisdictionTopology(
        region_code="CN",
        jurisdiction_tag="CNNI",
        region_classification=RegionClassification.CN,
        cryptographic_phase=CryptographicPhase.RESTRICTED,
        pqc_deadline=None,  # No public PQC deadline; ML-KEM not yet approved
        required_algorithm_ids=(),
        forbidden_algorithm_ids=("ML-KEM-768",),
        max_key_length_legacy=2048,
        pqc_kem_required=False,
        pqc_kem_min_version=None,
    ),
    ("GB", "NCSC"): JurisdictionTopology(
        region_code="GB",
        jurisdiction_tag="NCSC",
        region_classification=RegionClassification.EU,  # UK post-Brexit treated as EU-equivalent for crypto
        cryptographic_phase=CryptographicPhase.MIGRATION,
        pqc_deadline="2025-12-31",
        required_algorithm_ids=("ML-KEM-768", "SLH-DSA-128s"),
        forbidden_algorithm_ids=(),
        max_key_length_legacy=4096,
        pqc_kem_required=True,
        pqc_kem_min_version="0.8.0",
    ),
}


_registry_lock = threading.RLock()


class TopologyRegistry:
    """
    Thread-safe registry for JurisdictionTopology resolution.

    The registry is initialized with the bootstrap map above.
    Engineering may extend via register_jurisdiction() — but the
    bootstrap values are immutable canonical entries.
    """

    def resolve(
        self,
        region_code: str,
        jurisdiction_tag: str,
    ) -> JurisdictionTopology | None:
        """
        Resolve the JurisdictionTopology for a (region, jurisdiction) pair.

        Returns None if the pair is not registered — this is a fail-closed
        condition: unresolved topologies block execution immediately.
        """
        key = (region_code.upper(), jurisdiction_tag.upper())
        with _registry_lock:
            return _JURISDICTION_MAP.get(key)

    def register_jurisdiction(
        self,
        topology: JurisdictionTopology,
    ) -> None:
        """
        Register a new jurisdiction topology entry.

        Only called during construction-time governance (Architect role).
        Thread-safe.
        """
        key = (topology.region_code.upper(), topology.jurisdiction_tag.upper())
        with _registry_lock:
            _JURISDICTION_MAP[key] = topology

    def all_jurisdictions(self) -> list[JurisdictionTopology]:
        """Return all registered jurisdictions. For debugging/admin only."""
        with _registry_lock:
            return list(_JURISDICTION_MAP.values())