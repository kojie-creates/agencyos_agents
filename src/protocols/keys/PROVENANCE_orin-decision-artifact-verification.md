# Provenance — orin-decision-artifact-verification.pub

**Key (current):** `bd065911476b07e1c51e8b94696dfb86752117f5d71528cb16fe6b61519bc1f0`
**Established:** 2026-06-16, WQ-SEC-KEY-01 (architectural-review approved).

## Why this key exists
A fresh Ed25519 keypair was generated to resolve a key-identity integrity
discrepancy found during WQ-PROOF-04:

- The previously-committed authority pub (`1147b2c6...`) was a **stale placeholder**:
  referenced nowhere in the repo, added in a bulk "project completion of 392 tickets"
  commit (no key ceremony), and **never verified against by any real signature** — the
  only test touching it (`test_wq293_trust_model.py`) mocks `verify_signature` and swaps
  a temp key.
- The signing seed loaded from `.env` at the time derived a THIRD pub (`dc702672...`)
  that matched neither committed key.

Rather than bless either orphaned identity, WQ-SEC-KEY-01 minted a fresh keypair with
deliberate provenance (this note). The signing seed lives in `.env`
(`ORIN_DECISION_ARTIFACT_SIGNING_KEY`, gitignored — NEVER committed) and is escrowed
by the operator. Only this public verify key is committed.

## Coherence guarantee
`runtime/decision_artifact/test_wq_sec_key_01_signing_authority.py` signs real bytes
with the active `.env` seed via the shipped `_sign_bytes` and verifies the signature
against THIS committed pub via the shipped `_load_verification_key` — no mocks, no temp
key. It passes only when seed and committed pub are a coherent pair. This is the
real-signature verification that never existed before.

## Supersedes
- `1147b2c6...` (stale committed placeholder)
- `dc702672...` (orphaned .env seed identity, replaced)

## Related
- Regulator verification key `context/keys/orin-regulator-proof-verification.pub`
  (`452bf943...`) is a SEPARATE authority — intentionally distinct, not affected.
- Unblocks WQ-PROOF-04 (proof bundle can now verify against the published authority).
