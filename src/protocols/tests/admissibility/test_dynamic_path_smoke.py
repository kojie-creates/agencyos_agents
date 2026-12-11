"""WQ-SEC-004 — Dynamic admissibility ingestion smoke test.

REQ-SEC-004-005: TestClient POST -> 200 SignedVerdict -> signature verify ok -> ledger row exists.
REQ-SEC-004-006: 401 path (unknown calling system).
REQ-SEC-004-007: 422 path (missing required field).

Consumer-side mount (WQ-SEC-013) does not exist yet; this test instantiates
FastAPI() locally and calls app.include_router(router) — matches the
runtime/dashboard_api/router.py convention.
"""

from __future__ import annotations

import base64
import json
import os
import tempfile
import uuid
from pathlib import Path
from typing import Iterator

import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric import ed25519, mldsa
from cryptography.hazmat.primitives.serialization import Encoding
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture()
def client_and_log(monkeypatch, tmp_path) -> Iterator[tuple[TestClient, Path]]:
    """Isolate witness key dir + ledger path per test."""
    key_dir = tmp_path / "witness_keys"
    log_path = tmp_path / "dynamic_action_events.jsonl"
    monkeypatch.setenv("WITNESS_KEY_DIR", str(key_dir))
    monkeypatch.setenv("DYNAMIC_ACTION_EVENT_LOG_PATH", str(log_path))
    monkeypatch.setenv("R2_REGION", "EU")
    monkeypatch.setenv("UPLOAD_JURISDICTION", "EU")
    monkeypatch.setenv("OBEXGATE_AUTH_MODE", "dev")
    monkeypatch.setenv("OBEXGATE_AUTH_DEV_SYSTEM_ID", "dev-test-system")

    # Reload the modules so the module-level singletons (key cache + log
    # singleton + idempotency cache + auth config) pick up the per-test environment.
    import importlib

    from src.protocols.runtime.compliance.admissibility import (  # noqa: F401
        dynamic_path as _dp_mod,
        event_emission as _ev_mod,
        witness_keys as _wk_mod,
    )
    importlib.reload(_wk_mod)
    importlib.reload(_ev_mod)
    importlib.reload(_dp_mod)

    app = FastAPI()
    app.include_router(_dp_mod.router)
    client = TestClient(app)
    yield client, log_path


def _valid_body(idempotency_key: str | None = None) -> dict:
    return {
        "action_type": "tool_call",
        "agent_identity": "agent-1",
        "calling_system_id": "dev-test-system",
        "context_window_hash": "a" * 64,
        "decision_claim": {"tool": "search", "args": {"q": "x"}},
        "requested_at": "2026-05-20T12:00:00Z",
        "idempotency_key": idempotency_key or str(uuid.uuid4()),
    }


def _b64url_pad(s: str) -> bytes:
    s = s + "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s)


def test_smoke_200_signature_verifies_and_ledger_row_exists(client_and_log):
    """REQ-SEC-004-005 — happy-path TestClient + signature verify + ledger row."""
    client, log_path = client_and_log

    body = _valid_body()
    response = client.post(
        "/v1/admissibility/action",
        json=body,
        headers={
            "X-Calling-System-Id": "dev-test-system",
            "Idempotency-Key": body["idempotency_key"],
        },
    )
    assert response.status_code == 200, response.text
    verdict = response.json()
    assert verdict["verdict"] == "deny"  # smoke skeleton always-deny
    assert verdict["signature_mldsa"]  # WQ-SEC-005: populated
    assert verdict["signature_ed25519"]
    assert verdict["payload_hash"]
    assert verdict["witness_key_id"] == "wkey-dev-001"

    # Signature verify via JWKS.
    jwks_response = client.get("/v1/admissibility/jwks")
    assert jwks_response.status_code == 200
    jwks = jwks_response.json()
    pub_b64 = jwks["keys"][0]["x"]
    pub_bytes = _b64url_pad(pub_b64)
    public_key = ed25519.Ed25519PublicKey.from_public_bytes(pub_bytes)

    # Re-canonicalise exactly as the server did.
    from src.protocols.runtime.compliance.admissibility import witness_keys

    canonical_for_hash = witness_keys.canonicalise(
        {
            "action_hash": witness_keys.payload_hash(
                witness_keys.canonicalise(body)
            ),
            "admissibility_verdict": verdict["verdict"],
            "sampling_rate_applied": verdict["sampling_rate_applied"],
            "signed_at": verdict["signed_at"],
            "witness_key_id": verdict["witness_key_id"],
        }
    )
    sig_bytes = _b64url_pad(verdict["signature_ed25519"])
    public_key.verify(sig_bytes, canonical_for_hash)  # raises if invalid

    # Day-one parity: ML-DSA-65 signature also verifies independently.
    mldsa_key_entry = jwks["keys"][1]
    assert mldsa_key_entry["crv"] == "ML-DSA-65"
    mldsa_pub_bytes = _b64url_pad(mldsa_key_entry["x"])
    mldsa_public_key = mldsa.MLDSA65PublicKey.from_public_bytes(mldsa_pub_bytes)
    mldsa_sig_bytes = _b64url_pad(verdict["signature_mldsa"])
    mldsa_public_key.verify(mldsa_sig_bytes, canonical_for_hash)  # raises if invalid

    # Ledger row exists.
    assert log_path.exists(), "dynamic_action ledger jsonl missing"
    contents = log_path.read_text(encoding="utf-8")
    assert '"subsystem": "dynamic_action"' in contents
    assert verdict["payload_hash"] in contents


def test_smoke_signature_tamper_detected(client_and_log):
    """Defence-in-depth: a tampered signature MUST fail verification."""
    client, _log = client_and_log
    body = _valid_body()
    response = client.post(
        "/v1/admissibility/action",
        json=body,
        headers={
            "X-Calling-System-Id": "dev-test-system",
            "Idempotency-Key": body["idempotency_key"],
        },
    )
    assert response.status_code == 200
    verdict = response.json()
    jwks = client.get("/v1/admissibility/jwks").json()
    public_key = ed25519.Ed25519PublicKey.from_public_bytes(
        _b64url_pad(jwks["keys"][0]["x"])
    )
    from src.protocols.runtime.compliance.admissibility import witness_keys

    tampered = witness_keys.canonicalise(
        {
            "action_hash": "tampered",
            "admissibility_verdict": verdict["verdict"],
            "sampling_rate_applied": verdict["sampling_rate_applied"],
            "signed_at": verdict["signed_at"],
            "witness_key_id": verdict["witness_key_id"],
        }
    )
    with pytest.raises(InvalidSignature):
        public_key.verify(_b64url_pad(verdict["signature_ed25519"]), tampered)


def test_smoke_mldsa_signature_tamper_detected(client_and_log):
    """REQ-SEC-005-008 — tampered payload fails ML-DSA-65 verification."""
    client, _log = client_and_log
    body = _valid_body()
    response = client.post(
        "/v1/admissibility/action",
        json=body,
        headers={
            "X-Calling-System-Id": "dev-test-system",
            "Idempotency-Key": body["idempotency_key"],
        },
    )
    assert response.status_code == 200
    verdict = response.json()
    jwks = client.get("/v1/admissibility/jwks").json()
    mldsa_key = jwks["keys"][1]
    assert mldsa_key["crv"] == "ML-DSA-65"
    mldsa_public_key = mldsa.MLDSA65PublicKey.from_public_bytes(
        _b64url_pad(mldsa_key["x"])
    )
    from src.protocols.runtime.compliance.admissibility import witness_keys

    tampered = witness_keys.canonicalise(
        {
            "action_hash": "tampered-mldsa",
            "admissibility_verdict": verdict["verdict"],
            "sampling_rate_applied": verdict["sampling_rate_applied"],
            "signed_at": verdict["signed_at"],
            "witness_key_id": verdict["witness_key_id"],
        }
    )
    with pytest.raises(InvalidSignature):
        mldsa_public_key.verify(
            _b64url_pad(verdict["signature_mldsa"]), tampered
        )


