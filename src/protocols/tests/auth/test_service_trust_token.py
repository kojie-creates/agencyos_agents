"""WQ-UNI-3039 — service-trust HMAC token primitives.

Strict 100% coverage of ``runtime.auth.service_trust``: mint/verify
round-trip, every threat-model branch (T1, T2, T4, T6, T7), every error
code (invalid_trust_token / expired / replayed / org_id_mismatch /
scope_denied / unknown_org is verified at the FastAPI integration layer),
and the nonce-LRU eviction paths (TTL + capacity).
"""
from __future__ import annotations

import time

import pytest

from src.protocols.runtime.auth.service_trust import (
    NonceCache,
    VerifyFailure,
    canonical_payload,
    mint_trust_token,
    parse_secrets,
    verify_trust_token,
)

SECRET = b"x" * 32
SECRET2 = b"y" * 32


def _verify(token, **overrides):
    defaults = dict(
        token=token,
        secrets_list=[SECRET],
        required_scope="submit",
        expected_org_id="org-A",
        nonce_cache=NonceCache(),
    )
    defaults.update(overrides)
    return verify_trust_token(**defaults)


# ── Round-trip ────────────────────────────────────────────────────────────
def test_mint_and_verify_roundtrip():
    tok = mint_trust_token(secret=SECRET, org_id="org-A", scope="submit")
    r = _verify(tok)
    assert r.ok
    assert r.asserted_org_id == "org-A"
    assert r.secret_index == 0
    assert r.failure_reason is None
    assert len(r.nonce_hex) == 32


def test_mint_explicit_timestamp_and_nonce():
    tok = mint_trust_token(
        secret=SECRET, org_id="org-A", scope="submit",
        timestamp_ms=1700000000000, nonce=b"\xaa" * 16,
    )
    assert tok.startswith("v1.")
    r = _verify(tok, now_ms=1700000000000)
    assert r.ok and r.nonce_hex == "aa" * 16


def test_mint_validates_inputs():
    with pytest.raises(ValueError):
        mint_trust_token(secret=SECRET, org_id="", scope="submit")
    with pytest.raises(ValueError):
        mint_trust_token(secret=SECRET, org_id="org-A", scope="")
    with pytest.raises(ValueError):
        mint_trust_token(secret=b"", org_id="org-A", scope="submit")


def test_mint_accepts_str_secret():
    tok = mint_trust_token(secret="x" * 32, org_id="org-A", scope="submit")
    assert _verify(tok).ok


# ── Tamper detection (every payload field) ────────────────────────────────
def test_tamper_signature():
    tok = mint_trust_token(secret=SECRET, org_id="org-A", scope="submit")
    parts = tok.split(".")
    parts[-1] = "AAAA"  # mutated b64 sig
    r = _verify(".".join(parts))
    assert not r.ok and r.failure_reason == VerifyFailure.INVALID_TRUST_TOKEN


def test_tamper_timestamp_b64():
    tok = mint_trust_token(secret=SECRET, org_id="org-A", scope="submit")
    parts = tok.split(".")
    parts[1] = "AAAA"  # arbitrary new timestamp encoding
    r = _verify(".".join(parts))
    assert not r.ok and r.failure_reason == VerifyFailure.INVALID_TRUST_TOKEN


def test_tamper_org_id():
    tok = mint_trust_token(secret=SECRET, org_id="org-A", scope="submit")
    parts = tok.split(".")
    # Replace the encoded org_id with valid b64 of "org-B"; HMAC won't match.
    import base64
    parts[3] = base64.urlsafe_b64encode(b"org-B").rstrip(b"=").decode()
    r = _verify(".".join(parts))
    assert not r.ok and r.failure_reason == VerifyFailure.INVALID_TRUST_TOKEN


def test_tamper_scope():
    tok = mint_trust_token(secret=SECRET, org_id="org-A", scope="submit")
    parts = tok.split(".")
    import base64
    parts[4] = base64.urlsafe_b64encode(b"admin").rstrip(b"=").decode()
    r = _verify(".".join(parts))
    assert not r.ok and r.failure_reason == VerifyFailure.INVALID_TRUST_TOKEN


