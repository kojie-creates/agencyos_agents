---
authority: derived
source: raw/governance--persistence_layer_governance.md, raw/governance--persistence_construction_rules.md
last_updated: 2026-04-07
---

# Persistence Layer Governance (WQ-113 + WQ-118)

## Overview

Two related contracts governing how persistence-layer objects (memory events, knowledge layers, derived artifacts) may influence execution. Both are required together.

**Canonical sources:** `canonical/governance/persistence_layer_governance.md` (WQ-113), `canonical/governance/persistence_construction_rules.md` (WQ-118)

## Persistence Layer Governance (WQ-113)

Classifies persistence layers and defines rules for admissible influence and mandatory isolation. Memory events, knowledge layers, and derived artifacts are influence-bearing state (per WQ-111) — they can shape candidate formation, reasoning, and execution.

**Layer classification:**

- `canonical_memory` — authoritative; may influence candidate formation with full provenance
- `session_memory` — ephemeral; admissible within session boundary only; expires at session end
- `audit_trace` — read-only; may be observed but never used as formation input
- `derived_artifact` — non-authoritative by default; may be elevated to authoritative via explicit WQ-authorized promotion

**Isolation rule:** Non-authoritative layers must be structurally isolated from formation inputs. Isolation is constructional — no runtime check substitutes for structural separation.

## Persistence Construction Rules (WQ-118)

Extends WQ-116 §3.2 and §3.4 by specifying how rejected, ambiguous, and unresolved state may persist without acquiring influence.

**Construction rules for persistence-layer objects:**

- `canonical_memory` entries: full formation admissibility evaluation required before construction
- `session_memory` entries: session-scoped authority context required; expires with session
- `audit_trace` entries: append-only; no authority context required; cannot be used as formation input
- `derived_artifact` entries: constructed as non-authoritative; explicit promotion requires WQ item

Construction failure for any class is complete — no partial object, no auto-classification fallback.

## Relations

- Foundational: WQ-111 (Extended Admissibility Invariant)
- WQ-113 related: `memory_separation_contract.md`, `memory_tier_definitions.md`, `memory_event_schema.md`
- WQ-118 extends: WQ-116 §3.2, §3.4
