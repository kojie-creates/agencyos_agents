"""WQ-SEC-004 — Witness signing key bootstrap, persistence, and sign primitive.

REQ-SEC-004-003: Ed25519 keypair bootstrapped on first run, persisted to disk
at runtime_state/witness_keys/wkey-dev-001.{pub,priv}, served via JWKS.

Scope lock (per architect packet r3):
  - Ed25519 ONLY (ML-DSA dual-sign deferred to WQ-SEC-005).
  - Software keystore ONLY (HSM/KMS deferred to WQ-SEC-007).
  - Single static key, no rotation logic (WQ-SEC-004-only smoke skeleton).
  - rfc8785 dep not present in this environment; minimal RFC 8785 JCS is
    implemented inline (sort keys, no whitespace, ensure_ascii=False).
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
from typing import Tuple

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, mldsa


WITNESS_KEY_ID = "wkey-dev-001"

_DEFAULT_DIR = Path("runtime_state") / "witness_keys"


def _key_dir() -> Path:
    override = os.environ.get("WITNESS_KEY_DIR")
    return Path(override) if override else _DEFAULT_DIR


def _priv_path() -> Path:
    return _key_dir() / f"{WITNESS_KEY_ID}.priv"


def _pub_path() -> Path:
    return _key_dir() / f"{WITNESS_KEY_ID}.pub"


def _mldsa_priv_path() -> Path:
    return _key_dir() / f"{WITNESS_KEY_ID}.mldsa65.priv"


def _mldsa_pub_path() -> Path:
    return _key_dir() / f"{WITNESS_KEY_ID}.mldsa65.pub"


def _b64url(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def bootstrap_keypair() -> Tuple[
    ed25519.Ed25519PrivateKey,
    ed25519.Ed25519PublicKey,
    mldsa.MLDSA65PrivateKey,
    mldsa.MLDSA65PublicKey,
]:
    """Load or generate the witness key bundle (Ed25519 + ML-DSA-65)."""
    key_dir = _key_dir()
    key_dir.mkdir(parents=True, exist_ok=True)

    private_key, public_key = _load_or_gen_ed25519(key_dir)
    mldsa_private_key, mldsa_public_key = _load_or_gen_mldsa(key_dir)

    return private_key, public_key, mldsa_private_key, mldsa_public_key


def _load_or_gen_ed25519(key_dir: Path) -> Tuple[
    ed25519.Ed25519PrivateKey, ed25519.Ed25519PublicKey
]:
    priv_path = _priv_path()
    pub_path = _pub_path()
    if priv_path.exists() and pub_path.exists():
        priv_bytes = priv_path.read_bytes()
        private_key = serialization.load_pem_private_key(priv_bytes, password=None)
        if not isinstance(private_key, ed25519.Ed25519PrivateKey):
            raise RuntimeError(
                f"witness key at {priv_path} is not an Ed25519 private key"
            )
        return private_key, private_key.public_key()
    private_key = ed25519.Ed25519PrivateKey.generate()
    public_key = private_key.public_key()
    priv_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    priv_path.write_bytes(priv_pem)
    pub_path.write_bytes(pub_pem)
    return private_key, public_key


def _load_or_gen_mldsa(key_dir: Path) -> Tuple[
    mldsa.MLDSA65PrivateKey, mldsa.MLDSA65PublicKey
]:
    mldsa_priv_path = _mldsa_priv_path()
    mldsa_pub_path = _mldsa_pub_path()
    if mldsa_priv_path.exists() and mldsa_pub_path.exists():
        mldsa_priv_bytes = mldsa_priv_path.read_bytes()
        mldsa_private_key = serialization.load_pem_private_key(
            mldsa_priv_bytes, password=None
        )
        if not isinstance(mldsa_private_key, mldsa.MLDSA65PrivateKey):
            raise RuntimeError(
                f"witness key at {mldsa_priv_path} is not an ML-DSA-65 private key"
            )
        return mldsa_private_key, mldsa_private_key.public_key()
    mldsa_private_key = mldsa.MLDSA65PrivateKey.generate()
    mldsa_public_key = mldsa_private_key.public_key()
    mldsa_priv_pem = mldsa_private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    mldsa_pub_pem = mldsa_public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    mldsa_priv_path.write_bytes(mldsa_priv_pem)
    mldsa_pub_path.write_bytes(mldsa_pub_pem)
    return mldsa_private_key, mldsa_public_key


def canonicalise(payload: dict) -> bytes:
    """Minimal RFC 8785 JCS canonicalisation.

    Sufficient for the smoke skeleton (string / int / null leaf values per §3.2).
    Replace with the `rfc8785` library when the dep lands.
    """
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def payload_hash(canonical_bytes: bytes) -> str:
    """SHA-256 hex of canonical signed payload (SignedVerdict.payload_hash)."""
    return hashlib.sha256(canonical_bytes).hexdigest()


def sign(private_key: ed25519.Ed25519PrivateKey, canonical_bytes: bytes) -> str:
    """Ed25519 signature over canonical JSON; base64url-encoded per §2.2."""
    return _b64url(private_key.sign(canonical_bytes))


def sign_mldsa(
    private_key: mldsa.MLDSA65PrivateKey, canonical_bytes: bytes
) -> str:
    """ML-DSA-65 signature over canonical JSON; base64url-encoded."""
    return _b64url(private_key.sign(canonical_bytes))


def jwks(
    public_key: ed25519.Ed25519PublicKey,
    mldsa_public_key: mldsa.MLDSA65PublicKey,
) -> dict:
    """Public keys in JWKS format (Ed25519 + ML-DSA-65)."""
    raw_ed = public_key.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    raw_mldsa = mldsa_public_key.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return {
        "keys": [
            {
                "kty": "OKP",
                "crv": "Ed25519",
                "kid": WITNESS_KEY_ID,
                "use": "sig",
                "alg": "EdDSA",
                "x": _b64url(raw_ed),
            },
            {
                "kty": "OKP",
                "crv": "ML-DSA-65",
                "kid": WITNESS_KEY_ID,
                "use": "sig",
                "alg": "ML-DSA-65",
                "x": _b64url(raw_mldsa),
            },
        ]
    }
