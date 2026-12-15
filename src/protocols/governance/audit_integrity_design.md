# Audit Integrity Design — WQ-239

**Work queue authority:** WQ-239
**Status:** canonical design record — do not modify without a new WQ item
**Role:** Architect
**Signal:** structural_design

---

## Purpose

This document defines the tamper-evidence architecture for exported governance audit logs. It establishes the integrity mechanism, verification method, and metadata schema so that exported logs can be independently verified for tampering without relying on any external infrastructure.

This is a structural design only. No implementation occurs here.

---

## 1. Mechanism Choice: Signed Snapshots over Hash Chaining

### Decision: Signed Snapshots (Ed25519)

Each exported log bundle is represented as a discrete snapshot signed as a whole. Snapshots are chained by sequence number, not by hash inclusion.

**Rationale:**

- **Independent verifiability** — A snapshot can be verified standalone without replaying the entire log history. Hash chaining requires the full chain to verify any point.
- **Selective export** — A compliance auditor may need only Q1 2025 data. Signed snapshots allow a bounded export with its own integrity proof, without requiring the entire log to be present.
- **Resilience to gaps** — Hash chaining breaks catastrophically if any record is missing or reordered. Signed snapshots degrade gracefully: a missing intermediate snapshot does not invalidate its successors.
- **Compatibility with WQ-236 append-only log** — WQ-236 guarantees append-only storage but does not guarantee continuous availability of every record. Snapshots can be generated from the log at any point without modifying the log itself.
- **Future integration with WQ-274** — WQ-274 (Cryptographic Evidence Certification) can wrap the signing key material in a certificate hierarchy without requiring structural changes.

**Rejection of Hash Chaining:** Hash chaining (each record includes hash of the previous record) was considered. It fails the "no heavy infrastructure" constraint for this item because chain verification requires a complete, ordered read of all preceding records. It also provides no performance advantage for the export-and-verify use case that dominates here.

---

## 2. Snapshot Structure

A **snapshot** is a self-contained integrity boundary containing all log records for a defined time window.

### 2.1 Snapshot Record

```
SnapshotRecord:
  snapshot_id:        str          # UUID v4, assigned at creation time
  sequence_number:     int          # Monotonically increasing across snapshots; starts at 1
  started_at:         str          # ISO8601 UTC — first event timestamp in this snapshot
  ended_at:           str          # ISO8601 UTC — last event timestamp in this snapshot
  record_count:       int          # Number of log records in this snapshot
  first_trace_id:     str          # trace_id of the first event in this snapshot
  last_trace_id:      str          # trace_id of the last event in this snapshot
  content_hash:       str          # SHA-256 of canonicalized record list (see Section 2.2)
  previous_snapshot_id: str | null # snapshot_id of the preceding snapshot; null for sequence_number=1
  algorithm:          str          # Fixed: "Ed25519"
  signature:          str          # Base16-encoded Ed25519 signature over canonical snapshot bytes
  signed_at:          str          # ISO8601 UTC — when the signature was computed
  signing_authority:   str          # Identifier for the signing key used (key_id, see Section 4)
```

### 2.2 Content Hash Computation

`content_hash` is computed over the canonicalized list of records in the snapshot, not the raw file.

Algorithm:
1. Sort records by `(trace_id, sequence)` — already guaranteed by WQ-236's ordering.
2. Canonicalize each record as `json.dumps(record, sort_keys=True, ensure_ascii=True)`.
3. Compute `SHA-256(separator.join(canonicalized_records))` where `separator = b"\x00"`.
4. Encode as lowercase hex.

This makes `content_hash` deterministic and independent of serialization storage format.

### 2.3 Canonical Snapshot Bytes

The bytes over which the Ed25519 signature is computed are:

```
canonical_snapshot = f"{snapshot_id}\n{sequence_number}\n{started_at}\n{ended_at}\n{record_count}\n{first_trace_id}\n{last_trace_id}\n{content_hash}\n{previous_snapshot_id or ''}\n{algorithm}\n{signing_authority}\n{signed_at}\n".encode('utf-8')
```

Fields appear in declaration order. `previous_snapshot_id` uses the literal string `"none"` when null. Each field is terminated by a single `\n`, including the last.

---

## 3. Integrity Metadata Schema for Export Bundles

An **export bundle** is a zip archive containing the snapshot metadata and the raw log records.

### 3.1 Bundle Structure