def test_401_unknown_calling_system(client_and_log):
    """REQ-SEC-004-006 — cross-validation mismatch rejects calling system.

    WQ-SEC-011: dev mode returns "dev-test-system"; sending a mismatched
    X-Calling-System-Id header triggers the cross-validation 401.
    """
    client, _log = client_and_log
    body = _valid_body()
    response = client.post(
        "/v1/admissibility/action",
        json=body,
        headers={
            "X-Calling-System-Id": "not-allowed",
            "Idempotency-Key": body["idempotency_key"],
        },
    )
    assert response.status_code == 401


def test_401_body_calling_system_id_mismatch(client_and_log):
    """REQ-SEC-011-006: body.calling_system_id mismatch triggers cross-validation 401."""
    client, _log = client_and_log
    body = _valid_body()
    body["calling_system_id"] = "not-allowed"
    response = client.post(
        "/v1/admissibility/action",
        json=body,
        headers={
            "X-Calling-System-Id": "dev-test-system",
            "Idempotency-Key": body["idempotency_key"],
        },
    )
    assert response.status_code == 401


def test_422_missing_required_field(client_and_log):
    """REQ-SEC-004-007 — missing required field rejected by Pydantic."""
    client, _log = client_and_log
    body = _valid_body()
    del body["agent_identity"]
    response = client.post(
        "/v1/admissibility/action",
        json=body,
        headers={
            "X-Calling-System-Id": "dev-test-system",
            "Idempotency-Key": body["idempotency_key"],
        },
    )
    assert response.status_code == 422


def test_idempotency_replay_returns_same_verdict(client_and_log):
    """Same idempotency key + same body returns cached verdict."""
    client, _log = client_and_log
    body = _valid_body()
    r1 = client.post(
        "/v1/admissibility/action",
        json=body,
        headers={
            "X-Calling-System-Id": "dev-test-system",
            "Idempotency-Key": body["idempotency_key"],
        },
    )
    r2 = client.post(
        "/v1/admissibility/action",
        json=body,
        headers={
            "X-Calling-System-Id": "dev-test-system",
            "Idempotency-Key": body["idempotency_key"],
        },
    )
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json()["signature_ed25519"] == r2.json()["signature_ed25519"]


def test_idempotency_conflict_409(client_and_log):
    """Same key + different body returns 409."""
    client, _log = client_and_log
    body = _valid_body()
    r1 = client.post(
        "/v1/admissibility/action",
        json=body,
        headers={
            "X-Calling-System-Id": "dev-test-system",
            "Idempotency-Key": body["idempotency_key"],
        },
    )
    assert r1.status_code == 200
    body2 = dict(body)
    body2["agent_identity"] = "agent-2-different"
    r2 = client.post(
        "/v1/admissibility/action",
        json=body2,
        headers={
            "X-Calling-System-Id": "dev-test-system",
            "Idempotency-Key": body["idempotency_key"],
        },
    )
    assert r2.status_code == 409


def test_jwks_shape(client_and_log):
    """JWKS endpoint returns one OKP/Ed25519 key with the witness kid."""
    client, _log = client_and_log
    response = client.get("/v1/admissibility/jwks")
    assert response.status_code == 200
    jwks = response.json()
    assert len(jwks["keys"]) == 2
    key = jwks["keys"][0]
    assert key["kty"] == "OKP"
    assert key["crv"] == "Ed25519"
    assert key["kid"] == "wkey-dev-001"
    assert key["alg"] == "EdDSA"
    key2 = jwks["keys"][1]
    assert key2["kty"] == "OKP"
    assert key2["crv"] == "ML-DSA-65"
    assert key2["kid"] == "wkey-dev-001"
    assert key2["alg"] == "ML-DSA-65"


def test_pipeline_adapter_always_deny():
    """pipeline_adapter.evaluate is always-deny in the smoke skeleton."""
    from src.protocols.runtime.compliance.admissibility import pipeline_adapter

    v = pipeline_adapter.evaluate(action_type="tool_call", calling_system_id="x")
    assert v.admitted is False
    assert v.verdict == "deny"
    assert v.rejection_reason == "smoke_skeleton_always_deny"
    assert len(v.trace) == 1
    assert v.trace[0].satisfied is False


def test_witness_keys_bootstrap_idempotent(monkeypatch, tmp_path):
    """Re-bootstrap loads the same persisted keypair (both Ed25519 + ML-DSA-65)."""
    monkeypatch.setenv("WITNESS_KEY_DIR", str(tmp_path / "wk"))
    import importlib

    from src.protocols.runtime.compliance.admissibility import witness_keys as wk

    importlib.reload(wk)
    priv1, pub1, mpriv1, mpub1 = wk.bootstrap_keypair()
    priv2, pub2, mpriv2, mpub2 = wk.bootstrap_keypair()

    # Ed25519 idempotency
    raw_ed1 = pub1.public_bytes(
        encoding=__import__("cryptography").hazmat.primitives.serialization.Encoding.Raw,
        format=__import__("cryptography").hazmat.primitives.serialization.PublicFormat.Raw,
    )
    raw_ed2 = pub2.public_bytes(
        encoding=__import__("cryptography").hazmat.primitives.serialization.Encoding.Raw,
        format=__import__("cryptography").hazmat.primitives.serialization.PublicFormat.Raw,
    )
    assert raw_ed1 == raw_ed2

    # ML-DSA-65 idempotency
    raw_ml1 = mpub1.public_bytes(
        encoding=__import__("cryptography").hazmat.primitives.serialization.Encoding.Raw,
        format=__import__("cryptography").hazmat.primitives.serialization.PublicFormat.Raw,
    )
    raw_ml2 = mpub2.public_bytes(
        encoding=__import__("cryptography").hazmat.primitives.serialization.Encoding.Raw,
        format=__import__("cryptography").hazmat.primitives.serialization.PublicFormat.Raw,
    )
    assert raw_ml1 == raw_ml2


def test_event_emission_reset_for_tests_seam(monkeypatch, tmp_path):
    """_reset_for_tests installs a fresh log singleton."""
    monkeypatch.setenv("DYNAMIC_ACTION_EVENT_LOG_PATH", str(tmp_path / "x.jsonl"))
    monkeypatch.setenv("R2_REGION", "EU")
    monkeypatch.setenv("UPLOAD_JURISDICTION", "EU")
    import importlib
    from src.protocols.runtime.compliance.admissibility import event_emission
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

    importlib.reload(event_emission)
    fresh = ImmutableEventLog(str(tmp_path / "fresh.jsonl"), enable_crypto=False)
    event_emission._reset_for_tests(fresh)
    assert event_emission._get_event_log() is fresh
    event_emission._reset_for_tests(None)


