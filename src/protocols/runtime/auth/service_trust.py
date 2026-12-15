"""Service-trust HMAC token primitives — WQ-UNI-3039.

Pure stdlib mint/verify helpers shared between the dashboard process
(`dashboard/server.py` mint side) and the FastAPI :8010 process
(`tools/mcp/server/main.py` verify side). No I/O, no global state
beyond the per-process nonce LRU; trivially unit-testable per architect
design §6 #3.

Token format (architect design §3, verbatim):

    X-Service-Trust: v1.<b64u(ts_ms)>.<b64u(nonce_hex)>.<b64u(org_id)>.<b64u(scope)>.<b64u(hmac_sha256)>

HMAC payload (newline-joined, no trailing newline):

    v1\\n<ts_ms>\\n<nonce_hex>\\n<asserted_org_id>\\n<scope>

Two-secret rotation: secrets list parsed from
``EVF_UPLOAD_TRUST_SECRET=current[,previous]`` at the call site; verify
tries each in order and returns the matching ``secret_index``.

Replay defence: process-local LRU bounded by capacity 4096 + per-entry
TTL 300s. Production deployments MUST run single-worker uvicorn until
horizontal scale demands a shared store (architect design §6 #6).
"""
from __future__ import annotations

import base64
import hmac
import hashlib
import secrets as _secrets
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Iterable, Optional

# ── Token format constants ─────────────────────────────────────────────────
TOKEN_VERSION = "v1"
CLOCK_SKEW_MS = 60_000
NONCE_LRU_CAPACITY = 4096
NONCE_LRU_TTL_S = 300
NONCE_BYTES = 16  # 128-bit nonce per design §2 T4


# ── Failure reasons (architect design §6 #7) ───────────────────────────────
class VerifyFailure:
    INVALID_TRUST_TOKEN = "invalid_trust_token"
    EXPIRED_TRUST_TOKEN = "expired_trust_token"
    REPLAYED_NONCE = "replayed_nonce"
    UNKNOWN_ORG = "unknown_org"
    SCOPE_DENIED = "scope_denied"
    AMBIGUOUS_CREDENTIAL = "ambiguous_credential"
    ORG_ID_MISMATCH = "org_id_mismatch"
    MTLS_REQUIRED = "mtls_required"
    MTLS_INVALID_CLIENT = "mtls_invalid_client"


# ── b64url helpers (no padding) ────────────────────────────────────────────
def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_decode(s: str) -> bytes:
    pad = "=" * ((4 - len(s) % 4) % 4)
    return base64.urlsafe_b64decode(s + pad)


# ── Canonicalization (mint + verify must be identical) ─────────────────────
def canonical_payload(*, timestamp_ms: int, nonce_hex: str, org_id: str, scope: str) -> bytes:
    """Compute the bytes that get HMAC-signed.

    Newline-joined, no trailing newline. version-pinned to ``v1``.
    """
    return (
        f"{TOKEN_VERSION}\n{int(timestamp_ms)}\n{nonce_hex}\n{org_id}\n{scope}"
    ).encode("utf-8")


def _hmac_sha256(secret: bytes, payload: bytes) -> bytes:
    return hmac.new(secret, payload, hashlib.sha256).digest()


def _coerce_secret(secret: str | bytes) -> bytes:
    return secret.encode("utf-8") if isinstance(secret, str) else secret