```
export_bundle.zip/
  manifest.json        # Bundle-level metadata
  snapshot.json        # SnapshotRecord for this bundle
  records/
    trace_events.json  # Array of TraceEvent records (from causal_trace_schema.md)
    denial_records.json # Array of DenialRecord entries, if any
```

### 3.2 manifest.json Schema

```json
{
  "bundle_id": "uuid-v4",
  "exported_at": "ISO8601 UTC",
  "exported_by": "system identifier",
  "snapshot_sequence_number": 1,
  "previous_snapshot_id": null,
  "record_types": ["trace_event", "denial_record"],
  "record_count": 142,
  "snapshot_signature_algorithm": "Ed25519",
  "signing_authority": "orin-audit-key-2025",
  "integrity_verification_method": "Ed25519 signature + SHA-256 content hash + chain linking",
  "schema_version": "1.0"
}
```

### 3.3 Snapshot Chain

Each snapshot records `previous_snapshot_id`, forming an append-only chain. The chain can be traversed forward or backward by following `snapshot_id` references. The first snapshot in a chain has `previous_snapshot_id: null`.

Verification of chain integrity:
- For each snapshot `S[n]`, retrieve `S[n-1]` by `previous_snapshot_id`.
- Confirm `S[n].previous_snapshot_id == S[n-1].snapshot_id`.
- Confirm `S[n].sequence_number == S[n-1].sequence_number + 1`.

---

## 4. Verification Method

Verification is a two-phase process.

### Phase 1 — Signature Verification

Given a snapshot record `S` and its signing verification key `V`:

1. Compute `canonical_snapshot(S)` as defined in Section 2.3.
2. Compute `Ed25519.verify(S.signature, canonical_snapshot, V)`.
3. Confirm the `algorithm` field is `Ed25519` and `V` corresponds to `S.signing_authority`.
4. If verification fails, the snapshot is tampered or the signing key is unknown.

Phase 1 confirms **the snapshot was created by the known signing authority and has not been modified since**.

### Phase 2 — Content Hash Verification

Given a snapshot record `S` and the associated `records/` directory:

1. Load all records from `records/` in the bundle.
2. Sort by `(trace_id, sequence)`.
3. Canonicalize and hash using the algorithm in Section 2.2.
4. Compare the computed hash to `S.content_hash`.
5. If mismatch, at least one record in the bundle has been added, removed, or modified since the snapshot was signed.

Phase 2 confirms **the record content in the bundle matches what was signed**.

### Phase 3 — Chain Verification (Optional, for multi-snapshot chains)

For a chain of snapshots `{S[1], S[2], ..., S[n]}`:

1. Confirm `S[1].previous_snapshot_id is null`.
2. For each `S[k]` where `k > 1`, confirm `S[k].previous_snapshot_id == S[k-1].snapshot_id`.
3. Confirm `S[k].sequence_number == S[k-1].sequence_number + 1`.

Phase 3 confirms **snapshots are linked in the correct order and no snapshots have been inserted or removed from the chain**.

### Verdict

| Phase | Pass | Fail |
|---|---|---|
| Phase 1 — Signature | Snapshot authentic | Unknown authority or tampered signature |
| Phase 2 — Content Hash | Records match signed content | Records modified since signing |
| Phase 3 — Chain | Chain intact | Snapshot inserted/removed/reordered |

A bundle is **integrity-verified** only if Phase 1 and Phase 2 pass. Phase 3 is required only when verifying continuity across multiple snapshots.

---

## 5. Key Management

### 5.1 Signing Key

- **Type:** Ed25519 private key
- **Storage:** File-based, environment-variable-backed. The key file path is stored in a configuration file; the actual key material is set via environment variable `ORIN_AUDIT_SIGNING_KEY` as a Base16-encoded Ed25519 seed (32 bytes).
- **Location:** `runtime/keys/orin-audit-signing.key` (the file contains only the path to read, never the key itself).
- **Generation:** `openssl rand -hex 32` produces a valid Ed25519 seed.
- **Rotation:** New key material is generated for each rotation period. Old verification keys are retained indefinitely for verifying historical snapshots.

### 5.2 Verification Key

- **Type:** Ed25519 public key
- **Storage:** `runtime/keys/orin-audit-verification.pub`, committed to source control in the `context/keys/` directory.
- **Distribution:** Embedded in export bundles via `signing_authority` field. The verification key is looked up by authority identifier and bundled with verification tooling.
- **Format:** Base16-encoded public key bytes.

### 5.3 Key Identifier