def test_witness_keys_load_rejects_non_ed25519_pem(monkeypatch, tmp_path):
    """Loading a non-Ed25519 private key at the witness path raises RuntimeError."""
    key_dir = tmp_path / "wk_bad"
    key_dir.mkdir()
    monkeypatch.setenv("WITNESS_KEY_DIR", str(key_dir))

    # Write an RSA PEM at the witness key path so the isinstance check trips.
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv_pem = rsa_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_pem = rsa_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    (key_dir / "wkey-dev-001.priv").write_bytes(priv_pem)
    (key_dir / "wkey-dev-001.pub").write_bytes(pub_pem)

    import importlib
    from src.protocols.runtime.compliance.admissibility import witness_keys

    importlib.reload(witness_keys)
    with pytest.raises(RuntimeError, match="not an Ed25519"):
        witness_keys.bootstrap_keypair()


def test_witness_keys_load_rejects_non_mldsa65_pem(monkeypatch, tmp_path):
    """Loading a non-ML-DSA-65 private key at the ML-DSA path raises RuntimeError."""
    key_dir = tmp_path / "wk_mldsa_bad"
    key_dir.mkdir()
    monkeypatch.setenv("WITNESS_KEY_DIR", str(key_dir))

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    # Write valid Ed25519 keys (so bootstrap passes the first check)
    from cryptography.hazmat.primitives.asymmetric import ed25519 as _ed

    ed_key = _ed.Ed25519PrivateKey.generate()
    (key_dir / "wkey-dev-001.priv").write_bytes(
        ed_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    (key_dir / "wkey-dev-001.pub").write_bytes(
        ed_key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )

    # Write RSA PEM at the ML-DSA-65 private key path.
    rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    rsa_priv_pem = rsa_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    rsa_pub_pem = rsa_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    (key_dir / "wkey-dev-001.mldsa65.priv").write_bytes(rsa_priv_pem)
    (key_dir / "wkey-dev-001.mldsa65.pub").write_bytes(rsa_pub_pem)

    import importlib
    from src.protocols.runtime.compliance.admissibility import witness_keys

    importlib.reload(witness_keys)
    with pytest.raises(RuntimeError, match="not an ML-DSA-65"):
        witness_keys.bootstrap_keypair()


def test_witness_keys_mldsa_keypair_on_disk(monkeypatch, tmp_path):
    """REQ-SEC-005-001 — ML-DSA-65 keypair written to .mldsa65.{priv,pub}."""
    key_dir = tmp_path / "wk_mldsa_disk"
    monkeypatch.setenv("WITNESS_KEY_DIR", str(key_dir))

    import importlib
    from src.protocols.runtime.compliance.admissibility import witness_keys as wk

    importlib.reload(wk)
    wk.bootstrap_keypair()

    priv_path = key_dir / "wkey-dev-001.mldsa65.priv"
    pub_path = key_dir / "wkey-dev-001.mldsa65.pub"
    assert priv_path.exists(), "ML-DSA-65 private key file not written"
    assert pub_path.exists(), "ML-DSA-65 public key file not written"

    # Verify PEM content loads as ML-DSA-65
    from cryptography.hazmat.primitives import serialization as _ser

    priv_bytes = priv_path.read_bytes()
    loaded = _ser.load_pem_private_key(priv_bytes, password=None)
    assert isinstance(loaded, mldsa.MLDSA65PrivateKey), (
        f"Expected MLDSA65PrivateKey, got {type(loaded).__name__}"
    )


def test_event_emission_writes_subsystem_dynamic_action(monkeypatch, tmp_path):
    """emit_dynamic_action_event writes a row with subsystem='dynamic_action'."""
    log_path = tmp_path / "ledger.jsonl"
    monkeypatch.setenv("DYNAMIC_ACTION_EVENT_LOG_PATH", str(log_path))
    monkeypatch.setenv("R2_REGION", "EU")
    monkeypatch.setenv("UPLOAD_JURISDICTION", "EU")
    import importlib
    from src.protocols.runtime.compliance.admissibility import event_emission

    importlib.reload(event_emission)
    eid = event_emission.emit_dynamic_action_event(
        trace_id="t1",
        verdict="deny",
        payload_hash="deadbeef",
        witness_key_id="wkey-dev-001",
        calling_system_id="dev-test-system",
        idempotency_key="i1",
    )
    assert eid
    assert log_path.exists()
    text = log_path.read_text(encoding="utf-8")
    assert '"subsystem": "dynamic_action"' in text
    assert "deadbeef" in text


# ---------------------------------------------------------------------------
# WQ-SEC-011 — auth.py unit tests (REQ-SEC-011-001 through REQ-SEC-011-004)
# ---------------------------------------------------------------------------


def test_auth_config_from_env_defaults(monkeypatch):
    """REQ-SEC-011-001: AuthConfig.from_env() reads sensible defaults."""
    from src.protocols.runtime.compliance.admissibility.auth import AuthConfig

    for key in list(os.environ):
        if key.startswith("OBEXGATE_AUTH_"):
            monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("OBEXGATE_AUTH_MODE", "prod")
    config = AuthConfig.from_env()
    assert config.dev_mode is False
    assert config.expected_audience == "obexgate"
    assert config.max_ttl_seconds == 300
    assert config.ca_cert_path is None
    assert config.jwks_url is None
    assert config.expected_issuer is None
    assert config.dev_system_id == ""


def test_auth_config_from_env_dev_mode(monkeypatch):
    """REQ-SEC-011-001: AuthConfig.from_env() reads dev-mode settings."""
    from src.protocols.runtime.compliance.admissibility.auth import AuthConfig

    monkeypatch.setenv("OBEXGATE_AUTH_MODE", "dev")
    monkeypatch.setenv("OBEXGATE_AUTH_DEV_SYSTEM_ID", "my-system")
    monkeypatch.setenv("OBEXGATE_JWT_AUDIENCE", "custom-aud")
    monkeypatch.setenv("OBEXGATE_JWT_ISSUER", "custom-iss")
    monkeypatch.setenv("OBEXGATE_JWT_MAX_TTL", "600")
    monkeypatch.setenv("OBEXGATE_MTLS_CA_CERT_PATH", "/path/to/ca.pem")
    monkeypatch.setenv("OBEXGATE_JWT_JWKS_URL", "https://example.com/.well-known/jwks.json")
    config = AuthConfig.from_env()
    assert config.dev_mode is True
    assert config.dev_system_id == "my-system"
    assert config.expected_audience == "custom-aud"
    assert config.expected_issuer == "custom-iss"
    assert config.max_ttl_seconds == 600
    assert config.ca_cert_path == "/path/to/ca.pem"
    assert config.jwks_url == "https://example.com/.well-known/jwks.json"


def test_extract_bearer_token_missing():
    """_extract_bearer_token returns None when no Authorization header."""
    from src.protocols.runtime.compliance.admissibility.auth import _extract_bearer_token
    from starlette.requests import Request

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/",
        "query_string": b"",
        "scheme": "http",
        "headers": [],
    }

    async def _receive():
        return {"type": "http.request", "body": b""}

    request = Request(scope, _receive)
    assert _extract_bearer_token(request) is None


def test_extract_bearer_token_non_bearer():
    """_extract_bearer_token returns None for non-Bearer Authorization."""
    from src.protocols.runtime.compliance.admissibility.auth import _extract_bearer_token
    from starlette.requests import Request

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/",
        "query_string": b"",
        "scheme": "http",
        "headers": [(b"authorization", b"Basic dXNlcjpwYXNz")],
    }

    async def _receive():
        return {"type": "http.request", "body": b""}

    request = Request(scope, _receive)
    assert _extract_bearer_token(request) is None


