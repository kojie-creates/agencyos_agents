"""WQ-SEC-004 — Dynamic admissibility ingestion route.

REQ-SEC-004-001: POST /v1/admissibility/action returns 200 / 401 / 422 / 503 / 409.
REQ-SEC-004-002: SignedVerdict carries Ed25519 signature; signature_mldsa is
                 present-but-empty with explicit deferral comment.
REQ-SEC-004-003: JWKS endpoint exposes the witness public key.

Consumer-side mounting is deferred to WQ-SEC-013 (no unified governance app
exists today — 23 separate FastAPI() instances; see design doc §6.5).
Convention follows runtime/dashboard_api/router.py:20 (APIRouter with prefix);
tests instantiate FastAPI() locally and call app.include_router(router).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field

from src.protocols.runtime.compliance.admissibility import event_emission, pipeline_adapter, witness_keys
from src.protocols.runtime.compliance.admissibility.auth import CallingSystemAuth


router = APIRouter(prefix="/v1/admissibility")


# Module-level keypair singleton; bootstrapped on first request.
_private_key = None
_public_key = None
_mldsa_private_key = None
_mldsa_public_key = None

# Always-deny calling-system allowlist (per architect packet §SCOPE LOCK:
# "Always-deny for unknown calling systems. Skip the full authentication
# admit flow."). The dev allowlist exists only so the smoke test can hit
# the 200 path; WQ-SEC-011 replaces this with real mTLS + ES256 JWT auth.
# WQ-SEC-011: _KNOWN_CALLING_SYSTEMS replaced by CallingSystemAuth in auth.py.
# Kept as empty frozenset for import compatibility (removed when SEC-005
# lands and both tickets' changes settle).
_KNOWN_CALLING_SYSTEMS: frozenset[str] = frozenset()

# WQ-SEC-011: module-level auth singleton; loads config from env.
_auth = CallingSystemAuth()

# Idempotency cache: (calling_system_id, idempotency_key) -> request body dict.
# Replay of the same body returns the cached verdict; differing body returns 409.
_idempotency_cache: Dict[tuple, Dict[str, Any]] = {}


def _ensure_keys():
    global _private_key, _public_key, _mldsa_private_key, _mldsa_public_key
    if _private_key is None:
        (
            _private_key,
            _public_key,
            _mldsa_private_key,
            _mldsa_public_key,
        ) = witness_keys.bootstrap_keypair()
    return _private_key, _public_key, _mldsa_private_key, _mldsa_public_key


class ActionRequest(BaseModel):
    """ActionRequest per design doc §2.2 (verbatim field set)."""

    action_type: str = Field(..., description="tool_call | decision | generation")
    agent_identity: str
    calling_system_id: str
    context_window_hash: str
    decision_claim: Dict[str, Any]
    requested_at: str
    idempotency_key: str


class SignedVerdict(BaseModel):
    """SignedVerdict per design doc §2.2 (verbatim field set)."""

    verdict: str
    ledger_index: int
    witness_key_id: str
    signed_at: str
    payload_hash: str
    signature_ed25519: str
    # WQ-SEC-005: ML-DSA dual-sign deferred. Field present-but-empty per packet step 2.
    signature_mldsa: str
    sampling_rate_applied: str
    revoked_key_ids: list[str] = Field(default_factory=list)


@router.post("/action")
def submit_action(
    body: ActionRequest,
    request: Request,
    x_calling_system_id: Optional[str] = Header(default=None, alias="X-Calling-System-Id"),
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    authenticated_system_id: str = Depends(_auth),
) -> SignedVerdict:
    """POST /v1/admissibility/action — dynamic admissibility path (smoke)."""
    # Cross-validate: body field and header (if present) must match
    # the auth-derived identity.
    caller = authenticated_system_id
    if body.calling_system_id != caller:
        raise HTTPException(status_code=401, detail="body.calling_system_id does not match authenticated identity")
    if x_calling_system_id and x_calling_system_id != caller:
        raise HTTPException(status_code=401, detail="X-Calling-System-Id does not match authenticated identity")

    cache_key = (caller, body.idempotency_key)
    if cache_key in _idempotency_cache:
        cached_body, cached_verdict = _idempotency_cache[cache_key]
        if cached_body != body.model_dump():
            raise HTTPException(status_code=409, detail="idempotency body mismatch")
        return SignedVerdict(**cached_verdict)

    try:
        private_key, _public, mldsa_private_key, _mldsa_public = _ensure_keys()
    except Exception as exc:  # pragma: no cover - exercised only on disk failure
        raise HTTPException(status_code=503, detail=f"witness key bootstrap failed: {exc}")

    verdict_obj = pipeline_adapter.evaluate(
        action_type=body.action_type,
        calling_system_id=caller,
    )

    sampling_rate_applied = "1.0000"  # always-deny path -> 100% sampling per §2.6 probation floor
    signed_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    # Step 1: write to ledger to obtain ledger_index (event_id).
    trace_id = f"dynamic-{caller}-{body.idempotency_key}"

    canonical_for_hash = witness_keys.canonicalise(
        {
            "action_hash": witness_keys.payload_hash(
                witness_keys.canonicalise(body.model_dump())
            ),
            "admissibility_verdict": verdict_obj.verdict,
            "sampling_rate_applied": sampling_rate_applied,
            "signed_at": signed_at,
            "witness_key_id": witness_keys.WITNESS_KEY_ID,
        }
    )
    p_hash = witness_keys.payload_hash(canonical_for_hash)

    try:
        event_id = event_emission.emit_dynamic_action_event(
            trace_id=trace_id,
            verdict=verdict_obj.verdict,
            payload_hash=p_hash,
            witness_key_id=witness_keys.WITNESS_KEY_ID,
            calling_system_id=caller,
            idempotency_key=body.idempotency_key,
        )
    except Exception as exc:  # pragma: no cover - exercised only on ledger failure
        raise HTTPException(status_code=503, detail=f"ledger unreachable: {exc}")

    signature_ed25519 = witness_keys.sign(private_key, canonical_for_hash)
    signature_mldsa = witness_keys.sign_mldsa(mldsa_private_key, canonical_for_hash)

    verdict_dict = {
        "verdict": verdict_obj.verdict,
        "ledger_index": int.from_bytes(event_id.encode("utf-8")[:8], "big"),
        "witness_key_id": witness_keys.WITNESS_KEY_ID,
        "signed_at": signed_at,
        "payload_hash": p_hash,
        "signature_ed25519": signature_ed25519,
        "signature_mldsa": signature_mldsa,
        "sampling_rate_applied": sampling_rate_applied,
        "revoked_key_ids": [],
    }
    _idempotency_cache[cache_key] = (body.model_dump(), verdict_dict)
    return SignedVerdict(**verdict_dict)


@router.get("/jwks")
def get_jwks() -> Dict[str, Any]:
    """GET /v1/admissibility/jwks — public Ed25519 key in JWKS format."""
    _priv, public, _mpriv, mldsa_public = _ensure_keys()
    return witness_keys.jwks(public, mldsa_public)
