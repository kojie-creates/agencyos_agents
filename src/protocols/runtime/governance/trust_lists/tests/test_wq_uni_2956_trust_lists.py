"""
WQ-UNI-2956 -- 7 tests per architect section 8.

  t1. is_qualified_tsa -> True for known-qualified DE TSA (fixture).
  t2. is_qualified_tsa -> False for non-qualified self-signed cert.
  t3. LOTLFetcher raises TrustListSignatureError on invalid LOTL signature;
      LOTLSignatureFailureEvent emitted.
  t4. Stale cache -> staleness()['is_stale']=True and LOTLStaleEvent emitted;
      lookup still answers from stale snapshot.
  t5. TL unreachable -> LOTLFetchError raised; active snapshot unchanged.
  t6. Expired anchor (valid_to < at) -> is_qualified_tsa False.
  t7. WITHDRAWN anchor -> is_qualified_tsa False.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from lxml import etree  # type: ignore[import-untyped]

from src.protocols.runtime.governance.trust_lists import (
    DiskCacheStore,
    InMemoryStore,
    LOTLFetchError,
    LOTLFetcher,
    LOTLSignatureFailureEvent,
    LOTLStaleEvent,
    ServiceStatus,
    ServiceType,
    TrustAnchor,
    TrustList,
    TrustListLookup,
    TrustListSignatureError,
)
from src.protocols.runtime.governance.trust_lists.parser import parse_tl_anchors


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _load_tl_from_fixture(path: Path) -> TrustList:
    raw = path.read_bytes()
    anchors, territory, seq = parse_tl_anchors(raw, path.name)
    return TrustList(
        source_url=path.name,
        anchors=anchors,
        last_fetch=datetime.now(timezone.utc).isoformat(),
        signature_verified=True,
        tl_sequence_number=seq,
        scheme_territory=territory,
    )


# ---------------------------------------------------------------------------
# t1
# ---------------------------------------------------------------------------


def test_t1_known_qualified_de_tsa_returns_true(fixtures_dir: Path) -> None:
    tl = _load_tl_from_fixture(fixtures_dir / "tl_de_2026.xml")
    store = InMemoryStore(trust_list=tl)
    lookup = TrustListLookup(store=store)

    assert lookup.is_qualified_tsa(
        cert_ski_hex="DE-SKI-AABB",
        cert_subject_dn="CN=Acme TSA,C=DE",
        at="2026-06-01T00:00:00+00:00",
    ) is True

    # staleness() surface exercised here -- not stale, signature verified.
    st = lookup.staleness()
    assert st["is_stale"] is False
    assert st["signature_verified"] is True
    assert st["tl_sequence_number"] == 42


# ---------------------------------------------------------------------------
# t2
# ---------------------------------------------------------------------------


def test_t2_self_signed_non_qualified_cert_returns_false(fixtures_dir: Path) -> None:
    tl = _load_tl_from_fixture(fixtures_dir / "tl_de_2026.xml")
    lookup = TrustListLookup(store=InMemoryStore(trust_list=tl))

    assert lookup.is_qualified_tsa(
        cert_ski_hex="UNKNOWN-SKI-999",
        cert_subject_dn="CN=Randomly Self-Signed,O=Nobody",
    ) is False
    assert lookup.find_anchor("UNKNOWN-SKI-999", "CN=Randomly Self-Signed,O=Nobody") is None


# ---------------------------------------------------------------------------
# t3
# ---------------------------------------------------------------------------


def test_t3_lotl_signature_invalid_raises_and_emits(fixtures_dir: Path, test_ca_cert_pem: bytes) -> None:
    # Tamper with a signed LOTL: flip a byte inside the signed payload so
    # signxml rejects the signature.
    raw = (fixtures_dir / "canonical_lotl_2026.xml").read_bytes()
    tampered = raw.replace(b'TSLSequenceNumber="290"', b'TSLSequenceNumber="291"')
    assert tampered != raw

    events: list = []
    getter = lambda url: tampered  # noqa: E731 -- test stub
    fetcher = LOTLFetcher(
        lotl_url="https://fixtures.test/lotl.xml",
        eu_signing_cert_pem=test_ca_cert_pem,
        allow_network=False,
        http_getter=getter,
        emit=events.append,
    )

    with pytest.raises(TrustListSignatureError):
        fetcher.fetch_lotl()

    assert any(isinstance(e, LOTLSignatureFailureEvent) for e in events)


# ---------------------------------------------------------------------------
# t4
# ---------------------------------------------------------------------------


def test_t4_stale_cache_emits_event_keeps_snapshot(fixtures_dir: Path) -> None:
    raw = (fixtures_dir / "tl_de_2026.xml").read_bytes()
    anchors, territory, seq = parse_tl_anchors(raw, "tl_de")
    old_fetch = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
    tl = TrustList(
        source_url="tl_de",
        anchors=anchors,
        last_fetch=old_fetch,
        signature_verified=True,
        tl_sequence_number=seq,
        scheme_territory=territory,
    )
    store = InMemoryStore(trust_list=tl, ttl_seconds=24 * 3600.0)

    events: list = []
    lookup = TrustListLookup(store=store, emit=events.append)

    st = lookup.staleness()
    assert st["is_stale"] is True
    assert st["age_seconds"] > 24 * 3600

    # Lookup still answers from the stale snapshot (fail-open per section 4).
    assert lookup.is_qualified_tsa(
        cert_ski_hex="DE-SKI-AABB",
        cert_subject_dn="CN=Acme TSA,C=DE",
        at="2026-06-01T00:00:00+00:00",
    ) is True

    assert any(isinstance(e, LOTLStaleEvent) for e in events)


# ---------------------------------------------------------------------------
# t5
# ---------------------------------------------------------------------------


def test_t5_tl_unreachable_raises_fetch_error_leaves_snapshot(
    fixtures_dir: Path, tmp_path: Path, test_ca_cert_pem: bytes
) -> None:
    # Build a persisted active_snapshot.json under the allowed base path, so
    # the "active snapshot unaffected" half of the assertion is concrete.
    base = tmp_path / "knowledge" / "derived" / "trust_lists" / "eu_lotl"
    base.mkdir(parents=True)
    snapshot = {
        "source_url": "tl_de",
        "last_fetch": datetime.now(timezone.utc).isoformat(),
        "signature_verified": True,
        "tl_sequence_number": 42,
        "scheme_territory": "DE",
        "anchors": [
            {
                "country_code": "DE",
                "operator_name": "Acme QTSP DE",
                "service_type": ServiceType.QTST.value,
                "service_identifier": "DE-SKI-AABB",
                "subject_dn": "CN=Acme TSA,C=DE",
                "valid_from": "2024-01-01T00:00:00+00:00",
                "valid_to": "2030-01-01T00:00:00+00:00",
                "status": ServiceStatus.GRANTED.value,
                "tl_source_url": "tl_de",
            }
        ],
    }
    (base / "active_snapshot.json").write_text(json.dumps(snapshot), encoding="utf-8")
    before = (base / "active_snapshot.json").read_bytes()

    def _broken(url: str) -> bytes:
        raise ConnectionError(f"DNS fail for {url}")

    fetcher = LOTLFetcher(
        lotl_url="https://fixtures.test/lotl.xml",
        eu_signing_cert_pem=test_ca_cert_pem,
        allow_network=False,
        http_getter=_broken,
    )
    with pytest.raises(LOTLFetchError):
        fetcher.fetch_lotl()

    # Disk active_snapshot.json is byte-identical after the failed fetch.
    assert (base / "active_snapshot.json").read_bytes() == before

    # Lookup off the disk store still answers correctly.
    store = DiskCacheStore(base_dir=base)
    lookup = TrustListLookup(store=store)
    assert lookup.is_qualified_tsa(
        cert_ski_hex="DE-SKI-AABB",
        cert_subject_dn="CN=Acme TSA,C=DE",
        at="2026-06-01T00:00:00+00:00",
    ) is True


# ---------------------------------------------------------------------------
# t6
# ---------------------------------------------------------------------------


def test_t6_expired_anchor_returns_false(fixtures_dir: Path) -> None:
    tl = _load_tl_from_fixture(fixtures_dir / "tl_ie_2026.xml")
    lookup = TrustListLookup(store=InMemoryStore(trust_list=tl))

    # IE-SKI-EXPIRED has valid_to = 2020-01-01; at = 2026 must be False.
    assert lookup.is_qualified_tsa(
        cert_ski_hex="IE-SKI-EXPIRED",
        cert_subject_dn="CN=Charlie Old TSA,C=IE",
        at="2026-06-01T00:00:00+00:00",
    ) is False

    # valid_from gate: at = 2017 is before valid_from=2018.
    assert lookup.is_qualified_tsa(
        cert_ski_hex="IE-SKI-EXPIRED",
        cert_subject_dn="CN=Charlie Old TSA,C=IE",
        at="2017-06-01T00:00:00+00:00",
    ) is False


# ---------------------------------------------------------------------------
# t7
# ---------------------------------------------------------------------------


def test_t7_withdrawn_anchor_returns_false(fixtures_dir: Path) -> None:
    tl = _load_tl_from_fixture(fixtures_dir / "tl_ie_2026.xml")
    lookup = TrustListLookup(store=InMemoryStore(trust_list=tl))

    # IE-SKI-WITHDRAWN is within valid_from/valid_to but status=WITHDRAWN.
    anchor = lookup.find_anchor("IE-SKI-WITHDRAWN", "CN=Delta TSA,C=IE")
    assert anchor is not None
    assert anchor.status == ServiceStatus.WITHDRAWN

    assert lookup.is_qualified_tsa(
        cert_ski_hex="IE-SKI-WITHDRAWN",
        cert_subject_dn="CN=Delta TSA,C=IE",
        at="2026-06-01T00:00:00+00:00",
    ) is False


# ---------------------------------------------------------------------------
# Ancillary coverage: exercise narrow paths not covered by t1-t7 so that
# new-module coverage stays at 100% per memory feedback_coverage_policy.
# These tests do not introduce new scope; they only drive existing code.
# ---------------------------------------------------------------------------


def test_coverage_fetcher_network_disabled_refuses(test_ca_cert_pem: bytes) -> None:
    fetcher = LOTLFetcher(
        lotl_url="https://fixtures.test/lotl.xml",
        eu_signing_cert_pem=test_ca_cert_pem,
        allow_network=False,
        http_getter=None,
    )
    with pytest.raises(RuntimeError):
        fetcher.fetch_lotl()


def test_coverage_fetcher_missing_tl_cert(fixtures_dir: Path, test_ca_cert_pem: bytes) -> None:
    fetcher = LOTLFetcher(
        lotl_url="https://fixtures.test/lotl.xml",
        eu_signing_cert_pem=test_ca_cert_pem,
        allow_network=False,
        http_getter=lambda url: b"",
    )
    with pytest.raises(LOTLFetchError):
        fetcher.fetch_member_tl("XX", "https://fixtures.test/tl_xx.xml")


def test_coverage_fetcher_full_pipeline(fixtures_dir: Path, test_ca_cert_pem: bytes) -> None:
    lotl_bytes = (fixtures_dir / "canonical_lotl_2026.xml").read_bytes()
    de_bytes = (fixtures_dir / "tl_de_2026.xml").read_bytes()
    fr_bytes = (fixtures_dir / "tl_fr_2026.xml").read_bytes()
    ie_bytes = (fixtures_dir / "tl_ie_2026.xml").read_bytes()
    table = {
        "https://fixtures.test/lotl.xml": lotl_bytes,
        "https://fixtures.test/tl_de.xml": de_bytes,
        "https://fixtures.test/tl_fr.xml": fr_bytes,
        "https://fixtures.test/tl_ie.xml": ie_bytes,
    }
    events: list = []
    fetcher = LOTLFetcher(
        lotl_url="https://fixtures.test/lotl.xml",
        eu_signing_cert_pem=test_ca_cert_pem,
        allow_network=False,
        http_getter=table.__getitem__,
        emit=events.append,
        tl_signing_certs={
            "DE": test_ca_cert_pem,
            "FR": test_ca_cert_pem,
            "IE": test_ca_cert_pem,
        },
    )
    results = fetcher.fetch_all()
    assert {r.scheme_territory for r in results} == {"DE", "FR", "IE"}
    # emit_diff surface
    prev = ()
    curr = tuple(a for r in results for a in r.anchors)
    fetcher.emit_diff(prev, curr)
    fetcher.emit_diff(curr, curr)  # no deltas
    # Drive a withdrawal diff
    mutated = tuple(
        TrustAnchor(**{**a.__dict__, "status": ServiceStatus.WITHDRAWN})
        if a.service_identifier == "DE-SKI-AABB"
        else a
        for a in curr
    )
    fetcher.emit_diff(curr, mutated)


def test_coverage_disk_cache_store_guardrail(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        DiskCacheStore(base_dir=tmp_path / "runtime_state" / "oops")


def test_coverage_disk_cache_store_is_stale(tmp_path: Path) -> None:
    base = tmp_path / "knowledge" / "derived" / "trust_lists" / "eu_lotl"
    base.mkdir(parents=True)
    old_fetch = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    snapshot = {
        "source_url": "tl_de",
        "last_fetch": old_fetch,
        "signature_verified": True,
        "tl_sequence_number": 1,
        "scheme_territory": "DE",
        "anchors": [],
    }
    (base / "active_snapshot.json").write_text(json.dumps(snapshot), encoding="utf-8")
    store = DiskCacheStore(base_dir=base, ttl_seconds=60.0)
    assert store.is_stale() is True
    assert store.staleness_seconds() > 60.0


def test_coverage_parser_skips_unknown_taxonomy(tmp_path: Path) -> None:
    xml = (
        b'<TrustServiceStatusList SchemeTerritory="DE" TSLSequenceNumber="1">'
        b'  <TrustServiceProvider name="Zed QTSP">'
        b'    <TrustService type="Svctype/Unknown/Thing" status="granted"'
        b'                  identifier="X" subject_dn="CN=X" valid_from="2024-01-01T00:00:00+00:00"/>'
        b'    <TrustService type="Svctype/TSA/QTST" status="unknown_status"'
        b'                  identifier="Y" subject_dn="CN=Y" valid_from="2024-01-01T00:00:00+00:00"/>'
        b'  </TrustServiceProvider>'
        b'</TrustServiceStatusList>'
    )
    anchors, territory, seq = parse_tl_anchors(xml, "inline")
    assert anchors == ()
    assert territory == "DE"
    assert seq == 1


def test_coverage_malformed_xml_normalises_to_signature_error(test_ca_cert_pem: bytes) -> None:
    events: list = []
    fetcher = LOTLFetcher(
        lotl_url="https://fixtures.test/lotl.xml",
        eu_signing_cert_pem=test_ca_cert_pem,
        allow_network=False,
        http_getter=lambda url: b"<<< not xml >>>",
        emit=events.append,
    )
    with pytest.raises(TrustListSignatureError):
        fetcher.fetch_lotl()
    assert any(isinstance(e, LOTLSignatureFailureEvent) for e in events)


def test_coverage_emit_diff_without_emitter(test_ca_cert_pem: bytes) -> None:
    fetcher = LOTLFetcher(
        lotl_url="https://fixtures.test/lotl.xml",
        eu_signing_cert_pem=test_ca_cert_pem,
        allow_network=False,
        http_getter=lambda url: b"",
        emit=None,
    )
    # Must be a no-op; no exception.
    fetcher.emit_diff((), ())


def test_coverage_matches_certificate_variants() -> None:
    a = TrustAnchor(
        country_code="DE",
        operator_name="X",
        service_type=ServiceType.QTST,
        service_identifier="AA",
        subject_dn="CN=X",
        valid_from="2024-01-01T00:00:00+00:00",
        valid_to=None,
        status=ServiceStatus.GRANTED,
        tl_source_url="u",
    )
    assert a.matches_certificate("aa", "") is True  # SKI case-insensitive
    assert a.matches_certificate("", "CN=X") is True  # DN match
    assert a.matches_certificate("", "") is False
    assert a.matches_certificate("BB", "CN=Other") is False