def test_extract_bearer_token_present():
    """_extract_bearer_token returns the token string."""
    from src.protocols.runtime.compliance.admissibility.auth import _extract_bearer_token
    from starlette.requests import Request

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/",
        "query_string": b"",
        "scheme": "http",
        "headers": [(b"authorization", b"Bearer my.jwt.token")],
    }

    async def _receive():
        return {"type": "http.request", "body": b""}

    request = Request(scope, _receive)
    assert _extract_bearer_token(request) == "my.jwt.token"


def test_validate_mtls_no_ca_path():
    """REQ-SEC-011-002: _validate_mtls raises 401 when CA path not configured."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_mtls, AuthConfig
    from fastapi import HTTPException

    config = AuthConfig(ca_cert_path=None)
    with pytest.raises(HTTPException) as exc:
        _validate_mtls(b"fake", config)
    assert exc.value.status_code == 401
    assert "not configured" in exc.value.detail


def test_validate_mtls_invalid_cert_bytes():
    """REQ-SEC-011-002: _validate_mtls raises 401 for invalid cert encoding."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_mtls, AuthConfig
    from fastapi import HTTPException

    config = AuthConfig(ca_cert_path="/nonexistent/ca.pem")
    with pytest.raises(HTTPException) as exc:
        _validate_mtls(b"not-a-certificate", config)
    assert exc.value.status_code == 401
    assert "invalid client certificate encoding" in exc.value.detail


def test_validate_mtls_ca_file_not_found():
    """REQ-SEC-011-002: _validate_mtls raises 401 when CA file missing."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_mtls, AuthConfig
    from fastapi import HTTPException
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    import datetime

    # Generate a self-signed cert to get valid DER bytes
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME, "test")])
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc))
        .not_valid_after(
            datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1)
        )
        .sign(key, hashes.SHA256())
    )
    der_bytes = cert.public_bytes(Encoding.DER)

    config = AuthConfig(ca_cert_path="/nonexistent/path/ca.pem")
    with pytest.raises(HTTPException) as exc:
        _validate_mtls(der_bytes, config)
    assert exc.value.status_code == 401
    assert "CA certificate file not found" in exc.value.detail


def test_validate_mtls_expired_cert(tmp_path):
    """REQ-SEC-011-002: _validate_mtls raises 401 for expired client cert."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_mtls, AuthConfig
    from fastapi import HTTPException
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    import datetime

    # Generate CA cert
    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_subject = x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME, "test-ca")])
    ca_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_subject)
        .issuer_name(ca_subject)
        .public_key(ca_key.public_key())
        .serial_number(1)
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30))
        .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(ca_key, hashes.SHA256())
    )

    # Generate client cert that expired yesterday
    client_key = ec.generate_private_key(ec.SECP256R1())
    client_subject = x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME, "client-1")])
    client_cert = (
        x509.CertificateBuilder()
        .subject_name(client_subject)
        .issuer_name(ca_subject)
        .public_key(client_key.public_key())
        .serial_number(2)
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30))
        .not_valid_after(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1))
        .sign(ca_key, hashes.SHA256())
    )

    # Write CA PEM to temp file
    ca_path = tmp_path / "ca.pem"
    ca_path.write_bytes(ca_cert.public_bytes(Encoding.PEM))

    der_bytes = client_cert.public_bytes(Encoding.DER)
    config = AuthConfig(ca_cert_path=str(ca_path))
    with pytest.raises(HTTPException) as exc:
        _validate_mtls(der_bytes, config)
    assert exc.value.status_code == 401
    assert "expired" in exc.value.detail.lower()


def test_validate_mtls_not_yet_valid(tmp_path):
    """REQ-SEC-011-002: _validate_mtls raises 401 for not-yet-valid client cert."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_mtls, AuthConfig
    from fastapi import HTTPException
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    import datetime

    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_subject = x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME, "test-ca")])
    ca_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_subject)
        .issuer_name(ca_subject)
        .public_key(ca_key.public_key())
        .serial_number(1)
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30))
        .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(ca_key, hashes.SHA256())
    )

    # Client cert valid starting tomorrow
    client_key = ec.generate_private_key(ec.SECP256R1())
    client_subject = x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME, "client-1")])
    client_cert = (
        x509.CertificateBuilder()
        .subject_name(client_subject)
        .issuer_name(ca_subject)
        .public_key(client_key.public_key())
        .serial_number(2)
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1))
        .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=30))
        .sign(ca_key, hashes.SHA256())
    )

    ca_path = tmp_path / "ca.pem"
    ca_path.write_bytes(ca_cert.public_bytes(Encoding.PEM))

    der_bytes = client_cert.public_bytes(Encoding.DER)
    config = AuthConfig(ca_cert_path=str(ca_path))
    with pytest.raises(HTTPException) as exc:
        _validate_mtls(der_bytes, config)
    assert exc.value.status_code == 401
    assert "not yet valid" in exc.value.detail.lower()


def test_validate_mtls_wrong_ca(tmp_path):
    """REQ-SEC-011-002: _validate_mtls raises 401 when signed by different CA."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_mtls, AuthConfig
    from fastapi import HTTPException
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    import datetime

    # CA A
    ca_a_key = ec.generate_private_key(ec.SECP256R1())
    ca_a_subject = x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME, "ca-a")])
    ca_a_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_a_subject)
        .issuer_name(ca_a_subject)
        .public_key(ca_a_key.public_key())
        .serial_number(1)
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30))
        .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(ca_a_key, hashes.SHA256())
    )

    # CA B
    ca_b_key = ec.generate_private_key(ec.SECP256R1())
    ca_b_subject = x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME, "ca-b")])
    ca_b_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_b_subject)
        .issuer_name(ca_b_subject)
        .public_key(ca_b_key.public_key())
        .serial_number(2)
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30))
        .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(ca_b_key, hashes.SHA256())
    )

    # Client cert signed by CA B
    client_key = ec.generate_private_key(ec.SECP256R1())
    client_subject = x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME, "client-1")])
    client_cert = (
        x509.CertificateBuilder()
        .subject_name(client_subject)
        .issuer_name(ca_b_subject)
        .public_key(client_key.public_key())
        .serial_number(3)
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1))
        .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1))
        .sign(ca_b_key, hashes.SHA256())
    )

    # Use CA A as trust root
    ca_path = tmp_path / "ca_a.pem"
    ca_path.write_bytes(ca_a_cert.public_bytes(Encoding.PEM))

    der_bytes = client_cert.public_bytes(Encoding.DER)
    config = AuthConfig(ca_cert_path=str(ca_path))
    with pytest.raises(HTTPException) as exc:
        _validate_mtls(der_bytes, config)
    assert exc.value.status_code == 401
    assert "signature verification failed" in exc.value.detail.lower()


