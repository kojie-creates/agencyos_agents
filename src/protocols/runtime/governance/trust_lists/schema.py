"""
WQ-UNI-2956 -- Trust list schema.

Closed taxonomies for ServiceType and ServiceStatus per ETSI TS 119 612.
Extending either enum requires a new WQ ticket; LOTL consumers assume
membership tests against the frozen set below.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Tuple


class ServiceType(str, Enum):
    """Closed ETSI TS 119 612 service-type taxonomy."""

    QTST = "Svctype/TSA/QTST"            # qualified timestamp (WQ-UNI-2955 consumer)
    QES_CA = "Svctype/CA/QC"             # qualified cert authority (future QES chain)
    QESEAL = "Svctype/Seal/QESeal"       # qualified electronic seal


class ServiceStatus(str, Enum):
    """Closed ETSI TS 119 612 service-status taxonomy."""

    GRANTED = "granted"
    WITHDRAWN = "withdrawn"
    SUPERVISION = "undersupervision"
    RECOGNISEDATNATIONALLEVEL = "recognisedatnationallevel"


class LOTLFetchError(RuntimeError):
    """Raised when LOTL or a member-state TL cannot be retrieved."""


class TrustListSignatureError(RuntimeError):
    """Raised when an XML-DSig signature over LOTL / TL fails verification."""


@dataclass(frozen=True)
class TrustAnchor:
    """
    One qualified-service entry from a national Trusted List.

    service_identifier is the x509 Subject Key Identifier (SKI) hex where
    available; subject_dn is always populated to disambiguate SKI collisions
    (rare, but possible with re-keyed intermediates).
    """

    country_code: str
    operator_name: str
    service_type: ServiceType
    service_identifier: str
    subject_dn: str
    valid_from: str
    valid_to: Optional[str]
    status: ServiceStatus
    tl_source_url: str

    def matches_certificate(self, cert_ski_hex: str, cert_subject_dn: str) -> bool:
        """True iff this anchor names the supplied x509 certificate."""
        ski_match = bool(cert_ski_hex) and (
            self.service_identifier.lower() == cert_ski_hex.lower()
        )
        dn_match = bool(cert_subject_dn) and (self.subject_dn == cert_subject_dn)
        return ski_match or dn_match


@dataclass(frozen=True)
class TrustList:
    """A parsed LOTL or member-state TL snapshot."""

    source_url: str
    anchors: Tuple[TrustAnchor, ...]
    last_fetch: str
    signature_verified: bool
    tl_sequence_number: int
    scheme_territory: Optional[str]  # None for LOTL; country code for member-state TL


# ---------------------------------------------------------------------------
# Events (emitted by fetcher / lookup; never mutate operator state)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TrustAnchorAddedEvent:
    country_code: str
    operator_name: str
    service_type: ServiceType
    service_identifier: str


@dataclass(frozen=True)
class TrustAnchorWithdrawnEvent:
    country_code: str
    operator_name: str
    service_identifier: str
    effective_at: str


@dataclass(frozen=True)
class LOTLSignatureFailureEvent:
    source_url: str
    reason: str


@dataclass(frozen=True)
class LOTLStaleEvent:
    source_url: str
    last_fetch: str
    age_seconds: float
