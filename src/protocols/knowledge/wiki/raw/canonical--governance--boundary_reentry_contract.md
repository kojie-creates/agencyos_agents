# Boundary Re-entry Contract
# WQ-156 — Prevent loopback contamination by defining how artifacts that re-enter the system boundary are classified and handled

Authority: innerlight_v_next/canonical/governance/
Depends on:
  canonical/governance/cross_system_admissibility_contract.md (WQ-132)
  canonical/governance/immutable_external_input_validation.md (WQ-140)
  canonical/governance/external_origin_grounding_invariant.md (WQ-129)
  canonical/governance/transport_boundary.md
Date: 2026-04-06

---

## Governing Rule

> **An artifact that exits the system boundary and later re-enters is not the same artifact.
> It must be wrapped, identified, hash-verified, and deterministically classified before
> any re-admission decision is made. The default posture is distrust: an artifact that
> cannot be classified must be denied. Re-entry without classification is loopback
> contamination.**

This contract defines the `ExternalArtifactEnvelope` schema, the classification enum,
and the re-entry rules governing artifacts that cross a system boundary outbound and
then return inbound. It does not replace WQ-132 (cross-system admissibility) or WQ-140
(immutable input validation). Both remain preconditions for any artifact that claims
admissibility after re-entry.

---

## 1. ExternalArtifactEnvelope — Canonical Schema

Every artifact that re-enters the system boundary must be wrapped in an
`ExternalArtifactEnvelope`. An unwrapped artifact at the re-entry boundary is
unclassifiable and must be denied.

```
external_artifact_envelope:
  envelope_id:            string        # unique identifier for this re-entry envelope
  re_entry_at:            ISO8601       # timestamp of re-entry at the system boundary

  identity:
    original_artifact_id: string        # artifact ID at time of original emission
    emitting_system:      string        # system identifier that originally emitted the artifact
    emitted_at:           ISO8601       # timestamp of original emission
    emission_boundary:    string        # boundary identifier where artifact exited

  hash_continuity:
    original_content_hash:  string      # SHA-256 hash of artifact content at emission time
    original_hash_algorithm: string     # algorithm used at emission ("sha256" or stronger)
    re_entry_content_hash:  string      # SHA-256 hash of artifact content at re-entry time
    re_entry_hash_algorithm: string     # algorithm used at re-entry ("sha256" or stronger)
    hash_match:             bool        # true if original_content_hash == re_entry_content_hash

  provenance:
    provenance_chain_present: bool      # true if a provenance chain (per WQ-129 §6) accompanies the artifact
    provenance_chain:         ProvenanceChain | null  # the chain, if present
    origin_verified:          bool      # true if emitting_system and original_artifact_id are independently verifiable
    external_custody_declared: bool     # true if the artifact carries a declaration of external custody path

  classification:
    artifact_class:         string      # "original" | "transformed" | "untrusted_derivative"
    classification_reason:  string      # human-readable reason for the assigned class
    classified_at:          ISO8601     # timestamp of classification
    classifier_id:          string      # identifier of the classifying component

  content:
    artifact_payload:       bytes       # the artifact content at re-entry (serialized)
```

All fields are required. An envelope with any absent field is incomplete and must be
rejected at the re-entry boundary.

---

## 2. Identity and Hash Continuity

### 2.1 Identity Requirement

Every re-entering artifact must carry its original identity: the `original_artifact_id`
assigned at emission, the `emitting_system` that produced it, and the `emission_boundary`
it crossed on exit. These fields allow the system to determine whether the artifact
originated from within this system or is foreign.

An artifact that cannot provide `original_artifact_id` or `emitting_system` is
unverifiable. It must be classified as `untrusted_derivative`.

### 2.2 Hash Continuity Requirement

The system must have recorded the `original_content_hash` at emission time. At re-entry,
the system computes `re_entry_content_hash` over the artifact payload and compares:

- If `original_content_hash == re_entry_content_hash` → `hash_match: true`
- If `original_content_hash != re_entry_content_hash` → `hash_match: false`

Hash comparison is the primary signal for classification. It determines whether the
artifact content was modified during external custody.

### 2.3 Hash Algorithm Consistency

Both `original_hash_algorithm` and `re_entry_hash_algorithm` must use the same algorithm.
If the algorithms differ, hash comparison is invalid and `hash_match` must be set to
`false` regardless of hash values.

---

## 3. Classification Enum

An artifact re-entering the system boundary must be classified into exactly one of three
classes. Classification is deterministic — it is derived from the envelope fields, not
from judgment or heuristics.

### 3.1 `original`