def test_validate_mtls_happy_path_cn(tmp_path):
    """REQ-SEC-011-002: _validate_mtls returns CN when cert chain is valid."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_mtls, AuthConfig
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    import datetime

    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_subject = x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME, "trusted-ca")])
    ca_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_subject)
        .issuer_name(ca_subject)
        .public_key(ca_key.public_key())
        .serial_number(1)
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30))
        .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(ca_key, hashes.SHA256())
    )

    client_key = ec.generate_private_key(ec.SECP256R1())
    client_subject = x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME, "prod-gateway-01")])
    client_cert = (
        x509.CertificateBuilder()
        .subject_name(client_subject)
        .issuer_name(ca_subject)
        .public_key(client_key.public_key())
        .serial_number(2)
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1))
        .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1))
        .sign(ca_key, hashes.SHA256())
    )

    ca_path = tmp_path / "ca.pem"
    ca_path.write_bytes(ca_cert.public_bytes(Encoding.PEM))

    der_bytes = client_cert.public_bytes(Encoding.DER)
    config = AuthConfig(ca_cert_path=str(ca_path))
    result = _validate_mtls(der_bytes, config)
    assert result == "prod-gateway-01"


def test_validate_mtls_happy_path_san(tmp_path):
    """REQ-SEC-011-002: _validate_mtls falls back to first DNS SAN when no CN."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_mtls, AuthConfig
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    import datetime

    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_subject = x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME, "trusted-ca")])
    ca_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_subject)
        .issuer_name(ca_subject)
        .public_key(ca_key.public_key())
        .serial_number(1)
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30))
        .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(ca_key, hashes.SHA256())
    )

    client_key = ec.generate_private_key(ec.SECP256R1())
    # Subject has no CN, only SAN DNS entries
    client_subject = x509.Name([x509.NameAttribute(x509.oid.NameOID.ORGANIZATION_NAME, "TestOrg")])
    client_cert = (
        x509.CertificateBuilder()
        .subject_name(client_subject)
        .issuer_name(ca_subject)
        .public_key(client_key.public_key())
        .serial_number(2)
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1))
        .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.DNSName("san-gateway.example.com")]),
            critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )

    ca_path = tmp_path / "ca.pem"
    ca_path.write_bytes(ca_cert.public_bytes(Encoding.PEM))

    der_bytes = client_cert.public_bytes(Encoding.DER)
    config = AuthConfig(ca_cert_path=str(ca_path))
    result = _validate_mtls(der_bytes, config)
    assert result == "san-gateway.example.com"


def test_validate_mtls_no_cn_or_san(tmp_path):
    """REQ-SEC-011-002: _validate_mtls raises 401 when cert has no CN or SAN."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_mtls, AuthConfig
    from fastapi import HTTPException
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    import datetime

    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_subject = x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME, "trusted-ca")])
    ca_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_subject)
        .issuer_name(ca_subject)
        .public_key(ca_key.public_key())
        .serial_number(1)
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30))
        .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(ca_key, hashes.SHA256())
    )

    client_key = ec.generate_private_key(ec.SECP256R1())
    # Subject has O only, no CN, no SAN extension
    client_subject = x509.Name([x509.NameAttribute(x509.oid.NameOID.ORGANIZATION_NAME, "TestOrg")])
    client_cert = (
        x509.CertificateBuilder()
        .subject_name(client_subject)
        .issuer_name(ca_subject)
        .public_key(client_key.public_key())
        .serial_number(2)
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1))
        .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1))
        .sign(ca_key, hashes.SHA256())
    )

    ca_path = tmp_path / "ca.pem"
    ca_path.write_bytes(ca_cert.public_bytes(Encoding.PEM))

    der_bytes = client_cert.public_bytes(Encoding.DER)
    config = AuthConfig(ca_cert_path=str(ca_path))
    with pytest.raises(HTTPException) as exc:
        _validate_mtls(der_bytes, config)
    assert exc.value.status_code == 401
    assert "not found in certificate" in exc.value.detail.lower()


def test_validate_mtls_pem_encoding(tmp_path):
    """REQ-SEC-011-002: _validate_mtls handles PEM-encoded certs (DER fails -> PEM succeeds)."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_mtls, AuthConfig
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    import datetime

    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_subject = x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME, "trusted-ca")])
    ca_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_subject)
        .issuer_name(ca_subject)
        .public_key(ca_key.public_key())
        .serial_number(1)
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30))
        .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(ca_key, hashes.SHA256())
    )

    client_key = ec.generate_private_key(ec.SECP256R1())
    client_subject = x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME, "pem-client")])
    client_cert = (
        x509.CertificateBuilder()
        .subject_name(client_subject)
        .issuer_name(ca_subject)
        .public_key(client_key.public_key())
        .serial_number(2)
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1))
        .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1))
        .sign(ca_key, hashes.SHA256())
    )

    ca_path = tmp_path / "ca.pem"
    ca_path.write_bytes(ca_cert.public_bytes(Encoding.PEM))

    pem_bytes = client_cert.public_bytes(Encoding.PEM)
    config = AuthConfig(ca_cert_path=str(ca_path))
    result = _validate_mtls(pem_bytes, config)
    assert result == "pem-client"


def test_validate_es256_jwt_no_jwks_url():
    """REQ-SEC-011-003: _validate_es256_jwt raises 401 when JWKS URL not set."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_es256_jwt, AuthConfig
    from fastapi import HTTPException

    config = AuthConfig(jwks_url=None)
    with pytest.raises(HTTPException) as exc:
        _validate_es256_jwt("some.token.here", config)
    assert exc.value.status_code == 401
    assert "not configured" in exc.value.detail.lower()


def test_validate_es256_jwt_invalid_token():
    """REQ-SEC-011-003: _validate_es256_jwt raises 401 for malformed JWT."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_es256_jwt, AuthConfig
    from fastapi import HTTPException
    from unittest.mock import patch, MagicMock

    import jwt as _jwt_module

    # Mock PyJWKClient to return a mock with failing get_signing_key_from_jwt
    mock_client = MagicMock()
    mock_client.get_signing_key_from_jwt.side_effect = _jwt_module.DecodeError("bad token")

    config = AuthConfig(jwks_url="https://example.com/jwks")
    with patch("jwt.PyJWKClient", return_value=mock_client):
        with pytest.raises(HTTPException) as exc:
            _validate_es256_jwt("bad.token", config)
    assert exc.value.status_code == 401


def test_validate_es256_jwt_expired():
    """REQ-SEC-011-003: _validate_es256_jwt raises 401 for expired JWT."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_es256_jwt, AuthConfig
    from fastapi import HTTPException
    from unittest.mock import patch, MagicMock
    from cryptography.hazmat.primitives.asymmetric import ec
    import time
    import jwt as _jwt_module

    key = ec.generate_private_key(ec.SECP256R1())
    now = int(time.time())

    # Create JWK from public key
    jwk_dict = json.loads(_jwt_module.algorithms.ECAlgorithm(_jwt_module.algorithms.ECAlgorithm.SHA256).to_jwk(
        key.public_key()
    ))
    jwk_dict["kid"] = "test-kid"
    jwk_dict["use"] = "sig"
    jwk_dict["alg"] = "ES256"
    pyjwk = _jwt_module.PyJWK.from_json(json.dumps(jwk_dict))

    # Sign an already-expired JWT
    token = _jwt_module.encode(
        {"sub": "test-system", "iat": now - 120, "exp": now - 60, "aud": "obexgate"},
        key,
        algorithm="ES256",
        headers={"kid": "test-kid"},
    )

    mock_client = MagicMock()
    mock_client.get_signing_key_from_jwt.return_value = pyjwk

    config = AuthConfig(jwks_url="https://example.com/jwks")
    with patch("jwt.PyJWKClient", return_value=mock_client):
        with pytest.raises(HTTPException) as exc:
            _validate_es256_jwt(token, config)
    assert exc.value.status_code == 401
    assert "expired" in exc.value.detail.lower()


def test_validate_es256_jwt_wrong_audience():
    """REQ-SEC-011-003: _validate_es256_jwt raises 401 for audience mismatch."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_es256_jwt, AuthConfig
    from fastapi import HTTPException
    from unittest.mock import patch, MagicMock
    from cryptography.hazmat.primitives.asymmetric import ec
    import time
    import jwt as _jwt_module

    key = ec.generate_private_key(ec.SECP256R1())
    now = int(time.time())

    jwk_dict = json.loads(_jwt_module.algorithms.ECAlgorithm(_jwt_module.algorithms.ECAlgorithm.SHA256).to_jwk(
        key.public_key()
    ))
    jwk_dict["kid"] = "test-kid"
    jwk_dict["use"] = "sig"
    jwk_dict["alg"] = "ES256"
    pyjwk = _jwt_module.PyJWK.from_json(json.dumps(jwk_dict))

    token = _jwt_module.encode(
        {"sub": "test-system", "iat": now, "exp": now + 600, "aud": "wrong-audience"},
        key,
        algorithm="ES256",
        headers={"kid": "test-kid"},
    )

    mock_client = MagicMock()
    mock_client.get_signing_key_from_jwt.return_value = pyjwk

    config = AuthConfig(jwks_url="https://example.com/jwks", expected_audience="obexgate")
    with patch("jwt.PyJWKClient", return_value=mock_client):
        with pytest.raises(HTTPException) as exc:
            _validate_es256_jwt(token, config)
    assert exc.value.status_code == 401
    assert "audience" in exc.value.detail.lower()


