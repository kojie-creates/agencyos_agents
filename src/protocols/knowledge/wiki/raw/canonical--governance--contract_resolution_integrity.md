# Contract Resolution Integrity
# WQ-138 — Ensure referenced admissibility contracts resolve to identical content across time and environments

Authority: innerlight_v_next/canonical/governance/
Depends on:
  canonical/governance/cross_system_admissibility_contract.md (WQ-132)
  canonical/governance/external_origin_grounding_invariant.md (WQ-129)
  canonical/schemas/commit_bound_contract_v0_2.md
Date: 2026-04-05

---

## Governing Rule

> **A contract reference is only valid if it resolves to identical content independent of
> time and location. Any reference to an admissibility contract that does not resolve to
> content-identical material is not a valid contract reference — it is a symbolic pointer
> with no governance authority. Contract versioning must be content-authoritative, not
> name-authoritative.**

---

## 1. Contract Resolution Mechanism

### 1.1 Required Mechanism

Every referenced admissibility contract must be identified by a content-addressed reference.
A content-addressed reference is defined as a reference that includes or is derivable to a
cryptographic hash of the contract's canonical content, such that:

- Any system holding the hash and the content can independently verify the match
- The hash is computed deterministically from the content
- No two distinct contract contents may produce the same hash (collision resistance)
- The hash does not change unless the content changes

**Required hash algorithm:** SHA-256 or stronger.

**Acceptable content-addressed reference forms:**

| Form | Acceptable | Reason |
|---|---|---|
| `contract_id` paired with `contract_hash` in proof artifact | Yes | Hash enables independent verification |
| Path to a versioned, immutable artifact with known hash | Yes | If artifact is frozen and hash is separately recorded |
| Named pointer without hash | No | Name can be remapped; content not verified |
| Version string without hash | No | Version label is mutable; content not verified |
| URL or path alone | No | Source may change; no tamper detection |

### 1.2 Contract ID Rule

A `contract_id` as used in portable admissibility proofs (WQ-132 §1) must map to
immutable content. This means:

- The `contract_id` must be permanently associated with a specific content snapshot
- The `contract_id` must never be reused for different content
- If contract content changes, a new `contract_id` must be issued — the old one is frozen

**Name-based or pointer-based resolution without content validation is prohibited.**

### 1.3 Canonical Contract Reference Structure

Every admissibility contract reference must carry:

```
contract_reference:
  contract_id:      string    # permanent identifier for this contract version
  contract_hash:    string    # SHA-256 hash of canonical contract content
  hash_algorithm:   string    # algorithm used ("sha256" or stronger)
  content_path:     string    # canonical path to the contract file at time of reference
  referenced_at:    ISO8601   # timestamp of reference creation
```

All fields are required. A contract reference without `contract_hash` is incomplete and
must be rejected.

---

## 2. Resolution Rule

### 2.1 The Rule

A contract reference resolves successfully if and only if:

> The content currently associated with `contract_id` at `content_path`, when hashed
> using `hash_algorithm`, produces a value identical to `contract_hash`.

If the hash does not match → resolution fails with `CONTRACT_CONTENT_MISMATCH`.
If the content is not accessible → resolution fails with `CONTRACT_NOT_RESOLVABLE`.
If `contract_hash` is absent → resolution fails with `CONTRACT_REFERENCE_INCOMPLETE`.

### 2.2 Immutability Requirement

Once a `contract_id` is issued and referenced in a proof:

- The contract content at that path must not be modified
- The file must not be deleted or replaced
- If changes to the contract are required, a new contract file with a new `contract_id`
  and new `contract_hash` must be created
- The original contract file must remain accessible for historical verification

### 2.3 Mutable Registry Prohibition

A contract registry that allows `contract_id` → content mappings to be updated after
initial registration is prohibited. Mutable registry behavior destroys the invariant:
the same `contract_id` would resolve to different content at different times.

If a registry is used, it must be append-only and immutable per entry.

---

## 3. External Verification Step

An external verifier (any system operating without shared state with the producing system)
must be able to verify a contract reference using only:

1. The `contract_reference` fields (as defined in §1.3)
2. The contract content at `content_path`
3. The declared `hash_algorithm`

### 3.1 Verification Procedure

```
1. Retrieve content at contract_reference.content_path.
   If not accessible → reject with CONTRACT_NOT_RESOLVABLE.

2. Compute hash of retrieved content using contract_reference.hash_algorithm.

3. Compare computed hash against contract_reference.contract_hash.
   If mismatch → reject with CONTRACT_CONTENT_MISMATCH.

4. Confirm contract_reference.contract_id has not been previously seen with
   different contract_hash (replay detection).
   If conflict → reject with CONTRACT_ID_COLLISION.

5. If all steps pass → contract reference is valid.
```

This procedure requires no access to the producing system's runtime state.

---

## 4. Failure Modes

### 4.1 Contract Content Mismatch

**Definition:** The content at `content_path` produces a hash that differs from `contract_hash`.

**Cause:** Contract content was modified after the reference was created, or the wrong content
is at the path.

**Failure mode:** `CONTRACT_CONTENT_MISMATCH`

**Effect:** Contract reference is invalid. Any proof depending on it is invalid.

**Prevention:** Content-freeze the contract at reference time. Use immutable artifact storage.

### 4.2 Contract Not Resolvable

**Definition:** The content at `content_path` is not accessible by the verifier.

**Cause:** File deleted, moved, path incorrect, or access denied.

**Failure mode:** `CONTRACT_NOT_RESOLVABLE`

**Effect:** Contract reference cannot be verified. Resolution fails.

**Prevention:** Use stable, durable paths. Maintain contract archive.

### 4.3 Contract Reference Incomplete

**Definition:** `contract_reference` is missing one or more required fields (especially `contract_hash`).

**Failure mode:** `CONTRACT_REFERENCE_INCOMPLETE`

**Effect:** Reference must be rejected before any verification attempt.

**Prevention:** Enforce schema validation at reference creation time.

### 4.4 Contract ID Collision

**Definition:** The same `contract_id` has been associated with more than one distinct `contract_hash`.

**Failure mode:** `CONTRACT_ID_COLLISION`

**Effect:** The contract registry has been corrupted or misused. All references using this `contract_id` are suspect.

**Prevention:** Append-only registry. Never reuse a `contract_id`.

---

## 5. Integration with Cross-System Admissibility Contract (WQ-132)

The `validation_context.governance_version` field in a portable admissibility proof (WQ-132 §1)
must be backed by a `contract_reference` as defined in §1.3 of this document.

Specifically:

- `governance_version` must be a `contract_id` from a registered, content-frozen contract
- The receiving system must verify `contract_hash` before evaluating the proof
- A proof that references a `governance_version` not resolvable under this mechanism must
  be rejected with `GOVERNANCE_VERSION_INCOMPATIBLE`

---

## 6. Success Criteria

- Same `contract_id` always resolves to identical content (verified by hash comparison)
- Resolution is independent of the runtime system — any verifier with the content and hash can verify
- No name-based or pointer-based resolution without a `contract_hash`
- All resolution failures produce named failure modes (§4)

---

## Authority

This document is the canonical definition for WQ-138.
It constrains all admissibility contract references used in portable proofs (WQ-132).
Engineering must implement `contract_reference` production and hash verification per §1 and §3.
QA must validate all failure modes (§4) are triggerable and distinguishable.
