# Immutable External Input Validation
# WQ-140 — Verify all external-origin inputs are captured immutably and do not drift over time

Authority: innerlight_v_next/canonical/governance/
Depends on:
  canonical/governance/external_origin_grounding_invariant.md (WQ-129)
  canonical/governance/cross_system_admissibility_contract.md (WQ-132)
  canonical/schemas/commit_bound_contract_v0_2.md
  runtime/admissibility/external_origin_validator.py
Date: 2026-04-05

---

## Governing Rule

> **An input is only valid if its content at commit time is reconstructable exactly.
> External-origin inputs that drift after capture — or that cannot be reconstructed
> independently of the producing system's runtime state — do not satisfy the external
> grounding requirement. Admissibility replay becomes non-deterministic when inputs
> are mutable. Mutable inputs cannot ground immutable proofs.**

This document defines the capture rule, reconstruction validation procedure, and drift
detection mechanism for all external-origin inputs used in admissibility evaluation.

---

## 1. External Input Capture Rule

### 1.1 Capture Requirement

Every external-origin input entering the system must be captured at its point of entry
with a content snapshot and content hash. This capture is a precondition for the input
being usable in any admissibility proof.

A captured external input must carry:

```
captured_input:
  input_id:         string    # unique identifier for this captured input instance
  captured_at:      ISO8601   # timestamp of capture at system entry boundary
  origin_class:     string    # must be "external_origin" (per WQ-129 §1.1)
  external_entry:   string    # entry point identifier — transport, session boundary, or source
  content_hash:     string    # SHA-256 hash of the content at capture time
  hash_algorithm:   string    # algorithm used ("sha256" or stronger)
  content_snapshot: bytes     # the captured content — serialized, deterministic encoding
  verifiable:       bool      # must be true; false means external_entry cannot be confirmed
```

All fields are required. An external input without `content_hash` and `content_snapshot`
is not captured — it is an ungrounded pointer and must not be used in admissibility evaluation.

### 1.2 Pointer-Only Reference Prohibition

A pointer-only reference is a reference to an external input that contains only a
locator (URL, path, identifier) without a content hash or snapshot. Pointer-only references
are prohibited as sole input records because:

- The content at the pointer location may change after reference
- The verifier cannot confirm the content was identical at evaluation time
- Replay using the pointer does not reconstruct the original input

A pointer may be stored as metadata (in `external_entry`) but must always be paired with
`content_hash` and `content_snapshot`.

### 1.3 Runtime Dependency Prohibition

Input reconstruction must not require access to the producing system's runtime state.
All content needed to reconstruct the input must be contained within the `captured_input`
record itself, or in an independently accessible external archive.

If reconstruction requires querying the producing system's internal state → input is
non-reconstructable and therefore inadmissible for replay.

---

## 2. Reconstruction Validation

### 2.1 Reconstruction Procedure

An independent verifier reconstructing an input set must be able to do so using only:

1. The `captured_input` records referenced in the proof
2. The declared `hash_algorithm` for each input

**Reconstruction steps:**

```
1. For each captured_input referenced in the admissibility proof:
   a. Retrieve content_snapshot from the captured_input record.
   b. Compute hash of content_snapshot using hash_algorithm.
   c. Compare computed hash against captured_input.content_hash.
      If mismatch → INPUT_CONTENT_MISMATCH for this input.
   d. Confirm origin_class == "external_origin" and verifiable == true.
      If not → INPUT_NOT_EXTERNAL_ORIGIN.
   e. Confirm external_entry is non-empty.
      If empty → INPUT_ENTRY_POINT_MISSING.

2. If all inputs pass steps a–e → input set reconstructs identically.
3. If any input fails → reconstruction fails; admissibility replay is invalid.
```

### 2.2 Identical Reconstruction Requirement

Reconstruction is valid if and only if the content_snapshot of every referenced input,
when hashed, produces a hash identical to the recorded `content_hash`.

Reconstruction that produces different content is reconstruction failure — not a version
difference or acceptable drift.

---

## 3. Drift Detection

### 3.1 What Is Drift

Input drift occurs when the content of an external-origin input changes after it has been
captured and referenced in a proof. Drift makes admissibility replay non-deterministic:
the same proof evaluated at different times produces different outcomes.

### 3.2 Drift Detection Mechanism

Drift is detected by comparing the current content at the input's source against the
recorded `content_hash` at any point after capture.