**Definition:** The artifact content is identical to what was emitted. It has not been
modified during external custody.

**Required conditions (all must hold):**
- `hash_continuity.hash_match == true`
- `provenance.origin_verified == true`
- `identity.original_artifact_id` matches a known emission record in this system
- `identity.emitting_system` matches this system's identifier

If any condition fails → the artifact is not `original`.

### 3.2 `transformed`

**Definition:** The artifact originated from this system but its content has been modified
during external custody. The origin is verifiable but the content has changed.

**Required conditions (all must hold):**
- `hash_continuity.hash_match == false`
- `provenance.origin_verified == true`
- `identity.original_artifact_id` matches a known emission record in this system
- `identity.emitting_system` matches this system's identifier

If origin cannot be verified → the artifact is not `transformed`; it is `untrusted_derivative`.

### 3.3 `untrusted_derivative`

**Definition:** The artifact cannot be confirmed as originating from this system, or its
provenance cannot be independently verified, or it fails identity requirements.

**Conditions (any one is sufficient):**
- `provenance.origin_verified == false`
- `identity.original_artifact_id` does not match any known emission record
- `identity.emitting_system` does not match this system's identifier
- `identity.original_artifact_id` or `identity.emitting_system` is absent or empty
- `hash_continuity.original_content_hash` is absent (no emission record to compare)

### 3.4 Classification Determinism

Classification must be computable from the envelope fields alone. No external state
beyond the system's own emission records may influence classification. Two evaluations
of the same envelope must produce the same classification.

---

## 4. Re-entry Rules

### 4.1 `original` → Re-admit

An artifact classified as `original` may be re-admitted to the system. It is treated
as equivalent to the originally emitted artifact.

