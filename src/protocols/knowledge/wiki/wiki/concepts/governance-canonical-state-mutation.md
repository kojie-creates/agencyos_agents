---
authority: derived
source: raw/governance--canonical_state_mutation_governance.md, raw/canonical--governance--canonical_state_mutation_governance.md
last_updated: 2026-04-07
---

# Canonical State Mutation Governance (WQ-152)

## Overview

Defines write authority paths, immutable snapshot semantics, conflict resolution rules, tombstone protocol, and supersession rules for canonical state. Governs canonical source files — not runtime state fields (governed by WQ-098).

**Governing rule:** No canonical file may be written, modified, tombstoned, or superseded outside a defined write authority path. Every mutation must be authorized, traceable, and either snapshotted or superseded explicitly.

Canonical state is the governed substrate from which all decisions, formations, and governance checks derive authority. It must not be a mutable scratch space.

**Canonical source:** `canonical/governance/canonical_state_mutation_governance.md`

## Write Authority Paths

Three permitted paths for canonical state mutation:
1. **WQ-authorized write** — mutation tied to an open, approved work queue item
2. **Supersession** — explicit replacement of a prior canonical record with provenance chain
3. **Tombstone** — explicit deprecation with reason, date, and successor reference

All other writes are governance violations.

## Snapshot Semantics

Every mutation produces an immutable snapshot of the prior state. Snapshots are append-only and never deleted. Required fields: `snapshot_id`, `snapshot_at`, `prior_content_hash`, `mutation_reason`, `wq_authority`.

## Conflict Resolution

When two write paths produce conflicting canonical state, the conflict is recorded explicitly. The system does not silently reconcile. Resolution requires a new WQ item with explicit supersession.

## Extensions

- Extends: WQ-113 (Persistence Layer Governance), WQ-123 (Global State Classification Schema)
- Constrains (without modifying): WQ-098 (State Transition Model)
