---
authority: derived
source: raw/governance--contract_resolution_integrity.md
last_updated: 2026-04-05
---

# Contract Resolution Integrity (WQ-138)

A contract reference is only valid if it resolves to identical content independent of time and location. Any reference that does not resolve to content-identical material is a symbolic pointer with no governance authority. Contract versioning must be content-authoritative, not name-authoritative.

Source: `raw/governance--contract_resolution_integrity.md`

---

## Content-Addressed References

Every referenced admissibility contract must be identified by a content-addressed reference — a reference that includes a cryptographic hash of the contract's canonical content. Required algorithm: SHA-256 or stronger.

| Form | Acceptable |
|---|---|
| `contract_id` paired with `contract_hash` in proof artifact | Yes |
| Path to a versioned, immutable artifact with known hash | Yes |
| Named pointer without hash | No |
| Version string without hash | No |
| URL or path alone | No |

### Canonical Contract Reference Structure

```
contract_reference:
  contract_id:      string    # permanent identifier for this contract version
  contract_hash:    string    # SHA-256 hash of canonical contract content
  hash_algorithm:   string    # "sha256" or stronger
  content_path:     string    # canonical path to contract file at time of reference
  referenced_at:    ISO8601
```

All fields required. A reference without `contract_hash` is incomplete and must be rejected.

---

## Resolution Rule

A reference resolves successfully if and only if: the content at `content_path`, hashed with `hash_algorithm`, produces a value identical to `contract_hash`.

- Hash mismatch → `CONTRACT_CONTENT_MISMATCH`
- Content not accessible → `CONTRACT_NOT_RESOLVABLE`
- `contract_hash` absent → `CONTRACT_REFERENCE_INCOMPLETE`

### Immutability Requirement

Once a `contract_id` is issued and referenced in a proof, the contract content must not be modified or deleted. Changes require a new contract file with a new `contract_id` and `contract_hash`. The original must remain accessible for historical verification.

Mutable registries (where `contract_id` → content can be updated) are prohibited. Registries must be append-only and immutable per entry. Reuse of a `contract_id` for different content is prohibited.

---

## External Verification

An external verifier must be able to verify a reference using only: the `contract_reference` fields, the contract content at `content_path`, and the declared `hash_algorithm`. No access to the producing system's runtime state is required.

---

## Failure Modes

- `CONTRACT_CONTENT_MISMATCH` — content at path produces different hash than recorded
- `CONTRACT_NOT_RESOLVABLE` — content at path is not accessible
- `CONTRACT_REFERENCE_INCOMPLETE` — `contract_reference` missing required fields
- `CONTRACT_ID_COLLISION` — same `contract_id` associated with more than one `contract_hash`

---

## Integration with WQ-132

The `validation_context.governance_version` field in a portable admissibility proof (WQ-132) must be backed by a `contract_reference` as defined here. A proof referencing a `governance_version` not resolvable under this mechanism must be rejected with `GOVERNANCE_VERSION_INCOMPATIBLE`.

---

## Ownership

Engineering implements `contract_reference` production and hash verification. QA validates all failure modes are triggerable and distinguishable.