# ── Mint (dashboard side) ──────────────────────────────────────────────────
def mint_trust_token(
    *,
    secret: str | bytes,
    org_id: str,
    scope: str,
    timestamp_ms: Optional[int] = None,
    nonce: Optional[bytes] = None,
) -> str:
    """Produce a v1 service-trust token.

    Pure: no I/O. ``timestamp_ms`` and ``nonce`` are exposed for unit tests
    so deterministic vectors can be asserted; production callers omit both
    and let the helper supply ``time.time()*1000`` and ``secrets.token_bytes``.
    """
    if not org_id:
        raise ValueError("org_id required")
    if not scope:
        raise ValueError("scope required")
    secret_bytes = _coerce_secret(secret)
    if not secret_bytes:
        raise ValueError("secret required")

    ts_ms = int(timestamp_ms if timestamp_ms is not None else time.time() * 1000)
    nonce_bytes = nonce if nonce is not None else _secrets.token_bytes(NONCE_BYTES)
    nonce_hex = nonce_bytes.hex()

    payload = canonical_payload(
        timestamp_ms=ts_ms, nonce_hex=nonce_hex, org_id=org_id, scope=scope
    )
    sig = _hmac_sha256(secret_bytes, payload)

    return ".".join((
        TOKEN_VERSION,
        _b64u_encode(str(ts_ms).encode("ascii")),
        _b64u_encode(nonce_hex.encode("ascii")),
        _b64u_encode(org_id.encode("utf-8")),
        _b64u_encode(scope.encode("utf-8")),
        _b64u_encode(sig),
    ))


# ── Nonce LRU (verify side) ────────────────────────────────────────────────
@dataclass
class _NonceEntry:
    inserted_monotonic: float


class NonceCache:
    """Process-local replay defence. Bounded LRU + per-entry TTL.

    Lookup is O(1) via ``OrderedDict``. Single ``threading.Lock`` covers
    insert / evict / lookup since FastAPI may dispatch sync deps from a
    threadpool. Production must run single-worker uvicorn (architect §6 #6).
    """

    def __init__(self, *, capacity: int = NONCE_LRU_CAPACITY, ttl_s: int = NONCE_LRU_TTL_S):
        self._capacity = capacity
        self._ttl_s = ttl_s
        self._items: "OrderedDict[str, _NonceEntry]" = OrderedDict()
        self._lock = threading.Lock()

    def _evict_expired(self, now_monotonic: float) -> None:
        # Pop oldest entries while expired. Items inserted in monotonic
        # order so leading entries are oldest.
        cutoff = now_monotonic - self._ttl_s
        while self._items:
            _k, entry = next(iter(self._items.items()))
            if entry.inserted_monotonic >= cutoff:
                break
            self._items.popitem(last=False)

    def check_and_insert(self, nonce_hex: str, *, now_monotonic: Optional[float] = None) -> bool:
        """Return True if the nonce is fresh (and is now reserved); False if replayed."""
        t = now_monotonic if now_monotonic is not None else time.monotonic()
        with self._lock:
            self._evict_expired(t)
            if nonce_hex in self._items:
                return False
            self._items[nonce_hex] = _NonceEntry(inserted_monotonic=t)
            # Bound capacity (LRU eviction of oldest insert).
            while len(self._items) > self._capacity:
                self._items.popitem(last=False)
            return True


# ── Verify (FastAPI side) ──────────────────────────────────────────────────
@dataclass
class VerifyResult:
    ok: bool
    asserted_org_id: Optional[str] = None
    nonce_hex: Optional[str] = None
    secret_index: Optional[int] = None
    failure_reason: Optional[str] = None


def parse_secrets(env_value: str) -> list[bytes]:
    """Parse ``EVF_UPLOAD_TRUST_SECRET=current[,previous]`` into ordered bytes list.

    Empty / missing / all-whitespace entries are dropped. Returns ``[]`` if
    the env value is empty — caller decides whether absence is a config
    error or a feature flag.
    """
    if not env_value:
        return []
    return [s.encode("utf-8") for s in (p.strip() for p in env_value.split(",")) if s]