def test_tamper_nonce():
    tok = mint_trust_token(secret=SECRET, org_id="org-A", scope="submit")
    parts = tok.split(".")
    import base64
    parts[2] = base64.urlsafe_b64encode(("ee" * 16).encode()).rstrip(b"=").decode()
    r = _verify(".".join(parts))
    assert not r.ok and r.failure_reason == VerifyFailure.INVALID_TRUST_TOKEN


# ── Malformed token shapes ────────────────────────────────────────────────
def test_malformed_wrong_part_count():
    r = _verify("v1.aaa.bbb")
    assert r.failure_reason == VerifyFailure.INVALID_TRUST_TOKEN


def test_malformed_wrong_version():
    tok = mint_trust_token(secret=SECRET, org_id="org-A", scope="submit")
    parts = tok.split(".")
    parts[0] = "v2"
    r = _verify(".".join(parts))
    assert r.failure_reason == VerifyFailure.INVALID_TRUST_TOKEN


def test_malformed_non_int_timestamp():
    import base64
    tok = mint_trust_token(secret=SECRET, org_id="org-A", scope="submit")
    parts = tok.split(".")
    parts[1] = base64.urlsafe_b64encode(b"not-a-number").rstrip(b"=").decode()
    r = _verify(".".join(parts))
    assert r.failure_reason == VerifyFailure.INVALID_TRUST_TOKEN


def test_malformed_nonce_wrong_length():
    import base64
    tok = mint_trust_token(secret=SECRET, org_id="org-A", scope="submit")
    parts = tok.split(".")
    parts[2] = base64.urlsafe_b64encode(b"abcd").rstrip(b"=").decode()
    r = _verify(".".join(parts))
    assert r.failure_reason == VerifyFailure.INVALID_TRUST_TOKEN


def test_malformed_nonce_non_hex():
    import base64
    tok = mint_trust_token(secret=SECRET, org_id="org-A", scope="submit")
    parts = tok.split(".")
    parts[2] = base64.urlsafe_b64encode(("zz" * 16).encode()).rstrip(b"=").decode()
    r = _verify(".".join(parts))
    assert r.failure_reason == VerifyFailure.INVALID_TRUST_TOKEN


def test_malformed_org_id_non_utf8():
    import base64
    tok = mint_trust_token(secret=SECRET, org_id="org-A", scope="submit")
    parts = tok.split(".")
    parts[3] = base64.urlsafe_b64encode(b"\xff\xfe\xfd").rstrip(b"=").decode()
    r = _verify(".".join(parts))
    assert r.failure_reason == VerifyFailure.INVALID_TRUST_TOKEN


def test_empty_token():
    r = _verify("")
    assert r.failure_reason == VerifyFailure.INVALID_TRUST_TOKEN


def test_empty_secrets_list_is_invalid():
    tok = mint_trust_token(secret=SECRET, org_id="org-A", scope="submit")
    r = _verify(tok, secrets_list=[])
    assert r.failure_reason == VerifyFailure.INVALID_TRUST_TOKEN


# ── Replay (T4) ───────────────────────────────────────────────────────────
def test_replay_within_window():
    tok = mint_trust_token(secret=SECRET, org_id="org-A", scope="submit")
    cache = NonceCache()
    r1 = verify_trust_token(
        token=tok, secrets_list=[SECRET], required_scope="submit",
        expected_org_id="org-A", nonce_cache=cache,
    )
    r2 = verify_trust_token(
        token=tok, secrets_list=[SECRET], required_scope="submit",
        expected_org_id="org-A", nonce_cache=cache,
    )
    assert r1.ok
    assert not r2.ok and r2.failure_reason == VerifyFailure.REPLAYED_NONCE


def test_expired_outside_window():
    tok = mint_trust_token(
        secret=SECRET, org_id="org-A", scope="submit",
        timestamp_ms=int(time.time() * 1000) - 120_000,
    )
    r = _verify(tok)
    assert r.failure_reason == VerifyFailure.EXPIRED_TRUST_TOKEN