def test_validate_es256_jwt_wrong_issuer():
    """REQ-SEC-011-003: _validate_es256_jwt raises 401 for issuer mismatch."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_es256_jwt, AuthConfig
    from fastapi import HTTPException
    from unittest.mock import patch, MagicMock
    from cryptography.hazmat.primitives.asymmetric import ec
    import time
    import jwt as _jwt_module

    key = ec.generate_private_key(ec.SECP256R1())
    now = int(time.time())

    jwk_dict = json.loads(_jwt_module.algorithms.ECAlgorithm(_jwt_module.algorithms.ECAlgorithm.SHA256).to_jwk(
        key.public_key()
    ))
    jwk_dict["kid"] = "test-kid"
    jwk_dict["use"] = "sig"
    jwk_dict["alg"] = "ES256"
    pyjwk = _jwt_module.PyJWK.from_json(json.dumps(jwk_dict))

    token = _jwt_module.encode(
        {"sub": "test-system", "iat": now, "exp": now + 600, "aud": "obexgate", "iss": "wrong-iss"},
        key,
        algorithm="ES256",
        headers={"kid": "test-kid"},
    )

    mock_client = MagicMock()
    mock_client.get_signing_key_from_jwt.return_value = pyjwk

    config = AuthConfig(
        jwks_url="https://example.com/jwks",
        expected_audience="obexgate",
        expected_issuer="trusted-issuer",
    )
    with patch("jwt.PyJWKClient", return_value=mock_client):
        with pytest.raises(HTTPException) as exc:
            _validate_es256_jwt(token, config)
    assert exc.value.status_code == 401
    assert "issuer" in exc.value.detail.lower()


def test_validate_es256_jwt_max_ttl_exceeded():
    """REQ-SEC-011-003: _validate_es256_jwt raises 401 when iat+max_ttl exceeded."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_es256_jwt, AuthConfig
    from fastapi import HTTPException
    from unittest.mock import patch, MagicMock
    from cryptography.hazmat.primitives.asymmetric import ec
    import time
    import jwt as _jwt_module

    key = ec.generate_private_key(ec.SECP256R1())
    now = int(time.time())
    old_iat = now - 400  # 400 seconds ago > max_ttl of 300

    jwk_dict = json.loads(_jwt_module.algorithms.ECAlgorithm(_jwt_module.algorithms.ECAlgorithm.SHA256).to_jwk(
        key.public_key()
    ))
    jwk_dict["kid"] = "test-kid"
    jwk_dict["use"] = "sig"
    jwk_dict["alg"] = "ES256"
    pyjwk = _jwt_module.PyJWK.from_json(json.dumps(jwk_dict))

    token = _jwt_module.encode(
        {"sub": "test-system", "iat": old_iat, "exp": now + 600, "aud": "obexgate"},
        key,
        algorithm="ES256",
        headers={"kid": "test-kid"},
    )

    mock_client = MagicMock()
    mock_client.get_signing_key_from_jwt.return_value = pyjwk

    config = AuthConfig(jwks_url="https://example.com/jwks", max_ttl_seconds=300)
    with patch("jwt.PyJWKClient", return_value=mock_client):
        with pytest.raises(HTTPException) as exc:
            _validate_es256_jwt(token, config)
    assert exc.value.status_code == 401
    assert "max ttl" in exc.value.detail.lower()


def test_validate_es256_jwt_happy_path():
    """REQ-SEC-011-003: _validate_es256_jwt returns sub when JWT is valid."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_es256_jwt, AuthConfig
    from unittest.mock import patch, MagicMock
    from cryptography.hazmat.primitives.asymmetric import ec
    import time
    import jwt as _jwt_module

    key = ec.generate_private_key(ec.SECP256R1())
    now = int(time.time())

    jwk_dict = json.loads(_jwt_module.algorithms.ECAlgorithm(_jwt_module.algorithms.ECAlgorithm.SHA256).to_jwk(
        key.public_key()
    ))
    jwk_dict["kid"] = "test-kid"
    jwk_dict["use"] = "sig"
    jwk_dict["alg"] = "ES256"
    pyjwk = _jwt_module.PyJWK.from_json(json.dumps(jwk_dict))

    token = _jwt_module.encode(
        {"sub": "jwt-gateway-01", "iat": now, "exp": now + 600, "aud": "obexgate", "iss": "trusted-iss"},
        key,
        algorithm="ES256",
        headers={"kid": "test-kid"},
    )

    mock_client = MagicMock()
    mock_client.get_signing_key_from_jwt.return_value = pyjwk

    config = AuthConfig(
        jwks_url="https://example.com/jwks",
        expected_audience="obexgate",
        expected_issuer="trusted-iss",
    )
    with patch("jwt.PyJWKClient", return_value=mock_client):
        result = _validate_es256_jwt(token, config)
    assert result == "jwt-gateway-01"


def test_validate_es256_jwt_missing_sub():
    """REQ-SEC-011-003: _validate_es256_jwt raises 401 when sub claim missing."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_es256_jwt, AuthConfig
    from fastapi import HTTPException
    from unittest.mock import patch, MagicMock
    from cryptography.hazmat.primitives.asymmetric import ec
    import time
    import jwt as _jwt_module

    key = ec.generate_private_key(ec.SECP256R1())
    now = int(time.time())

    jwk_dict = json.loads(_jwt_module.algorithms.ECAlgorithm(_jwt_module.algorithms.ECAlgorithm.SHA256).to_jwk(
        key.public_key()
    ))
    jwk_dict["kid"] = "test-kid"
    jwk_dict["use"] = "sig"
    jwk_dict["alg"] = "ES256"
    pyjwk = _jwt_module.PyJWK.from_json(json.dumps(jwk_dict))

    # JWT without sub claim
    token = _jwt_module.encode(
        {"iat": now, "exp": now + 600, "aud": "obexgate"},
        key,
        algorithm="ES256",
        headers={"kid": "test-kid"},
    )

    mock_client = MagicMock()
    mock_client.get_signing_key_from_jwt.return_value = pyjwk

    config = AuthConfig(jwks_url="https://example.com/jwks")
    with patch("jwt.PyJWKClient", return_value=mock_client):
        with pytest.raises(HTTPException) as exc:
            _validate_es256_jwt(token, config)
    assert exc.value.status_code == 401
    assert "sub" in exc.value.detail.lower()


