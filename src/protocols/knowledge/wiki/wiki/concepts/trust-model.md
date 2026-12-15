# Trust Model — WQ-293

## Overview

Decision artifacts are signed by the InnerLight system using Ed25519 asymmetric cryptography. The trust model is intentionally minimal: no external KMS, no PKI hierarchy, no certificate chains. Verification requires only the verification public key.

## Signing Authority

- **System authority** (`orin-system`): The single root signing authority for all decision artifacts.
- **Key identifier** (`orin-decision-artifact-key-2026`): Identifies the active signing key. Carried in `key_id` field of every artifact for key selection during verification.

## Key Pairs

| Key ID | Authority | Public Key Location | Status |
|--------|-----------|---------------------|--------|
| `orin-decision-artifact-key-2026` | `orin-system` | `context/keys/orin-decision-artifact-verification.pub` | Active |

The private key is held in the `ORIN_DECISION_ARTIFACT_SIGNING_KEY` environment variable (32-byte Ed25519 seed, Base16/hex encoded). It is never written to disk.

## Signature Standard

- **Algorithm**: Ed25519 (public-key signing, 32-byte key, 64-byte signature)
- **Hashing**: SHA-256 for all content hashes (`input_hash`, `trace_hash`, `content_hash`)
- **Canonical bytes**: Fields in declaration order, each terminated by a newline; nested dicts sorted by JSON canonicalization

## Artifact Trust Fields (WQ-293)

Every `CanonicalDecisionArtifact` carries two new fields:

| Field | Purpose |
|-------|---------|
| `issuer_id` | Identifies the signing authority (`orin-system`) |
| `key_id` | Identifies the specific signing key used to sign this artifact |

These fields allow verification to select the correct public key when multiple keys exist after rotation.

## Key Rotation

1. Generate a new seed: `openssl rand -hex 32`
2. Set `ORIN_DECISION_ARTIFACT_SIGNING_KEY` to the new seed
3. Restart the runtime — the new public key will be written on first artifact generation
4. Add the new `(key_id, public_key_path)` entry to the key registry (verified via `key_id` field)
5. The old key remains in `context/keys/` for historical artifact verification

**Backward compatibility**: Historical artifacts signed with an older key remain verifiable — the `key_id` field selects the correct public key from the registry. Old artifacts continue to pass integrity checks because `issuer_id` and `key_id` are part of the canonical bytes.

## Public Key Endpoint

`GET /api/trust/public-key`

Returns:
```json
{
  "key_id": "orin-decision-artifact-key-2026",
  "issuer_id": "orin-system",
  "algorithm": "Ed25519",
  "public_key": "<Base16-encoded public key>"
}
```

## Artifact Verification

Use the standalone script:
```
python -m tools.scripts.verify_artifact <path-to-artifact-json>
```

Or call the verifier directly:
```python
from runtime.decision_artifact.verifier import verify_artifact_dict
result = verify_artifact_dict(artifact_dict)
assert result.all_passed
```

## Constraints

- No external KMS in MVP
- No full PKI hierarchy
- Must remain simple and verifiable
- Key rotation must not invalidate historical artifacts
