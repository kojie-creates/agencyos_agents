---
authority: derived
source: raw/governance--immutable_external_input_validation.md
last_updated: 2026-04-05
---

# Immutable External Input Validation (WQ-140)

An input is only valid if its content at commit time is reconstructable exactly. External-origin inputs that drift after capture — or that cannot be reconstructed independently of the producing system's runtime state — do not satisfy the external grounding requirement. Mutable inputs cannot ground immutable proofs.

Source: `raw/governance--immutable_external_input_validation.md`

---

## External Input Capture Rule

Every external-origin input must be captured at entry with a content snapshot and content hash. A captured external input must carry:

```
captured_input:
  input_id:         string    # unique identifier
  captured_at:      ISO8601
  origin_class:     "external_origin"   # per WQ-129
  external_entry:   string    # entry point identifier
  content_hash:     string    # SHA-256 hash of content at capture
  hash_algorithm:   string    # "sha256" or stronger
  content_snapshot: bytes     # captured content — serialized, deterministic
  verifiable:       bool      # must be true
```

All fields required. An input without `content_hash` and `content_snapshot` is an ungrounded pointer — must not be used in admissibility evaluation.

**Pointer-only references are prohibited.** A pointer (URL, path, identifier) without a content hash cannot serve as sole input record because: content at the pointer may change; verifier cannot confirm identical content at evaluation time; replay does not reconstruct the original.

**Reconstruction must not require the producing system's runtime state.** All needed content must be in the `captured_input` record or in an independently accessible external archive.

---

## Reconstruction Validation

An independent verifier reconstructs using only: `captured_input` records from the proof, and declared `hash_algorithm`.

For each `captured_input`: retrieve `content_snapshot`; compute hash using `hash_algorithm`; compare against `content_hash`. Mismatch → `INPUT_CONTENT_MISMATCH`. If `origin_class != "external_origin"` or `verifiable != true` → `INPUT_NOT_EXTERNAL_ORIGIN`. If `external_entry` is empty → `INPUT_ENTRY_POINT_MISSING`.

---

## Drift Detection

Input drift: content of an external-origin input changes after capture. Makes admissibility replay non-deterministic.

Detection procedure: retrieve current content from `external_entry`; compute hash; compare against `content_hash`. Match → no drift. Mismatch → `INPUT_DRIFT_DETECTED`.

Drift does not retroactively invalidate proofs that captured content correctly before drift — the `content_snapshot` and `content_hash` remain authoritative for replay. However, if drift is detected and no snapshot was captured (pointer-only), original content is unrecoverable and the proof is unreplayable.

For replay, use the `content_snapshot` in the `captured_input` record — not re-fetching from the external source (source may have changed).

---

## Integration with Provenance Chain (WQ-129)

Each `captured_input` record corresponds to a terminal node in the provenance chain:

```
provenance_chain node:
  node_id:        = captured_input.input_id
  source_id:      = captured_input.input_id
  origin_class:   "external_origin"
  produced_at:    = captured_input.captured_at
  derived_from:   []   (terminal — no prior dependencies)
  external_entry: = captured_input.external_entry
  verifiable:     true
```

The `content_hash` from `captured_input` is the ground-truth integrity anchor for this provenance node.

---

## Failure Modes

- `INPUT_DRIFT_DETECTED` — content at source changed after capture
- `INPUT_NOT_RECONSTRUCTABLE` — missing `content_snapshot` or `content_hash`, or hash doesn't match snapshot
- `INPUT_CONTENT_MISMATCH` — reconstruction produces hash differing from `content_hash`
- `INPUT_NOT_EXTERNAL_ORIGIN` — `origin_class` is not `external_origin` or `verifiable == false`

---

## Ownership

Engineering implements `captured_input` production in external origin validator and proof emission paths. QA validates all failure modes are triggerable and that reconstruction succeeds for correctly captured inputs and fails for pointer-only or drifted inputs.
