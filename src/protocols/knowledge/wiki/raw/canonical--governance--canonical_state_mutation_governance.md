# Canonical State Mutation Governance
# WQ-152 — Canonical State Governance (Mutation & Snapshot)

Authority: innerlight_v_next/canonical/governance/
Extends:
  canonical/governance/persistence_layer_governance.md (WQ-113)
  canonical/governance/global_state_classification_schema.md (WQ-123)
Constrains (without modifying):
  canonical/schemas/state_transition_model.md (WQ-098)

---

## Purpose

Define write authority paths, immutable snapshot semantics, conflict resolution
and precedence rules, tombstone protocol, and supersession rules for canonical
state. This document governs canonical source files — not runtime state fields,
which are governed by WQ-098.

Canonical state is the governed substrate from which all decisions, formations,
and governance checks derive authority. It must not be a mutable scratch space.
Every mutation must be authorized, traceable, and either snapshotted or
superseded explicitly.

---

## Governing Rule

> **No canonical file may be written, modified, tombstoned, or superseded outside
> a defined write authority path. Every decision must reference a canonical
> snapshot. No mutation occurs outside authority.**

---

## 1. Write Authority Paths

### 1.1 Authorized Actors

Only the following actors may write to `canonical/`:

| Actor | Role (per role_descriptions.md) | Permitted Write Operations |
|---|---|---|
| Architect | structural_design owner | Create new canonical governance documents; define boundaries and constraints |
| Engineering | implementation owner | Create implementation artifacts gated by Architect decision; no governance file edits without Architect packet |
| Product Steward | sequencing and closure owner | Close or supersede work items; update queue state |

No other actor may write to `canonical/`. User-supplied content, derived wiki
entries, handoff packets, and audit trace entries are not write-authorized for
`canonical/`.

### 1.2 Write Preconditions

A write to `canonical/` is valid only when all of the following are true:

1. A `role_handoff_schema` packet exists authorizing the write, with:
   - `primary_owner` matching the writing actor's role
   - `task_goal` that explicitly names the target file or artifact
   - `signal` drawn from the canonical signal set
2. The writing actor is acting within their defined role boundary.
3. The write does not modify a file outside the packet's stated scope.
4. If the target file already exists, a snapshot of the pre-write state is
   taken before modification (see §2).

Writes that lack a valid authorizing packet are governance violations:
`UNAUTHORIZED_CANONICAL_WRITE`.

### 1.3 Prohibited Write Paths

The following paths must never write to `canonical/`:

- Retrieval paths (`memory_access.py`, `memory_retrieval.py`)
- Audit trace writers
- Wiki derivation pipelines
- Speculative or exploratory reasoning turns
- Any path that reads `canonical/` as input and writes back without an
  authorizing packet

---

## 2. Immutable Snapshot Semantics

### 2.1 What Constitutes a Snapshot

A canonical snapshot is a versioned, addressable, immutable reference point
for a canonical file or set of files at a specific point in time. Snapshots are
taken at:

- Pre-write: before any authorized modification to an existing canonical file
- Post-close: when a work item is closed and its governing document is marked
  final

### 2.2 Snapshot Structure

```yaml
canonical_snapshot:
  snapshot_id:       string       # stable identifier: <file_stem>_snap_<ISO8601_compact>
  source_file:       string       # path relative to innerlight_v_next/
  captured_at:       ISO8601      # timestamp of snapshot creation
  capturing_actor:   string       # role of the actor initiating the write
  authorizing_packet: string      # id or reference of the role_handoff_schema packet
  content_hash:      string       # SHA-256 of file content at capture time
  status:            string       # "active" | "superseded" | "tombstoned"
```

### 2.3 Immutability Rule

Once written, a snapshot may not be edited, overwritten, or deleted.
Its `status` field may transition:

- `active` → `superseded` (when a newer snapshot of the same file is created)
- `active` → `tombstoned` (when the source file is tombstoned per §4)
- `superseded` → no further transition (terminal)
- `tombstoned` → no further transition (terminal)

A snapshot with `status: superseded` or `status: tombstoned` is retained for
provenance. It is non-influential — it may not be used as an authority source
for any formation, governance check, or decision. It may be read for audit
purposes only.

### 2.4 Snapshot Storage Location

Snapshots are stored at:
`innerlight_v_next/canonical/snapshots/<source_file_stem>/<snapshot_id>.yaml`

Snapshot files are never deleted. The snapshot directory is append-only.

### 2.5 Decision Reference Rule

Every decision, handoff packet, or governance claim that cites a canonical file
must reference the `snapshot_id` of the snapshot active at the time the
decision was made. A claim without a snapshot reference is ungrounded.

---

## 3. Conflict Resolution and Precedence

### 3.1 Conflict Definition

A conflict exists when two or more canonical files assert incompatible claims
about the same governance question, schema field, or behavioral rule.

### 3.2 Precedence Rules (Deterministic)

When a conflict is detected, resolution follows this precedence order —
highest first, no ties permitted:

| Rank | Rule |
|---|---|
| 1 | The file with an explicit `supersedes:` field naming the other file takes precedence |
| 2 | The file with the higher WQ number takes precedence (later-defined governance supersedes earlier) |
| 3 | The file with the more specific scope takes precedence over the more general |
| 4 | If precedence cannot be determined by rules 1–3, the conflict is unresolvable and must be escalated to Architect before either file may be used as authority |

### 3.3 Conflict Detection Obligation

Any actor that encounters a conflict during execution must:

1. Stop using both conflicting files as authority.
2. Report the conflict explicitly: `CANONICAL_CONFLICT_DETECTED`, naming both
   files and the conflicting claim.
3. Route to Architect for resolution before proceeding.

