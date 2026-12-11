# coding: utf-8
"""WQ-SEC-KEY-01 — signing-key <-> committed-authority-pub coherence.

The latent bug this guards: nothing in the codebase ever verified a REAL
Ed25519 signature against the committed verification key
(context/keys/orin-decision-artifact-verification.pub). The pre-existing
trust-model test mocks verify_signature and swaps a temp key, so a stale
committed pub went undetected for a signing seed it did not match.

This test signs real bytes with the ACTIVE signing seed
(ORIN_DECISION_ARTIFACT_SIGNING_KEY, loaded from the environment / .env) using
the SHIPPED signing primitive, then verifies the signature against the REAL
committed pub loaded by the SHIPPED verifier loader — no mocks, no temp key.
It PASSES only when the active signing seed and the committed authority pub are
a coherent keypair. That is exactly the invariant WQ-SEC-KEY-01 establishes.
"""
from __future__ import annotations

import os
import unittest

from src.protocols.runtime.decision_artifact.generator import _sign_bytes, _get_signing_key_seed
from src.protocols.runtime.decision_artifact.verifier import _load_verification_key


class TestSigningAuthorityCoherence(unittest.TestCase):
    def setUp(self):
        if not os.environ.get("ORIN_DECISION_ARTIFACT_SIGNING_KEY"):
            self.skipTest(
                "ORIN_DECISION_ARTIFACT_SIGNING_KEY not set in environment; "
                "this coherence check requires the live signing seed."
            )

    def test_active_seed_signature_verifies_against_committed_pub(self):
        import nacl.signing
        import nacl.exceptions

        seed = _get_signing_key_seed()                 # shipped seed loader
        committed_pub = _load_verification_key()        # shipped pub loader (committed)

        message = b"wq-sec-key-01 coherence: active seed vs committed authority pub"
        signature, signer_pub = _sign_bytes(message, seed)  # shipped signing primitive

        # The signer's derived pub MUST equal the committed authority pub.
        self.assertEqual(
            signer_pub,
            committed_pub,
            "active signing seed derives a different pub than the committed "
            "authority key — they are NOT a coherent keypair (the WQ-SEC-KEY-01 bug).",
        )

        # And the signature MUST verify against the committed pub (no mock).
        verify_key = nacl.signing.VerifyKey(committed_pub)
        try:
            verify_key.verify(message, signature)
        except nacl.exceptions.CryptoError as exc:  # pragma: no cover - asserted below
            self.fail(f"signature did not verify against committed pub: {exc}")

    def test_committed_pub_is_loadable_32_bytes(self):
        key = _load_verification_key()
        self.assertEqual(len(key), 32, "committed verification pub must be 32 bytes")


if __name__ == "__main__":
    unittest.main()
