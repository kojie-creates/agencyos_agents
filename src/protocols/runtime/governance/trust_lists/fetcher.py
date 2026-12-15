"""
WQ-UNI-2956 -- LOTLFetcher.

Responsibilities (architect section 3):
  (a) fetch LOTL over HTTPS (connect+read timeout, no cross-origin redirect)
  (b) verify LOTL XML-DSig against bundled EU signing cert (injectable
      for tests via eu_signing_cert)
  (c) parse LOTL -> pointer list
  (d) fetch each member-state TL, verify its signature
  (e) parse TL -> TrustAnchor list

Fences (architect section 6/7):
  - allow_network=False by default. fetch() raises RuntimeError unless
    explicitly enabled. CI MUST NOT flip this.
  - The fetcher NEVER writes active_snapshot.json. It writes fetched
    bytes to pending paths; operator confirmation is a separate surface
    not implemented here.
  - On signature failure or TL unreachable, the fetcher emits an event
    and raises. Callers are responsible for leaving the active snapshot
    untouched on any exception.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from lxml import etree  # type: ignore[import-untyped]
from signxml import XMLVerifier  # type: ignore[import-untyped]
from signxml.exceptions import InvalidSignature  # type: ignore[import-untyped]

from src.protocols.runtime.governance.trust_lists.parser import (
    parse_lotl_pointers,
    parse_tl_anchors,
)
from src.protocols.runtime.governance.trust_lists.schema import (
    LOTLFetchError,
    LOTLSignatureFailureEvent,
    ServiceStatus,
    TrustAnchor,
    TrustAnchorAddedEvent,
    TrustAnchorWithdrawnEvent,
    TrustList,
    TrustListSignatureError,
)


EventEmitter = Callable[[object], None]
HTTPGetter = Callable[[str], bytes]


def _default_http_getter(url: str) -> bytes:  # pragma: no cover - network-only path
    import requests

    resp = requests.get(url, timeout=(5, 15), allow_redirects=False)
    resp.raise_for_status()
    return resp.content


@dataclass
class LOTLFetcher:
    """
    Network-aware fetcher. Tests use http_getter injection instead of
    live HTTP, AND must keep allow_network=False.
    """

    lotl_url: str
    eu_signing_cert_pem: bytes
    allow_network: bool = False
    http_getter: Optional[HTTPGetter] = None
    emit: Optional[EventEmitter] = None
    # tl_signing_certs maps country_code -> signing cert PEM. In production
    # the LOTL itself declares the cert per pointer; for the fixture-driven
    # path we inject them directly so parser stays pure.
    tl_signing_certs: dict = field(default_factory=dict)

    # -- signature helpers --------------------------------------------------

    def _verify_xml(self, xml_bytes: bytes, cert_pem: bytes, source_url: str) -> None:
        try:
            doc = etree.fromstring(xml_bytes)  # noqa: S320
            XMLVerifier().verify(doc, x509_cert=cert_pem)
        except InvalidSignature as exc:
            if self.emit is not None:
                self.emit(
                    LOTLSignatureFailureEvent(
                        source_url=source_url, reason=str(exc)
                    )
                )
            raise TrustListSignatureError(
                f"Signature verification failed for {source_url}: {exc}"
            ) from exc
        except Exception as exc:
            # signxml raises a variety of exceptions for malformed signatures;
            # normalise all to TrustListSignatureError so callers have a single
            # surface to handle.
            if self.emit is not None:
                self.emit(
                    LOTLSignatureFailureEvent(
                        source_url=source_url, reason=str(exc)
                    )
                )
            raise TrustListSignatureError(
                f"Signature verification failed for {source_url}: {exc}"
            ) from exc

    # -- fetch helpers ------------------------------------------------------

    def _get(self, url: str) -> bytes:
        if not self.allow_network and self.http_getter is None:
            raise RuntimeError(
                "LOTLFetcher: network disabled and no http_getter injected; "
                "refusing to fetch. Set allow_network=True explicitly, or "
                "inject http_getter for tests."
            )
        getter = self.http_getter or _default_http_getter
        try:
            return getter(url)
        except Exception as exc:
            raise LOTLFetchError(f"Failed to fetch {url}: {exc}") from exc

    # -- public pipeline ----------------------------------------------------

    def fetch_lotl(self) -> Tuple[Tuple[Tuple[str, str], ...], int]:
        """Fetch + verify LOTL, return (pointers, tl_sequence_number)."""
        raw = self._get(self.lotl_url)
        self._verify_xml(raw, self.eu_signing_cert_pem, self.lotl_url)
        return parse_lotl_pointers(raw)

    def fetch_member_tl(self, country_code: str, tl_url: str) -> TrustList:
        """Fetch + verify one member-state TL, return parsed TrustList."""
        cert_pem = self.tl_signing_certs.get(country_code)
        if cert_pem is None:
            raise LOTLFetchError(
                f"No TL signing cert configured for {country_code}"
            )
        raw = self._get(tl_url)
        self._verify_xml(raw, cert_pem, tl_url)
        anchors, territory, seq = parse_tl_anchors(raw, tl_url)
        return TrustList(
            source_url=tl_url,
            anchors=anchors,
            last_fetch=datetime.now(timezone.utc).isoformat(),
            signature_verified=True,
            tl_sequence_number=seq,
            scheme_territory=territory or country_code,
        )

    def fetch_all(self) -> Tuple[TrustList, ...]:
        """
        Full pipeline: LOTL -> per-TL fetch + verify -> tuple of TrustLists.

        Raises:
          LOTLFetchError            -- transport failure (any TL unreachable)
          TrustListSignatureError   -- LOTL or any TL signature invalid

        Active snapshot is untouched on any exception.
        """
        pointers, _ = self.fetch_lotl()
        results: List[TrustList] = []
        for cc, url in pointers:
            results.append(self.fetch_member_tl(cc, url))
        return tuple(results)

    # -- diff emitters (used by operator-confirmation surface) --------------

    def emit_diff(
        self,
        previous: Tuple[TrustAnchor, ...],
        current: Tuple[TrustAnchor, ...],
    ) -> None:
        """
        Emit TrustAnchorAddedEvent / TrustAnchorWithdrawnEvent for the
        delta between two snapshots. Pure event emission; never mutates
        the active snapshot.
        """
        if self.emit is None:
            return
        prev_ids = {(a.country_code, a.service_identifier): a for a in previous}
        curr_ids = {(a.country_code, a.service_identifier): a for a in current}
        for key, anchor in curr_ids.items():
            if key not in prev_ids:
                self.emit(
                    TrustAnchorAddedEvent(
                        country_code=anchor.country_code,
                        operator_name=anchor.operator_name,
                        service_type=anchor.service_type,
                        service_identifier=anchor.service_identifier,
                    )
                )
            elif (
                anchor.status == ServiceStatus.WITHDRAWN
                and prev_ids[key].status != ServiceStatus.WITHDRAWN
            ):
                self.emit(
                    TrustAnchorWithdrawnEvent(
                        country_code=anchor.country_code,
                        operator_name=anchor.operator_name,
                        service_identifier=anchor.service_identifier,
                        effective_at=datetime.now(timezone.utc).isoformat(),
                    )
                )
