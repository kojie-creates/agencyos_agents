"""
WQ-UNI-3238 — Tests for testimony_signer.

Coverage:
  - happy path: sign + verify roundtrip
  - tampered payload fails verify
  - wrong public key fails verify
  - missing required Testimony fields raises ValueError
  - dict-input vs dataclass-input parity
  - signature is deterministic for same input + key (Ed25519 RFC 8032)
  - malformed envelope raises ValueError
  - unknown algorithm returns False (does not silently pass)
  - invalid hex in signature returns False
  - non-Mapping envelope raises ValueError
  - non-Mapping/non-dataclass payload raises TypeError
  - envelope shape contains all promised fields
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List

import pytest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.protocols.runtime.compliance.eidas.testimony_signer import (
    ALGORITHM,
    ENVELOPE_VERSION,
    sign_testimony,
    verify_signed_testimony,
)


@dataclass
class _TestimonyDC:
    brief_id: str
    ticket_id: str
    decision: str
    evaluated_invariants: List[str] = field(default_factory=list)


_VALID_PAYLOAD = {
    "brief_id": "brief-001",
    "ticket_id": "WQ-UNI-3238",
    "decision": "pass",
    "evaluated_invariants": ["inv-1", "inv-2"],
    "violations": [],
}


def _key() -> Ed25519PrivateKey:
    return Ed25519PrivateKey.generate()


def test_sign_and_verify_roundtrip() -> None:
    sk = _key()
    envelope = sign_testimony(_VALID_PAYLOAD, sk)
    assert verify_signed_testimony(envelope, sk.public_key()) is True


def test_envelope_has_promised_fields() -> None:
    sk = _key()
    envelope = sign_testimony(_VALID_PAYLOAD, sk)
    assert envelope["envelope_version"] == ENVELOPE_VERSION
    assert envelope["algorithm"] == ALGORITHM
    assert envelope["testimony"] == _VALID_PAYLOAD
    assert envelope["signature"]["algorithm"] == ALGORITHM
    assert isinstance(envelope["signature"]["value"], str)
    assert len(envelope["signature"]["value"]) == 128  # Ed25519 sig = 64 bytes hex
    assert envelope["key_id"].startswith("ed25519:")
    assert "signed_at" in envelope


def test_tampered_payload_fails_verify() -> None:
    sk = _key()
    envelope = sign_testimony(_VALID_PAYLOAD, sk)
    envelope["testimony"]["decision"] = "reject"  # tamper
    assert verify_signed_testimony(envelope, sk.public_key()) is False


def test_tampered_signature_fails_verify() -> None:
    sk = _key()
    envelope = sign_testimony(_VALID_PAYLOAD, sk)
    # Flip first hex char.
    sig = envelope["signature"]["value"]
    flipped = ("0" if sig[0] != "0" else "1") + sig[1:]
    envelope["signature"]["value"] = flipped
    assert verify_signed_testimony(envelope, sk.public_key()) is False


def test_wrong_key_fails_verify() -> None:
    sk = _key()
    envelope = sign_testimony(_VALID_PAYLOAD, sk)
    other = _key()
    assert verify_signed_testimony(envelope, other.public_key()) is False


@pytest.mark.parametrize(
    "missing_field",
    ["brief_id", "ticket_id", "decision"],
)
def test_missing_required_field_raises(missing_field: str) -> None:
    payload = dict(_VALID_PAYLOAD)
    del payload[missing_field]
    sk = _key()
    with pytest.raises(ValueError, match="missing required field"):
        sign_testimony(payload, sk)


def test_dict_and_dataclass_parity() -> None:
    sk = _key()
    dc = _TestimonyDC(
        brief_id="brief-001",
        ticket_id="WQ-UNI-3238",
        decision="pass",
        evaluated_invariants=["inv-1", "inv-2"],
    )
    dict_form = {
        "brief_id": "brief-001",
        "ticket_id": "WQ-UNI-3238",
        "decision": "pass",
        "evaluated_invariants": ["inv-1", "inv-2"],
    }
    env_dc = sign_testimony(dc, sk)
    env_dict = sign_testimony(dict_form, sk)
    # Same canonical bytes → same signature (Ed25519 deterministic).
    assert env_dc["signature"]["value"] == env_dict["signature"]["value"]
    assert env_dc["testimony"] == env_dict["testimony"]


def test_signature_is_deterministic() -> None:
    sk = _key()
    sig_a = sign_testimony(_VALID_PAYLOAD, sk)["signature"]["value"]
    sig_b = sign_testimony(_VALID_PAYLOAD, sk)["signature"]["value"]
    assert sig_a == sig_b


def test_non_mapping_non_dataclass_payload_raises() -> None:
    sk = _key()
    with pytest.raises(TypeError, match="Mapping or a dataclass"):
        sign_testimony("not-a-payload", sk)  # type: ignore[arg-type]


def test_dataclass_class_not_instance_raises() -> None:
    sk = _key()
    with pytest.raises(TypeError, match="Mapping or a dataclass"):
        sign_testimony(_TestimonyDC, sk)  # type: ignore[arg-type]


def test_verify_non_mapping_envelope_raises() -> None:
    sk = _key()
    with pytest.raises(ValueError, match="must be a Mapping"):
        verify_signed_testimony("not-an-envelope", sk.public_key())  # type: ignore[arg-type]


def test_verify_envelope_missing_keys_raises() -> None:
    sk = _key()
    with pytest.raises(ValueError, match="must contain"):
        verify_signed_testimony({"testimony": {}}, sk.public_key())


def test_verify_signature_block_malformed_raises() -> None:
    sk = _key()
    bad = {"testimony": _VALID_PAYLOAD, "signature": "not-a-mapping"}
    with pytest.raises(ValueError, match="signature must be a Mapping"):
        verify_signed_testimony(bad, sk.public_key())


def test_verify_unknown_algorithm_returns_false() -> None:
    sk = _key()
    envelope = sign_testimony(_VALID_PAYLOAD, sk)
    envelope["signature"]["algorithm"] = "RSA-SHA256"
    assert verify_signed_testimony(envelope, sk.public_key()) is False


def test_verify_invalid_hex_returns_false() -> None:
    sk = _key()
    envelope = sign_testimony(_VALID_PAYLOAD, sk)
    envelope["signature"]["value"] = "zznothex"
    assert verify_signed_testimony(envelope, sk.public_key()) is False


def test_verify_signature_block_missing_value_raises() -> None:
    sk = _key()
    bad = {"testimony": _VALID_PAYLOAD, "signature": {"algorithm": ALGORITHM}}
    with pytest.raises(ValueError, match="'value'"):
        verify_signed_testimony(bad, sk.public_key())
