"""
WQ-UNI-2956 -- Deterministic test-fixture builder.

Not imported by runtime code. Invoked by tests/conftest.py to generate
missing fixtures under tests/fixtures/. Generated fixtures are:

  * test_ca/ca.key.pem        -- RSA 2048 test CA private key
  * test_ca/ca.cert.pem       -- self-signed CA cert
  * canonical_lotl_2026.xml   -- signed LOTL with DE/FR/IE pointers
  * tl_de_2026.xml            -- signed DE TL (1 GRANTED QTSA)
  * tl_fr_2026.xml            -- signed FR TL (1 GRANTED QTSA)
  * tl_ie_2026.xml            -- signed IE TL (1 expired + 1 WITHDRAWN)

All signatures use RSA-SHA256 enveloped XML-DSig via signxml, consistent
with ETSI TS 119 612 transport profile.
"""

from __future__ import annotations

import datetime as _dt
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from lxml import etree  # type: ignore[import-untyped]
from signxml import XMLSigner  # type: ignore[import-untyped]


def _build_ca(dst: Path) -> tuple[bytes, bytes]:
    dst.mkdir(parents=True, exist_ok=True)
    key_path = dst / "ca.key.pem"
    cert_path = dst / "ca.cert.pem"
    if key_path.exists() and cert_path.exists():
        return key_path.read_bytes(), cert_path.read_bytes()

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, "WQ-UNI-2956 Test CA"),
        x509.NameAttribute(NameOID.COUNTRY_NAME, "EU"),
    ])
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(_dt.datetime(2024, 1, 1))
        .not_valid_after(_dt.datetime(2040, 1, 1))
        .add_extension(
            x509.BasicConstraints(ca=True, path_length=None), critical=True
        )
        .sign(key, hashes.SHA256())
    )
    key_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    )
    cert_pem = cert.public_bytes(serialization.Encoding.PEM)
    key_path.write_bytes(key_pem)
    cert_path.write_bytes(cert_pem)
    return key_pem, cert_pem


def _sign_xml(root, key_pem: bytes, cert_pem: bytes) -> bytes:
    signer = XMLSigner(method=__import__("signxml").methods.enveloped)
    key = serialization.load_pem_private_key(key_pem, password=None)
    signed = signer.sign(root, key=key, cert=cert_pem)
    return etree.tostring(signed)


def _lotl_xml() -> "etree._Element":
    root = etree.Element("TrustServiceStatusList")
    root.set("SchemeTerritory", "EU")
    root.set("TSLSequenceNumber", "290")
    for cc, url in (
        ("DE", "https://fixtures.test/tl_de.xml"),
        ("FR", "https://fixtures.test/tl_fr.xml"),
        ("IE", "https://fixtures.test/tl_ie.xml"),
    ):
        ptr = etree.SubElement(root, "OtherTSLPointer")
        ptr.set("territory", cc)
        ptr.set("url", url)
    return root


def _tl_xml(
    territory: str,
    seq: int,
    services: list[dict],
) -> "etree._Element":
    root = etree.Element("TrustServiceStatusList")
    root.set("SchemeTerritory", territory)
    root.set("TSLSequenceNumber", str(seq))
    for svc in services:
        tsp = etree.SubElement(root, "TrustServiceProvider")
        tsp.set("name", svc["operator"])
        s = etree.SubElement(tsp, "TrustService")
        s.set("type", svc["type"])
        s.set("status", svc["status"])
        s.set("identifier", svc["identifier"])
        s.set("subject_dn", svc["subject_dn"])
        s.set("valid_from", svc["valid_from"])
        if svc.get("valid_to"):
            s.set("valid_to", svc["valid_to"])
    return root


def build_all_fixtures(fixtures_dir: Path) -> None:
    """Generate any missing fixture files. Idempotent."""
    fixtures_dir.mkdir(parents=True, exist_ok=True)
    key_pem, cert_pem = _build_ca(fixtures_dir / "test_ca")

    targets = {
        "canonical_lotl_2026.xml": lambda: _sign_xml(_lotl_xml(), key_pem, cert_pem),
        "tl_de_2026.xml": lambda: _sign_xml(
            _tl_xml(
                "DE",
                42,
                [
                    {
                        "operator": "Acme QTSP DE",
                        "type": "Svctype/TSA/QTST",
                        "status": "granted",
                        "identifier": "DE-SKI-AABB",
                        "subject_dn": "CN=Acme TSA,C=DE",
                        "valid_from": "2024-01-01T00:00:00+00:00",
                        "valid_to": "2030-01-01T00:00:00+00:00",
                    }
                ],
            ),
            key_pem,
            cert_pem,
        ),
        "tl_fr_2026.xml": lambda: _sign_xml(
            _tl_xml(
                "FR",
                17,
                [
                    {
                        "operator": "Bravo QTSP FR",
                        "type": "Svctype/TSA/QTST",
                        "status": "granted",
                        "identifier": "FR-SKI-CCDD",
                        "subject_dn": "CN=Bravo TSA,C=FR",
                        "valid_from": "2024-01-01T00:00:00+00:00",
                        "valid_to": "2030-01-01T00:00:00+00:00",
                    }
                ],
            ),
            key_pem,
            cert_pem,
        ),
        "tl_ie_2026.xml": lambda: _sign_xml(
            _tl_xml(
                "IE",
                9,
                [
                    {
                        "operator": "Charlie QTSP IE",
                        "type": "Svctype/TSA/QTST",
                        "status": "granted",
                        "identifier": "IE-SKI-EXPIRED",
                        "subject_dn": "CN=Charlie Old TSA,C=IE",
                        "valid_from": "2018-01-01T00:00:00+00:00",
                        "valid_to": "2020-01-01T00:00:00+00:00",
                    },
                    {
                        "operator": "Delta QTSP IE",
                        "type": "Svctype/TSA/QTST",
                        "status": "withdrawn",
                        "identifier": "IE-SKI-WITHDRAWN",
                        "subject_dn": "CN=Delta TSA,C=IE",
                        "valid_from": "2024-01-01T00:00:00+00:00",
                        "valid_to": "2030-01-01T00:00:00+00:00",
                    },
                ],
            ),
            key_pem,
            cert_pem,
        ),
    }

    for name, builder in targets.items():
        path = fixtures_dir / name
        if path.exists():
            continue
        path.write_bytes(builder())