def test_calling_system_auth_dev_mode(monkeypatch):
    """REQ-SEC-011-004/005: CallingSystemAuth returns dev_system_id in dev mode."""
    from src.protocols.runtime.compliance.admissibility.auth import CallingSystemAuth, AuthConfig
    from starlette.requests import Request

    config = AuthConfig(dev_mode=True, dev_system_id="dev-system-007")
    auth = CallingSystemAuth(config=config)

    scope = {"type": "http", "method": "POST", "path": "/", "query_string": b"", "scheme": "http", "headers": []}

    async def _receive():
        return {"type": "http.request", "body": b""}

    request = Request(scope, _receive)
    result = auth(request)
    assert result == "dev-system-007"


def test_calling_system_auth_no_auth_returns_401():
    """REQ-SEC-011-004: CallingSystemAuth raises 401 with no mTLS cert or JWT."""
    from src.protocols.runtime.compliance.admissibility.auth import CallingSystemAuth, AuthConfig
    from fastapi import HTTPException
    from starlette.requests import Request

    config = AuthConfig(dev_mode=False)
    auth = CallingSystemAuth(config=config)

    scope = {"type": "http", "method": "POST", "path": "/", "query_string": b"", "scheme": "http", "headers": []}

    async def _receive():
        return {"type": "http.request", "body": b""}

    request = Request(scope, _receive)
    with pytest.raises(HTTPException) as exc:
        auth(request)
    assert exc.value.status_code == 401
    assert "authentication failed" in exc.value.detail.lower()


def test_extract_client_cert_transport_bytes():
    """_extract_client_cert returns transport bytes from ASGI scope."""
    from src.protocols.runtime.compliance.admissibility.auth import _extract_client_cert
    from starlette.requests import Request

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/",
        "query_string": b"",
        "scheme": "http",
        "headers": [],
        "transport": b"\x30\x82\x01\x00",  # fake DER bytes
    }

    async def _receive():
        return {"type": "http.request", "body": b""}

    request = Request(scope, _receive)
    result = _extract_client_cert(request)
    assert result == b"\x30\x82\x01\x00"


def test_extract_client_cert_ssl_pem():
    """_extract_client_cert returns PEM string as bytes from ssl_client_cert."""
    from src.protocols.runtime.compliance.admissibility.auth import _extract_client_cert
    from starlette.requests import Request

    pem = "-----BEGIN CERTIFICATE-----\nMIIDfake\n-----END CERTIFICATE-----"
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/",
        "query_string": b"",
        "scheme": "http",
        "headers": [],
        "ssl_client_cert": pem,
    }

    async def _receive():
        return {"type": "http.request", "body": b""}

    request = Request(scope, _receive)
    result = _extract_client_cert(request)
    assert result == pem.encode("utf-8")


def test_extract_client_cert_none():
    """_extract_client_cert returns None when no cert data in scope."""
    from src.protocols.runtime.compliance.admissibility.auth import _extract_client_cert
    from starlette.requests import Request

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/",
        "query_string": b"",
        "scheme": "http",
        "headers": [],
    }

    async def _receive():
        return {"type": "http.request", "body": b""}

    request = Request(scope, _receive)
    result = _extract_client_cert(request)
    assert result is None


def test_calling_system_auth_mtls_path(tmp_path):
    """REQ-SEC-011-004: CallingSystemAuth uses mTLS when client cert present."""
    from src.protocols.runtime.compliance.admissibility.auth import CallingSystemAuth, AuthConfig
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from starlette.requests import Request
    import datetime

    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_subject = x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME, "trusted-ca")])
    ca_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_subject)
        .issuer_name(ca_subject)
        .public_key(ca_key.public_key())
        .serial_number(1)
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30))
        .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(ca_key, hashes.SHA256())
    )

    client_key = ec.generate_private_key(ec.SECP256R1())
    client_subject = x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME, "mtls-system")])
    client_cert = (
        x509.CertificateBuilder()
        .subject_name(client_subject)
        .issuer_name(ca_subject)
        .public_key(client_key.public_key())
        .serial_number(2)
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1))
        .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1))
        .sign(ca_key, hashes.SHA256())
    )

    ca_path = tmp_path / "ca.pem"
    ca_path.write_bytes(ca_cert.public_bytes(Encoding.PEM))

    config = AuthConfig(ca_cert_path=str(ca_path))
    auth = CallingSystemAuth(config=config)

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/",
        "query_string": b"",
        "scheme": "http",
        "headers": [],
        "transport": client_cert.public_bytes(Encoding.DER),
    }

    async def _receive():
        return {"type": "http.request", "body": b""}

    request = Request(scope, _receive)
    result = auth(request)
    assert result == "mtls-system"


def test_calling_system_auth_jwt_path():
    """REQ-SEC-011-004: CallingSystemAuth uses JWT when no mTLS cert but Bearer present."""
    from src.protocols.runtime.compliance.admissibility.auth import CallingSystemAuth, AuthConfig
    from unittest.mock import patch, MagicMock
    from cryptography.hazmat.primitives.asymmetric import ec
    from starlette.requests import Request
    import time
    import jwt as _jwt_module

    key = ec.generate_private_key(ec.SECP256R1())
    now = int(time.time())

    jwk_dict = json.loads(_jwt_module.algorithms.ECAlgorithm(_jwt_module.algorithms.ECAlgorithm.SHA256).to_jwk(
        key.public_key()
    ))
    jwk_dict["kid"] = "test-kid"
    jwk_dict["use"] = "sig"
    jwk_dict["alg"] = "ES256"
    pyjwk = _jwt_module.PyJWK.from_json(json.dumps(jwk_dict))

    token = _jwt_module.encode(
        {"sub": "jwt-system", "iat": now, "exp": now + 600, "aud": "obexgate"},
        key,
        algorithm="ES256",
        headers={"kid": "test-kid"},
    )

    mock_client = MagicMock()
    mock_client.get_signing_key_from_jwt.return_value = pyjwk

    config = AuthConfig(jwks_url="https://example.com/jwks")
    auth = CallingSystemAuth(config=config)

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/",
        "query_string": b"",
        "scheme": "http",
        "headers": [(b"authorization", b"Bearer " + token.encode())],
    }

    async def _receive():
        return {"type": "http.request", "body": b""}

    request = Request(scope, _receive)
    with patch("jwt.PyJWKClient", return_value=mock_client):
        result = auth(request)
    assert result == "jwt-system"


def test_calling_system_auth_uses_default_config_from_env(monkeypatch):
    """REQ-SEC-011-004: CallingSystemAuth() without arg calls AuthConfig.from_env()."""
    from src.protocols.runtime.compliance.admissibility.auth import CallingSystemAuth, AuthConfig
    from starlette.requests import Request

    monkeypatch.setenv("OBEXGATE_AUTH_MODE", "dev")
    monkeypatch.setenv("OBEXGATE_AUTH_DEV_SYSTEM_ID", "env-system")

    auth = CallingSystemAuth()
    scope = {"type": "http", "method": "POST", "path": "/", "query_string": b"", "scheme": "http", "headers": []}

    async def _receive():
        return {"type": "http.request", "body": b""}

    request = Request(scope, _receive)
    result = auth(request)
    assert result == "env-system"