def verify_trust_token(
    *,
    token: str,
    secrets_list: Iterable[bytes],
    required_scope: str,
    expected_org_id: str,
    nonce_cache: NonceCache,
    now_ms: Optional[int] = None,
    clock_skew_ms: int = CLOCK_SKEW_MS,
) -> VerifyResult:
    """Verify a service-trust token end-to-end.

    Order of checks (each yields a distinct ``failure_reason`` for audit):
      1. Token shape parse → invalid_trust_token
      2. HMAC over secrets list → invalid_trust_token (constant-time compare)
      3. Asserted org_id matches the X-Original-Org-Id expectation → org_id_mismatch
      4. Scope matches required → scope_denied
      5. Timestamp within ±clock_skew_ms → expired_trust_token
      6. Nonce not replayed → replayed_nonce
    """
    secrets_seq = list(secrets_list)
    if not token or not secrets_seq:
        return VerifyResult(ok=False, failure_reason=VerifyFailure.INVALID_TRUST_TOKEN)

    parts = token.split(".")
    if len(parts) != 6 or parts[0] != TOKEN_VERSION:
        return VerifyResult(ok=False, failure_reason=VerifyFailure.INVALID_TRUST_TOKEN)

    try:
        ts_ms_raw = _b64u_decode(parts[1]).decode("ascii")
        nonce_hex_raw = _b64u_decode(parts[2]).decode("ascii")
        org_id_raw = _b64u_decode(parts[3]).decode("utf-8")
        scope_raw = _b64u_decode(parts[4]).decode("utf-8")
        sig_raw = _b64u_decode(parts[5])
        ts_ms = int(ts_ms_raw)
    except (ValueError, UnicodeDecodeError):
        return VerifyResult(ok=False, failure_reason=VerifyFailure.INVALID_TRUST_TOKEN)

    # Validate nonce hex shape (must be 32 hex chars for 16 bytes).
    if len(nonce_hex_raw) != NONCE_BYTES * 2:
        return VerifyResult(ok=False, failure_reason=VerifyFailure.INVALID_TRUST_TOKEN)
    try:
        bytes.fromhex(nonce_hex_raw)
    except ValueError:
        return VerifyResult(ok=False, failure_reason=VerifyFailure.INVALID_TRUST_TOKEN)

    payload = canonical_payload(
        timestamp_ms=ts_ms, nonce_hex=nonce_hex_raw, org_id=org_id_raw, scope=scope_raw
    )

    matched_index: Optional[int] = None
    for idx, secret in enumerate(secrets_seq):
        expected_sig = _hmac_sha256(secret, payload)
        if hmac.compare_digest(expected_sig, sig_raw):
            matched_index = idx
            break
    if matched_index is None:
        return VerifyResult(
            ok=False, asserted_org_id=org_id_raw, nonce_hex=nonce_hex_raw,
            failure_reason=VerifyFailure.INVALID_TRUST_TOKEN,
        )

    # Token is signed by a trusted secret. Now check semantic invariants.
    if expected_org_id and org_id_raw != expected_org_id:
        return VerifyResult(
            ok=False, asserted_org_id=org_id_raw, nonce_hex=nonce_hex_raw,
            secret_index=matched_index,
            failure_reason=VerifyFailure.ORG_ID_MISMATCH,
        )

    if scope_raw != required_scope:
        return VerifyResult(
            ok=False, asserted_org_id=org_id_raw, nonce_hex=nonce_hex_raw,
            secret_index=matched_index,
            failure_reason=VerifyFailure.SCOPE_DENIED,
        )

    now = now_ms if now_ms is not None else int(time.time() * 1000)
    if abs(now - ts_ms) > clock_skew_ms:
        return VerifyResult(
            ok=False, asserted_org_id=org_id_raw, nonce_hex=nonce_hex_raw,
            secret_index=matched_index,
            failure_reason=VerifyFailure.EXPIRED_TRUST_TOKEN,
        )

    if not nonce_cache.check_and_insert(nonce_hex_raw):
        return VerifyResult(
            ok=False, asserted_org_id=org_id_raw, nonce_hex=nonce_hex_raw,
            secret_index=matched_index,
            failure_reason=VerifyFailure.REPLAYED_NONCE,
        )

    return VerifyResult(
        ok=True, asserted_org_id=org_id_raw, nonce_hex=nonce_hex_raw,
        secret_index=matched_index, failure_reason=None,
    )
