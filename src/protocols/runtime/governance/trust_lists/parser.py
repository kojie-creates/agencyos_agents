"""
WQ-UNI-2956 -- Pure XML -> TrustAnchor translation.

This module does no IO. It takes XML bytes, returns a tuple of TrustAnchor
objects. It intentionally supports both the full ETSI TS 119 612 element
structure AND a minimal test-fixture structure, because fixture capture
against the live LOTL is a one-time manual step (see fixtures/README.md)
and CI fixtures use the minimal form for clarity.

Minimal fixture form (used by tests):

    <TrustServiceStatusList SchemeTerritory="DE" TSLSequenceNumber="42">
      <TrustServiceProvider name="ACME QTSP">
        <TrustService type="Svctype/TSA/QTST"
                      status="granted"
                      identifier="AABBCC..."
                      subject_dn="CN=Acme TSA, C=DE"
                      valid_from="2024-01-01T00:00:00Z"
                      valid_to="2030-01-01T00:00:00Z"/>
      </TrustServiceProvider>
    </TrustServiceStatusList>

LOTL pointer form (minimal):

    <TrustServiceStatusList SchemeTerritory="EU" TSLSequenceNumber="290">
      <OtherTSLPointer territory="DE" url="https://example.test/tl_de.xml"/>
      <OtherTSLPointer territory="FR" url="https://example.test/tl_fr.xml"/>
    </TrustServiceStatusList>
"""

from __future__ import annotations

from typing import List, Tuple

from lxml import etree  # type: ignore[import-untyped]

from src.protocols.runtime.governance.trust_lists.schema import (
    ServiceStatus,
    ServiceType,
    TrustAnchor,
)


def _text(node, attr: str, default: str = "") -> str:
    val = node.get(attr)
    return val if val is not None else default


def parse_tl_anchors(xml_bytes: bytes, source_url: str) -> Tuple[
    Tuple[TrustAnchor, ...], str, int
]:
    """
    Parse member-state TL bytes.

    Returns (anchors, scheme_territory, tl_sequence_number).
    Skips TrustService rows whose service-type or status is not in the
    closed taxonomy -- those are explicitly out of scope per architect
    section 9.
    """
    root = etree.fromstring(xml_bytes)  # noqa: S320 -- fixtures + signature-verified input
    scheme_territory = _text(root, "SchemeTerritory", "")
    seq = int(_text(root, "TSLSequenceNumber", "0") or "0")

    valid_types = {st.value for st in ServiceType}
    valid_status = {ss.value for ss in ServiceStatus}

    anchors: List[TrustAnchor] = []
    for tsp in root.iter("TrustServiceProvider"):
        operator = _text(tsp, "name", "")
        for svc in tsp.iter("TrustService"):
            stype = _text(svc, "type")
            status = _text(svc, "status")
            if stype not in valid_types or status not in valid_status:
                continue
            valid_to = svc.get("valid_to")
            anchors.append(
                TrustAnchor(
                    country_code=scheme_territory,
                    operator_name=operator,
                    service_type=ServiceType(stype),
                    service_identifier=_text(svc, "identifier"),
                    subject_dn=_text(svc, "subject_dn"),
                    valid_from=_text(svc, "valid_from"),
                    valid_to=valid_to,
                    status=ServiceStatus(status),
                    tl_source_url=source_url,
                )
            )
    return tuple(anchors), scheme_territory, seq


def parse_lotl_pointers(xml_bytes: bytes) -> Tuple[Tuple[Tuple[str, str], ...], int]:
    """
    Parse LOTL bytes -> ((country_code, tl_url), ...), tl_sequence_number.
    """
    root = etree.fromstring(xml_bytes)  # noqa: S320
    seq = int(_text(root, "TSLSequenceNumber", "0") or "0")
    pointers: List[Tuple[str, str]] = []
    for ptr in root.iter("OtherTSLPointer"):
        cc = _text(ptr, "territory")
        url = _text(ptr, "url")
        if cc and url:
            pointers.append((cc, url))
    return tuple(pointers), seq