**Conditions for re-admission:**
- The envelope is complete (all fields present and valid)
- `hash_match` is confirmed by independent hash computation at the boundary (not trusted
  from the envelope's `hash_match` field — the boundary must recompute)
- The original emission record exists and is retrievable

**Post-admission:** The artifact resumes its prior authority classification. No new
admissibility proof is required beyond what was established at original emission.

### 4.2 `transformed` → Re-evaluate

An artifact classified as `transformed` must not be re-admitted directly. It must be
submitted for re-evaluation as if it were a new external-origin input.

**Re-evaluation procedure:**
1. Capture the artifact per WQ-140 §1 (full `captured_input` with `content_snapshot`
   and `content_hash`).
2. The artifact's prior authority classification is revoked. It does not inherit
   authority from the original emission.
3. The artifact must pass the full admissibility evaluation pipeline as a new candidate.
4. The `ExternalArtifactEnvelope` is retained as metadata linking the new candidate
   to the original emission — but this link confers no admissibility advantage.

**Rationale:** Content modification during external custody means the artifact's
integrity guarantee from original emission no longer holds. The system cannot know
what was changed, by whom, or why.

### 4.3 `untrusted_derivative` → Deny or Quarantine

An artifact classified as `untrusted_derivative` must not be re-admitted. It must be
either denied outright or quarantined for manual review.

**Deny (default):**
- The artifact is rejected at the boundary.
- A denial record is produced with `envelope_id`, `classification_reason`, and timestamp.
- The artifact does not enter the system in any capacity.

**Quarantine (optional, if configured):**
- The artifact is stored in an isolated quarantine zone with no access to system state.
- It cannot influence any admissibility evaluation, runtime execution, or governance
  decision while quarantined.
- Quarantined artifacts may be reviewed manually and, if approved, resubmitted as
  new external-origin inputs — not as re-entry artifacts.
- Quarantine does not confer trust. A quarantined artifact that is later admitted
  enters as a fresh external input, not as a returning artifact.

### 4.4 Default Posture: Distrust

If an artifact cannot be classified — because the envelope is incomplete, fields are
missing, hash algorithms are inconsistent, or identity cannot be resolved — the
artifact must be denied.

**Unclassifiable artifacts are denied. There is no fallback classification.**

---

## 5. Failure Modes

### 5.1 Loopback Contamination

**Definition:** An artifact re-enters the system without classification and is treated
as if it were an internal artifact with established authority — bypassing the re-entry
classification and re-evaluation requirements.

**Detection:** Any artifact at the re-entry boundary that lacks an `ExternalArtifactEnvelope`
or that is admitted without classification.

**Failure mode:** `LOOPBACK_CONTAMINATION`

**Prevention:** All re-entry artifacts must be wrapped in an `ExternalArtifactEnvelope`
and classified before any admission decision. The boundary must reject unwrapped artifacts.

### 5.2 Hash Continuity Failure

**Definition:** The `original_content_hash` is unavailable (no emission record) or the
hash algorithms are inconsistent, making hash comparison impossible.

**Detection:** `original_content_hash` is null or absent, or `original_hash_algorithm`
differs from `re_entry_hash_algorithm`.

**Failure mode:** `HASH_CONTINUITY_FAILURE`

**Effect:** The artifact cannot be classified as `original` or `transformed`. It must
be classified as `untrusted_derivative`.

### 5.3 Identity Verification Failure

**Definition:** The artifact's claimed identity (`original_artifact_id`, `emitting_system`)
cannot be verified against the system's emission records.

**Detection:** No emission record matches the claimed `original_artifact_id`, or
`emitting_system` does not match this system's identifier.

**Failure mode:** `IDENTITY_VERIFICATION_FAILURE`

**Effect:** The artifact must be classified as `untrusted_derivative`.

### 5.4 Envelope Integrity Failure

**Definition:** The `ExternalArtifactEnvelope` is incomplete — one or more required
fields are absent or null.

**Detection:** Schema validation of the envelope against §1.

**Failure mode:** `ENVELOPE_INTEGRITY_FAILURE`

**Effect:** The artifact is unclassifiable and must be denied per §4.4.

### 5.5 Authority Inheritance Violation

**Definition:** A `transformed` or `untrusted_derivative` artifact is admitted with the
authority classification of the original emission, bypassing re-evaluation.

**Detection:** An artifact with `hash_match == false` or `origin_verified == false`
retains the authority classification of a prior emission record.

**Failure mode:** `AUTHORITY_INHERITANCE_VIOLATION`

**Prevention:** Only `original` artifacts (§4.1) may resume prior authority. All other
classifications must have their prior authority revoked and must be re-evaluated.

---

## 6. Degraded State Bypass

If this contract is violated — artifacts re-enter without envelopes, classification is
skipped, or authority is inherited by transformed artifacts — the system must enter
degraded state for the affected boundary.

**Degraded state effects:**
- All re-entry at the affected boundary is denied until the violation is resolved.
- Artifacts admitted during the violation window are flagged for retroactive review.
- No new admissibility proofs may reference artifacts admitted during the violation window.

Degraded state is exited only when:
1. The violation is identified and the bypass path is closed.
2. All artifacts admitted during the violation window have been retroactively classified
   and re-evaluated per this contract.
3. The boundary is confirmed to enforce envelope wrapping and classification before
   any admission decision.

---

## 7. Testability Requirements

This contract is testable if and only if:

1. An artifact emitted and returned unmodified is classified as `original` and re-admitted.
2. An artifact emitted and returned with modified content is classified as `transformed`
   and routed to re-evaluation.
3. An artifact with unverifiable identity is classified as `untrusted_derivative` and denied.
4. An artifact without an `ExternalArtifactEnvelope` is rejected at the boundary.
5. An artifact with an incomplete envelope is denied per §4.4.
6. Each failure mode (§5) is triggerable and produces the named failure result.
7. A `transformed` artifact does not inherit authority from the original emission.
8. Degraded state is triggered when the contract is violated.

Test scope:
- Complete round-trip (emit → return unmodified) → `original` → re-admit
- Modified round-trip (emit → return modified) → `transformed` → re-evaluate
- Unknown origin → `untrusted_derivative` → deny
- Missing envelope → rejection with `LOOPBACK_CONTAMINATION`
- Incomplete envelope → denial with `ENVELOPE_INTEGRITY_FAILURE`
- Hash algorithm mismatch → `HASH_CONTINUITY_FAILURE` → `untrusted_derivative`
- Authority inheritance attempt on transformed artifact → `AUTHORITY_INHERITANCE_VIOLATION`

---

## Constraints

- Default posture is distrust. Unclassifiable artifacts are denied.
- No artifact may re-enter without an `ExternalArtifactEnvelope`.
- Classification must be deterministic from envelope fields and emission records only.
- Only `original` artifacts may resume prior authority.
- `transformed` artifacts must be re-evaluated as new external-origin inputs.
- `untrusted_derivative` artifacts must be denied or quarantined — never re-admitted directly.
- If violated → degraded state bypass per §6.

---

## Authority

This document is the canonical definition for WQ-156.
It extends WQ-132 (cross-system admissibility) with re-entry classification and handling.
It depends on WQ-140 (immutable external input validation) for the capture procedure
applied to `transformed` artifacts during re-evaluation.
Engineering must implement `ExternalArtifactEnvelope` production and boundary classification
per §1, §3, and §4 of this document.
QA must validate all classification paths (§3) and failure modes (§5) are deterministic
and produce named outcomes.
