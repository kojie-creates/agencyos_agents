"""
WQ-UNI-2956 -- EU List of Trusted Lists (LOTL) integration.

Public surface (re-exports):
  - TrustAnchor, TrustList
  - ServiceType, ServiceStatus
  - TrustListLookup, TrustListStore
  - DiskCacheStore, InMemoryStore
  - LOTLFetcher
  - LOTLFetchError, TrustListSignatureError
  - TrustAnchorAddedEvent, TrustAnchorWithdrawnEvent,
    LOTLSignatureFailureEvent, LOTLStaleEvent

This package is an eIDAS Art 22 evidence source. It is NOT a framework;
that is why it lives under runtime/governance/ and not
runtime/compliance/<framework>/. LOTL data is consumed by governance
primitives (e.g. RFC3161Provider on WQ-UNI-2955) to derive the
`legally_binding` evidence flag.

The fetcher NEVER mutates operator config. It only emits events; the
operator promotes a fetched snapshot to the active snapshot out of band.
"""

from src.protocols.runtime.governance.trust_lists.schema import (
    LOTLFetchError,
    LOTLSignatureFailureEvent,
    LOTLStaleEvent,
    ServiceStatus,
    ServiceType,
    TrustAnchor,
    TrustAnchorAddedEvent,
    TrustAnchorWithdrawnEvent,
    TrustList,
    TrustListSignatureError,
)
from src.protocols.runtime.governance.trust_lists.store import (
    DiskCacheStore,
    InMemoryStore,
    TrustListStore,
)
from src.protocols.runtime.governance.trust_lists.lookup import TrustListLookup
from src.protocols.runtime.governance.trust_lists.fetcher import LOTLFetcher

__all__ = [
    "TrustAnchor",
    "TrustList",
    "ServiceType",
    "ServiceStatus",
    "TrustListLookup",
    "TrustListStore",
    "DiskCacheStore",
    "InMemoryStore",
    "LOTLFetcher",
    "LOTLFetchError",
    "TrustListSignatureError",
    "TrustAnchorAddedEvent",
    "TrustAnchorWithdrawnEvent",
    "LOTLSignatureFailureEvent",
    "LOTLStaleEvent",
]
