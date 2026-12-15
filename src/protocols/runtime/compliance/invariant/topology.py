"""
OBEXGATE Topology — WQ-UNI-288.

Region/Jurisdiction/Cryptographic Topology data model and enums.
Used by the Pillar 5 admission gate for pre-execution topology enforcement.

Governed artifact — do not modify without architectural review.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class CryptographicPhase(str, Enum):
    """
    Phase of cryptographic readiness for a given region/jurisdiction.
    Maps to algorithm lifecycle phases from runtime/secrets_management/crypto_timeline.py.
    """
    ACTIVE = "active"          # PQC migration complete, all algorithms active
    MIGRATION = "migration"    # PQC migration in progress, legacy + PQC hybrid
    RESTRICTED = "restricted"  # Legacy only; PQC not yet approved
    UNAVAILABLE = "unavailable" # No approved algorithms for this jurisdiction


class RegionClassification(str, Enum):
    """
    Broad region category used to determine applicable constraints.
    """
    EU = "eu"                 # European Union (including UK post-Brexit treated as EU-equivalent)
    US = "us"                # United States (NIST FIPS 140-3 jurisdiction)
    DE = "de"                # Germany (BSI technical guidelines)
    CN = "cn"                # China (CNNI requirements)
    APAC = "apac"            # Australia, Japan, South Korea, Singapore
    OTHER = "other"          # Catch-all for unclassified regions


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class JurisdictionTopology:
    """
    The cryptographic topology constraints for a specific jurisdiction.
    Produced by TopologyRegistry.resolve() for a (region_code, jurisdiction_tag) pair.
    """
    region_code: str                         # ISO 3166-1 alpha-2
    jurisdiction_tag: str                   # e.g., "BSI", "NIST", "CNNI"
    region_classification: RegionClassification
    cryptographic_phase: CryptographicPhase
    pqc_deadline: str | None                # ISO8601 date; None if already active or N/A
    required_algorithm_ids: tuple[str, ...]  # algorithms that must be ACTIVE
    forbidden_algorithm_ids: tuple[str, ...]  # algorithms explicitly forbidden
    max_key_length_legacy: int              # e.g., 2048 for RSA in restricted jurisdictions
    pqc_kem_required: bool                  # True if ML-KEM-768 or equivalent is required
    pqc_kem_min_version: str | None         # Min required oqs-provider version, if applicable


@dataclass(frozen=True)
class ExecutionTopology:
    """
    The declared topology context for a single execution admission check.
    Carried in ConditionContext.topology (new field added by WQ-UNI-288).
    """
    region_code: str                          # ISO 3166-1 alpha-2
    jurisdiction_tag: str                     # e.g., "BSI", "NIST"
    topology_version: str                      # e.g., "BSI-TR-02102-1-2024"
    resolved_jurisdiction: JurisdictionTopology  # resolved from registry
    supplied_by: str                          # "evf" | "prism"
    declared_at: str                           # ISO8601
    algorithm_ids_in_use: tuple[str, ...] | None = None  # actor-supplied; mirrors EVF-CRYPT-007
    key_length_in_use: int | None = None  # actor-supplied; mirrors EVF-CRYPT-006