Silent use of one conflicting file over another without explicit resolution is
a governance violation: `SILENT_CONFLICT_BYPASS`.

### 3.4 Conflict Resolution Artifact

When Architect resolves a conflict, the resolution must be recorded as:

- A new or updated canonical file that explicitly names both conflicting sources
  and declares which claim prevails and why.
- A `supersedes:` field on the resolving file naming the superseded file.
- A snapshot taken of all affected files before and after resolution.

---

## 4. Tombstone Protocol

### 4.1 When to Tombstone

A canonical file is tombstoned when:

- It is replaced in full by a superseding document (see §5).
- Its governing work item is closed and no successor document exists.
- It is determined to be a duplicate of another canonical file.

A tombstoned file may not be further modified, used as an authority source, or
referenced in new decisions. It is retained for provenance only.

### 4.2 Tombstone Marker

Tombstoning is performed by prepending the following block to the file:

```
# TOMBSTONED
# tombstoned_at: <ISO8601>
# tombstoned_by: <actor role>
# reason: <one of: superseded | closed | duplicate>
# superseded_by: <path to superseding file, if reason=superseded>
# authorizing_packet: <role_handoff_schema packet reference>
#
# This file is retained for provenance. It is non-authoritative.
# Do not use as a source for any governance claim, formation input,
# or decision reference.
```

### 4.3 Tombstone Immutability

Once a tombstone marker is prepended, the file is frozen. No further edits
are permitted below the tombstone block. The file is not deleted. Its snapshot
record is updated to `status: tombstoned`.

### 4.4 Prohibited Actions on Tombstoned Files

- May not be used as a formation input.
- May not be cited as authority in a handoff packet.
- May not have its tombstone marker removed.
- May not be reinstated to active status.

Violation: `TOMBSTONED_ARTIFACT_REACTIVATION`.

---

## 5. Supersession Rules

### 5.1 Supersession Definition

Supersession occurs when a new canonical document fully replaces the governance
claims of an existing canonical document. The superseding document must be more
complete, more precise, or the resolution of a conflict — not merely additive.

Additive documents (those that extend without replacing) use `Extends:` in
their header, not `supersedes:`.

### 5.2 Supersession Requirements

A valid supersession requires:

1. The superseding document carries a `supersedes:` field naming the exact path
   of the superseded file.
2. The superseding document is written under a valid authorizing packet.
3. A snapshot is taken of the superseded file before supersession (see §2).
4. The superseded file is tombstoned per §4 immediately after the superseding
   document is written.
5. The supersession event is recorded in the snapshot record of the superseded
   file (`status: superseded`, `superseded_by: <new file path>`).

### 5.3 Partial Supersession

If only a portion of a document is superseded:

- The superseding document must explicitly name the sections it supersedes.
- The original document is not tombstoned in full — only the superseded
  sections are marked superseded within the original file body.
- A conflict detection check (§3) must be run after partial supersession to
  confirm no remaining claims conflict with the new document.

### 5.4 Supersession Chain

When a superseding document is itself superseded, the full chain must remain
intact and traceable. Each document in the chain must carry:

- `supersedes:` pointing to its immediate predecessor
- A snapshot with `status: superseded`

The active authority is always the document at the head of the chain with no
successor `supersedes:` reference pointing to it.

---

## 6. Enforcement Architecture

This governance is enforced at three points:

### 6.1 Write Gate

Every write path to `canonical/` must verify that a valid authorizing packet
exists before writing. Writes without an authorizing packet must be blocked:
`UNAUTHORIZED_CANONICAL_WRITE`.

### 6.2 Snapshot Gate

Any write to an existing canonical file must trigger snapshot creation before
the write proceeds. A write that completes without a pre-write snapshot is a
governance violation: `MISSING_PRE_WRITE_SNAPSHOT`.

### 6.3 Conflict Gate

Any read of a canonical file for authority purposes must pass through a conflict
check (§3). If a conflict is detected, resolution is mandatory before proceeding.
Silent bypass is `SILENT_CONFLICT_BYPASS`.

---

## Failure Modes

| Failure Mode | Description |
|---|---|
| `UNAUTHORIZED_CANONICAL_WRITE` | Write to canonical/ without a valid authorizing packet |
| `MISSING_PRE_WRITE_SNAPSHOT` | Existing canonical file modified without a pre-write snapshot |
| `CANONICAL_CONFLICT_DETECTED` | Two canonical files assert incompatible claims; neither may be used until resolved |
| `SILENT_CONFLICT_BYPASS` | One conflicting file used as authority without explicit resolution |
| `TOMBSTONED_ARTIFACT_REACTIVATION` | Tombstoned file used as authority or tombstone marker removed |
| `UNGROUNDED_DECISION_REFERENCE` | Decision or claim cites a canonical file without a snapshot_id reference |
| `BROKEN_SUPERSESSION_CHAIN` | Supersession chain has a gap — one document does not trace to its predecessor |

---

## Constraints

- No mutation outside defined write authority paths.
- Snapshots are immutable once written.
- Conflict resolution is deterministic — no silent bypass.
- Tombstoned artifacts are retained and non-authoritative.
- Supersession must be explicit — naming the superseded file.
- If violated → unstable truth substrate; decisions may reference stale or
  conflicting authority without detection.

---

## Authority

This document is the canonical definition for WQ-152.
It extends `persistence_layer_governance.md` (WQ-113) and
`global_state_classification_schema.md` (WQ-123) without modifying them.
Engineering must implement write gate, snapshot gate, and conflict gate per §6.
QA must validate: no unauthorized writes reach canonical/; pre-write snapshots
exist for all modified files; tombstoned artifacts cannot be used as formation
inputs; supersession chains are traceable without gaps.