**Drift detection procedure:**

```
1. Retrieve current content from the input's source (using external_entry as locator).
   If source is inaccessible → SOURCE_INACCESSIBLE (cannot confirm drift or stability).

2. Compute hash of retrieved current content using hash_algorithm.

3. Compare against captured_input.content_hash.
   If match → no drift detected.
   If mismatch → INPUT_DRIFT_DETECTED.
```

### 3.3 Drift Failure Declaration

**If input content at source differs from `content_hash` → input has drifted.**

A drifted input does not retroactively invalidate proofs that captured it before drift.
The `content_snapshot` and `content_hash` within `captured_input` remain the authoritative
record of the content at capture time — provided the snapshot was captured correctly.

However, if drift is detected and the `content_snapshot` was not captured (pointer-only
reference) → the original content is unrecoverable and the proof is unreplayable.

### 3.4 No Reliance on Mutable External Sources

For admissibility replay, reconstruction must rely on the `content_snapshot` within the
`captured_input` record — not on re-fetching from the external source.

Re-fetching is acceptable for drift detection (§3.2) but must not be the reconstruction
mechanism for replay, because the external source may have changed.

---

## 4. Failure Modes

### 4.1 External Input Changes Post-Commit

**Definition:** The content at an external input's source location changes after the input
was captured and committed as part of a proof.

**Failure mode:** `INPUT_DRIFT_DETECTED`

**Effect:** Drift is recorded. Existing proofs with correct `content_snapshot` remain valid
for replay. Proofs without snapshots (pointer-only) are unreplayable.

**Prevention:** Capture `content_snapshot` at entry time. Never use pointer-only references
in admissibility proofs.

### 4.2 Input Cannot Be Reconstructed

**Definition:** The `captured_input` record is missing `content_snapshot` or `content_hash`,
or the hash does not match the snapshot.

**Failure mode:** `INPUT_NOT_RECONSTRUCTABLE`

**Effect:** Admissibility replay for any proof referencing this input is invalid.

**Prevention:** Enforce `captured_input` schema at capture time. Reject inputs without
both `content_hash` and `content_snapshot`.

### 4.3 Input Content Mismatch

**Definition:** Reconstruction of a captured input produces a hash that differs from
`captured_input.content_hash`.

**Failure mode:** `INPUT_CONTENT_MISMATCH`

**Effect:** The snapshot has been corrupted or tampered with. Reconstruction fails.

**Prevention:** Store snapshots in immutable storage. Verify hash immediately after capture.

### 4.4 Input Not External Origin

**Definition:** A `captured_input` record carries `origin_class` other than `external_origin`,
or carries `verifiable: false`.

**Failure mode:** `INPUT_NOT_EXTERNAL_ORIGIN`

**Effect:** Input does not satisfy the external grounding requirement (WQ-129 §2). Cannot
ground an admissibility proof.

**Prevention:** Enforce `origin_class` and `verifiable` at capture time per WQ-129 §1.1.

---

## 5. Integration with Provenance Chain (WQ-129)

Each `captured_input` record corresponds to a terminal node in the provenance chain
(WQ-129 §6). The provenance chain node for a captured external input must carry:

```
provenance_chain node:
  node_id:         = captured_input.input_id
  source_id:       = captured_input.input_id
  origin_class:    "external_origin"
  produced_at:     = captured_input.captured_at
  derived_from:    []  (terminal node — no prior dependencies)
  external_entry:  = captured_input.external_entry
  verifiable:      true
```

The `content_hash` from `captured_input` is the ground-truth integrity anchor for this
provenance node. Reconstruction validation (§2.1) confirms the provenance node's content
integrity.

---

## 6. Success Criteria

- All external-origin inputs carry `content_hash` and `content_snapshot` at capture
- Input reconstruction produces identical results across time (hash match confirmed)
- No proof relies on pointer-only external references for reconstruction
- Drift is detectable by comparing current source content against `content_hash`
- All failure modes (§4) produce named outcomes
- Reconstruction does not require runtime dependency on the producing system

---

## Authority

This document is the canonical definition for WQ-140.
It extends WQ-129 (external grounding) with capture and reconstruction requirements.
Engineering must implement `captured_input` production per §1 in the external origin
validator and proof emission paths.
QA must validate all failure modes (§4) are triggerable and that reconstruction succeeds
for correctly captured inputs and fails for pointer-only or drifted inputs.