def test_validate_es256_jwt_jwks_client_error():
    """REQ-SEC-011-003: _validate_es256_jwt raises 401 on PyJWKClientError."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_es256_jwt, AuthConfig
    from fastapi import HTTPException
    from unittest.mock import patch, MagicMock

    import jwt as _jwt_module

    mock_client = MagicMock()
    mock_client.get_signing_key_from_jwt.side_effect = _jwt_module.PyJWKClientError("connection refused")

    config = AuthConfig(jwks_url="https://example.com/jwks")
    with patch("jwt.PyJWKClient", return_value=mock_client):
        with pytest.raises(HTTPException) as exc:
            _validate_es256_jwt("valid.token.format", config)
    assert exc.value.status_code == 401
    assert "JWKS fetch" in exc.value.detail


def test_validate_es256_jwt_invalid_signature():
    """REQ-SEC-011-003: _validate_es256_jwt raises 401 on InvalidSignatureError."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_es256_jwt, AuthConfig
    from fastapi import HTTPException
    from unittest.mock import patch, MagicMock
    from cryptography.hazmat.primitives.asymmetric import ec
    import time
    import jwt as _jwt_module

    # Key A signs, key B is in JWKS
    key_a = ec.generate_private_key(ec.SECP256R1())
    key_b = ec.generate_private_key(ec.SECP256R1())
    now = int(time.time())

    jwk_dict = json.loads(_jwt_module.algorithms.ECAlgorithm(_jwt_module.algorithms.ECAlgorithm.SHA256).to_jwk(
        key_b.public_key()
    ))
    jwk_dict["kid"] = "test-kid"
    jwk_dict["use"] = "sig"
    jwk_dict["alg"] = "ES256"
    pyjwk = _jwt_module.PyJWK.from_json(json.dumps(jwk_dict))

    token = _jwt_module.encode(
        {"sub": "test-system", "iat": now, "exp": now + 600, "aud": "obexgate"},
        key_a,
        algorithm="ES256",
        headers={"kid": "test-kid"},
    )

    mock_client = MagicMock()
    mock_client.get_signing_key_from_jwt.return_value = pyjwk

    config = AuthConfig(jwks_url="https://example.com/jwks")
    with patch("jwt.PyJWKClient", return_value=mock_client):
        with pytest.raises(HTTPException) as exc:
            _validate_es256_jwt(token, config)
    assert exc.value.status_code == 401
    assert "signature" in exc.value.detail.lower()


def test_validate_mtls_invalid_ca_cert(tmp_path):
    """REQ-SEC-011-002: _validate_mtls raises 401 when CA file contains bad data."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_mtls, AuthConfig
    from fastapi import HTTPException
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    import datetime

    # Generate valid client cert
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME, "test")])
    client_cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc))
        .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1))
        .sign(key, hashes.SHA256())
    )

    # Write garbage to CA file
    ca_path = tmp_path / "ca.pem"
    ca_path.write_text("not-a-valid-cert")

    der_bytes = client_cert.public_bytes(Encoding.DER)
    config = AuthConfig(ca_cert_path=str(ca_path))
    with pytest.raises(HTTPException) as exc:
        _validate_mtls(der_bytes, config)
    assert exc.value.status_code == 401
    assert "invalid ca certificate" in exc.value.detail.lower()


def test_extract_bearer_token_empty_after_strip():
    """_extract_bearer_token returns None when Bearer token is empty/whitespace."""
    from src.protocols.runtime.compliance.admissibility.auth import _extract_bearer_token
    from starlette.requests import Request

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/",
        "query_string": b"",
        "scheme": "http",
        "headers": [(b"authorization", b"Bearer   ")],
    }

    async def _receive():
        return {"type": "http.request", "body": b""}

    request = Request(scope, _receive)
    assert _extract_bearer_token(request) is None


def test_validate_mtls_cryptography_import_error():
    """_validate_mtls raises 401 when cryptography is not installed."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_mtls, AuthConfig
    from fastapi import HTTPException
    from unittest.mock import patch

    import builtins as _blt

    _orig = _blt.__import__

    def _block_crypto(name, *args, **kwargs):
        if name == "cryptography":
            raise ImportError("No module named 'cryptography'")
        return _orig(name, *args, **kwargs)

    config = AuthConfig(ca_cert_path="/some/path.pem")
    with patch("builtins.__import__", side_effect=_block_crypto):
        with pytest.raises(HTTPException) as exc:
            _validate_mtls(b"fake", config)
    assert exc.value.status_code == 401
    assert "unavailable" in exc.value.detail.lower()


def test_validate_es256_jwt_pyjwt_import_error():
    """_validate_es256_jwt raises 401 when pyjwt is not installed."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_es256_jwt, AuthConfig
    from fastapi import HTTPException
    from unittest.mock import patch

    import builtins as _blt

    _orig = _blt.__import__

    def _block_jwt(name, *args, **kwargs):
        if name == "jwt":
            raise ImportError("No module named 'jwt'")
        return _orig(name, *args, **kwargs)

    config = AuthConfig(jwks_url="https://example.com/jwks")
    with patch("builtins.__import__", side_effect=_block_jwt):
        with pytest.raises(HTTPException) as exc:
            _validate_es256_jwt("some.token.here", config)
    assert exc.value.status_code == 401
    assert "unavailable" in exc.value.detail.lower()


def test_validate_es256_jwt_generic_decode_error():
    """_validate_es256_jwt raises 401 on a non-JWT-specific decode exception."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_es256_jwt, AuthConfig
    from fastapi import HTTPException
    from unittest.mock import patch, MagicMock

    import jwt as _jwt_module

    mock_client = MagicMock()
    mock_client.get_signing_key_from_jwt.return_value = MagicMock(key="fake-key")

    config = AuthConfig(jwks_url="https://example.com/jwks")
    with patch("jwt.PyJWKClient", return_value=mock_client):
        with patch("jwt.decode", side_effect=RuntimeError("unexpected crypto error")):
            with pytest.raises(HTTPException) as exc:
                _validate_es256_jwt("valid.token.format", config)
    assert exc.value.status_code == 401
    assert "validation failed" in exc.value.detail.lower()


def test_validate_es256_jwt_empty_sub():
    """_validate_es256_jwt raises 401 when sub claim is empty."""
    from src.protocols.runtime.compliance.admissibility.auth import _validate_es256_jwt, AuthConfig
    from fastapi import HTTPException
    from unittest.mock import patch, MagicMock
    from cryptography.hazmat.primitives.asymmetric import ec
    import time
    import jwt as _jwt_module

    key = ec.generate_private_key(ec.SECP256R1())
    now = int(time.time())

    jwk_dict = json.loads(
        _jwt_module.algorithms.ECAlgorithm(_jwt_module.algorithms.ECAlgorithm.SHA256).to_jwk(
            key.public_key()
        )
    )
    jwk_dict["kid"] = "test-kid"
    jwk_dict["use"] = "sig"
    jwk_dict["alg"] = "ES256"
    pyjwk = _jwt_module.PyJWK.from_json(json.dumps(jwk_dict))

    token = _jwt_module.encode(
        {"sub": "", "iat": now, "exp": now + 600, "aud": "obexgate"},
        key,
        algorithm="ES256",
        headers={"kid": "test-kid"},
    )

    mock_client = MagicMock()
    mock_client.get_signing_key_from_jwt.return_value = pyjwk

    config = AuthConfig(jwks_url="https://example.com/jwks")
    with patch("jwt.PyJWKClient", return_value=mock_client):
        with pytest.raises(HTTPException) as exc:
            _validate_es256_jwt(token, config)
    assert exc.value.status_code == 401
    assert "sub" in exc.value.detail.lower()