The `signing_authority` field uses a simple string identifier (e.g., `"orin-audit-key-2025"`). This maps to a specific verification key file. No external PKI is used.

### 5.4 Constraints

- No external HSM, TPM, or managed key service.
- Signing key material never appears in log output, error messages, or crash reports.
- Verification key is not secret and may be distributed freely.

---

## 6. Relationship to WQ-236 (Immutable Event Log Storage)

WQ-236 produces an append-only log of event records. WQ-239 operates on top of that log when generating export bundles.

- WQ-236 defines `ImmutableEventLog` with `append_event()` and `get_events()`.
- WQ-239 snapshot creation calls `get_events()` to retrieve records for a time window and produces a signed `SnapshotRecord`.
- WQ-239 does not modify `ImmutableEventLog` or its storage.
- WQ-239 does not add new fields to the event records themselves.

---

## 7. Relationship to WQ-274 (Cryptographic Evidence Certification)

WQ-274 is a downstream item that adds formal certificate binding to evidence artifacts.

This design anticipates WQ-274 by:
- Using `signing_authority` as an explicit, string-labeled key identifier — suitable for mapping to a certificate chain.
- Separating signing key (secret) from verification key (public) — certificates bind to the public key.
- Defining a stable `canonical_snapshot` encoding — suitable for certificate signature over the snapshot artifact.
- Using only widely-deployed primitives (Ed25519, SHA-256) — compatible with X.509 certificate chains without custom crypto.

No changes to this design are required to support WQ-274.

---

## 8. Out-of-Scope for This Design

- **Replay mechanism** — Replaying the log from snapshots is a separate concern (WQ-262 Decision Replay and Reproducibility).
- **Real-time integrity monitoring** — Detecting tampering in the live log is WQ-319 (Execution Integrity Verification).
- **Tamper-evident storage** — Making the WQ-236 log itself tamper-evident at rest is WQ-351 (Tamper-Evident Audit Storage).
- **Key ceremony procedures** — Key generation, rotation, and destruction procedures are out of scope; this design specifies what keys look like and how they are used.
- **Export format** — This design specifies metadata schema and bundle structure; actual zip creation tooling is implementation.

---

## 9. Open Questions and Risks

| Item | Description | Required Resolution Before Engineering |
|---|---|---|
| **OQ-1: Snapshot window definition** | When does a snapshot end and the next begin? Fixed time interval (e.g., daily), fixed record count, or event-driven (on demand)? | Architect + Product Steward must decide. Affects bundle size and verification granularity. |
| **OQ-2: Signing key initial provisioning** | How is the Ed25519 seed generated and placed into `ORIN_AUDIT_SIGNING_KEY` on first deployment? | Engineering must document the bootstrap procedure before this ships. |
| **OQ-3: Verification tooling location** | Is verification performed by the same runtime that creates snapshots, or by a separate auditor tool? | Affects whether verification logic lives in `runtime/state/` or `tools/audit/`. |
| **OQ-4: Historical bundle chain for existing logs** | WQ-236 has been running since 2026-04-11. Should snapshots retroactively cover that history, or does the chain start from this design's effective date? | Product Steward must decide. Impacts scope and effort. |
| **Risk-1: Verification key rotation invalidates old signatures** | If the signing key rotates, old snapshots signed with the retired key cannot verify against the new verification key unless both are retained. | Mitigation: retain all verification keys; `signing_authority` field maps to a specific key. This is addressed by the design but requires operational discipline. |
| **Risk-2: Snapshot creation must be atomic with signing** | If a snapshot is created but signing fails mid-way, the unsigned snapshot must not be published as verified. | Engineering must handle this with a two-phase create-then-sign protocol. |

---

## 10. Summary

| Dimension | Decision |
|---|---|
| Mechanism | Signed snapshots (Ed25519) |
| Hash function | SHA-256 (content hash) |
| Signature algorithm | Ed25519 |
| Key storage | File-based, env-var-backed private key; committed public key |
| Chain model | Sequence-number-linked snapshots with `previous_snapshot_id` |
| Verification phases | Signature (Phase 1) + Content hash (Phase 2) + Chain (Phase 3) |
| Export format | ZIP bundle with `manifest.json`, `snapshot.json`, `records/` |
| Metadata schema | Defined in Sections 2–3 |
| Integration with WQ-274 | Design-compatible; no changes required |
| Integration with WQ-236 | Consumers of append-only log; no storage modification |