def test_future_outside_window():
    tok = mint_trust_token(
        secret=SECRET, org_id="org-A", scope="submit",
        timestamp_ms=int(time.time() * 1000) + 120_000,
    )
    r = _verify(tok)
    assert r.failure_reason == VerifyFailure.EXPIRED_TRUST_TOKEN


# ── Org-id mismatch (T1) ──────────────────────────────────────────────────
def test_org_id_mismatch():
    tok = mint_trust_token(secret=SECRET, org_id="org-A", scope="submit")
    r = _verify(tok, expected_org_id="org-B")
    assert r.failure_reason == VerifyFailure.ORG_ID_MISMATCH
    assert r.secret_index == 0  # signature still verified


def test_empty_expected_org_id_skips_mismatch_check():
    tok = mint_trust_token(secret=SECRET, org_id="org-A", scope="submit")
    r = _verify(tok, expected_org_id="")
    assert r.ok


# ── Scope binding (T7) ────────────────────────────────────────────────────
def test_scope_denied():
    tok = mint_trust_token(secret=SECRET, org_id="org-A", scope="submit")
    r = _verify(tok, required_scope="admin")
    assert r.failure_reason == VerifyFailure.SCOPE_DENIED


# ── Rotation (T6) ─────────────────────────────────────────────────────────
def test_rotation_first_secret_matches():
    tok = mint_trust_token(secret=SECRET, org_id="org-A", scope="submit")
    r = _verify(tok, secrets_list=[SECRET, SECRET2])
    assert r.ok and r.secret_index == 0


def test_rotation_second_secret_matches():
    tok = mint_trust_token(secret=SECRET2, org_id="org-A", scope="submit")
    r = _verify(tok, secrets_list=[SECRET, SECRET2])
    assert r.ok and r.secret_index == 1


def test_rotation_no_match():
    tok = mint_trust_token(secret=SECRET, org_id="org-A", scope="submit")
    r = _verify(tok, secrets_list=[SECRET2])
    assert r.failure_reason == VerifyFailure.INVALID_TRUST_TOKEN


# ── parse_secrets ─────────────────────────────────────────────────────────
def test_parse_secrets_single():
    assert parse_secrets("abc") == [b"abc"]


def test_parse_secrets_pair():
    assert parse_secrets("new,old") == [b"new", b"old"]


def test_parse_secrets_strips_whitespace_and_empties():
    assert parse_secrets("  a , , b ") == [b"a", b"b"]


def test_parse_secrets_empty():
    assert parse_secrets("") == []


# ── Canonical payload ─────────────────────────────────────────────────────
def test_canonical_payload_shape():
    p = canonical_payload(timestamp_ms=1, nonce_hex="ab", org_id="o", scope="s")
    assert p == b"v1\n1\nab\no\ns"


# ── NonceCache TTL + capacity ─────────────────────────────────────────────
def test_nonce_cache_ttl_eviction():
    cache = NonceCache(capacity=10, ttl_s=60)
    assert cache.check_and_insert("aa", now_monotonic=0.0)
    # Insert a fresher nonce to trigger TTL pass over earlier entries.
    assert cache.check_and_insert("bb", now_monotonic=120.0)
    # Now "aa" has been evicted by TTL — re-insert succeeds.
    assert cache.check_and_insert("aa", now_monotonic=120.0)


def test_nonce_cache_capacity_eviction():
    cache = NonceCache(capacity=2, ttl_s=600)
    assert cache.check_and_insert("a", now_monotonic=0.0)
    assert cache.check_and_insert("b", now_monotonic=0.0)
    assert cache.check_and_insert("c", now_monotonic=0.0)  # evicts "a"
    assert cache.check_and_insert("a", now_monotonic=0.0)  # "a" no longer in cache


def test_nonce_cache_replay_blocked():
    cache = NonceCache()
    assert cache.check_and_insert("zz")
    assert not cache.check_and_insert("zz")


def test_nonce_cache_default_now_monotonic():
    cache = NonceCache()
    # Don't pass now_monotonic — exercises the time.monotonic() default.
    assert cache.check_and_insert("default-now")
