# Persistence Layer Governance Contract
# WQ-113 — Govern memory, knowledge, and derived artifact influence

Authority: innerlight_v_next/canonical/governance/
Relates to:
  canonical/governance/admissibility_invariant_extended.md (WQ-111 — foundational)
  canonical/schemas/memory_separation_contract.md
  canonical/schemas/memory_tier_definitions.md
  canonical/schemas/memory_event_schema.md
  project-wiki/AGENTS.md (authority class definitions for wiki layer)

---

## Purpose

Define governance rules that prevent memory events, knowledge layers, and derived artifacts from introducing inadmissible influence into execution. These persistence layers are influence-bearing state (per WQ-111 §1) — they can shape candidate formation, reasoning, and execution. This document classifies each layer and defines the rules for admissible influence and mandatory isolation.

This document does not modify `memory_separation_contract.md`. It extends governance upstream to cover the full persistence surface.

---

## Governing Rule

> **No memory event, knowledge layer entry, or derived artifact may influence execution unless it is admissible or explicitly marked non-authoritative. Authority classification must be visible on all persisted state.**

---

## 1. Memory Event Admissibility Classification

Memory events exist across four tiers (per `memory_tier_definitions.md`). Classification by influence-bearing status:

### 1.1 Influential Memory (requires admissibility)

| Tier | Description | Influence Path |
|---|---|---|
| Tier 1 — Session runtime (`_store`) | Live in-memory event list | Used by `read_all()` → Tier 2 injection; shapes model context on general turns |
| Tier 2 — Kernel injection | Formatted block prepended to model input | Directly shapes model reasoning on every general conversation turn |
| Tier 3 — Persistent JSONL (`memory_events.jsonl`) | Cross-session event store | Loaded into Tier 1 at module import; persistent influence across sessions |
| Tier 4 — Persistent context (`persistent_context.md`) | Curated semantic facts | Injected before Tier 2 on general turns; shapes model reasoning with durable facts |

All four tiers are influence-bearing. Rules:

- A memory event may enter Tier 1 / Tier 3 only if it was produced during an admissible turn (`admissible=true` at time of write, per `memory_separation_contract.md`).
- Tier 2 is derived from Tier 1 — its admissibility is inherited. No independent write path.
- Tier 4 facts must be extracted from admissible turns only. A fact extracted from an inadmissible or rejected turn must not be written to `persistent_context.md`.
- Superseded Tier 4 facts are non-influential by structural position (`status: superseded`) — they are retained for provenance but excluded from injection.

### 1.2 Non-Influential Memory (governed by structure)

| Store | Non-Influential Mechanism |
|---|---|
| `audit_trace.jsonl` | `non_influential: true` literal constant on every entry (per `memory_separation_contract.md`). Must never be read by retrieval paths. |
| Superseded Tier 4 facts | `status: superseded` excludes from `read_facts()` output. Non-influential by design. |

### 1.3 Classification Rule for Memory Events

Every memory event that enters an influential tier must carry an admissibility provenance marker:

```
memory_admissibility_marker:
  admissible:       bool          # true if produced on an admissible turn
  source_turn_id:   string        # identifier of the producing turn
  admitted_at:      ISO8601       # timestamp of admissibility determination
```

Events missing this marker that enter Tier 1 or Tier 3 are governance violations.

Failure mode: **memory_drift** — inadmissible or unmarked memory events enter influential tiers and shape candidate construction or model reasoning without detection.

---

## 2. Knowledge Layer Governance

The knowledge layer includes all entries that carry persistent claims about the system — facts, decisions, patterns, and entity definitions — that may be used in reasoning or candidate formation. In InnerLight, this includes:

- `project-wiki/wiki/` — derived pages (entities, concepts, decisions, handoffs, queries)
- `project-wiki/canonical/` — canonical mirrors (exact mirrors of `canonical/` source files)
- `project-wiki/raw/` — source inputs (immutable; LLM reads only)
- Tier 4 persistent context (`persistent_context.md`)

### 2.1 Authority Classification

Per `project-wiki/AGENTS.md`, the wiki folder structure defines authority classes:

| Layer | Authority Class | Permitted Influence |
|---|---|---|
| `raw/` | `source` — immutable input | May be read; may point to canonical sources; may not act as final authority for governance claims |
| `canonical/` (wiki mirror) | `canonical-mirror` — exact mirror | May be read as navigation aid; final authority rests with the source `canonical/` file, not the mirror |
| `wiki/` derived pages | `derived` — LLM-maintained | Context and continuity only; must not act as authority for any governance-critical claim |
| Tier 4 persistent context | Operational — curated facts | May influence general conversation turns; must not substitute for canonical source resolution |

### 2.2 Usage Constraints by Class

**`canonical-mirror` entries:**
- May be used to locate canonical sources; must not be used as the final authority themselves.
- If content differs from the source `canonical/` file, the source takes precedence.
- Mirror divergence is a governance error — surface it; do not silently use the mirror.

**`derived` wiki pages:**
- Must carry `authority: derived` frontmatter (per `AGENTS.md`).
- Must carry a `source:` field linking to the originating raw or canonical file.
- May surface information for navigation; must not be the sole basis for any governance-critical claim.
- Failure mode: **derived_authority_leakage** — a wiki page is treated as authoritative for a governance claim without resolution against its canonical source.

**Tier 4 persistent context facts:**
- May shape general conversation reasoning.
- Must not substitute for source resolution in candidate formation, governance decisions, or boundary checks.
- Failure mode: **knowledge_authority_collapse** — a persistent fact is used as the authority for a governance-critical decision rather than as a pointer to the canonical source.

### 2.3 Isolation Rule for Non-Authoritative Knowledge

Any knowledge layer entry used in candidate formation or governance-critical reasoning must be classified before use. If classification cannot be determined, the entry must be treated as `non-authoritative` and may not determine any formation input.

Unclassified knowledge entries are prohibited from influence — they must not shape candidate state, routing decisions, or governance-critical claims.

---

## 3. Derived Artifact Governance

Derived artifacts include: summaries, handoff packets, wiki entries, computed outputs, audit trace entries used for inspection, and any artifact produced by the system from canonical sources rather than being canonical themselves.

### 3.1 Verification Required Before Influence

A derived artifact may not influence execution, candidate formation, or governance-critical decisions without verification of its provenance chain.

Verification requirement:
1. The artifact must carry an explicit `authority_class` field: `derived`.
2. The artifact must carry a `source:` field linking to the originating canonical or raw artifact.
3. The provenance chain must be traceable from the artifact to a canonical source without gaps.
4. If the chain is broken or unresolvable, the artifact must be treated as `non-authoritative`.

Derived artifacts that pass verification may be used as context — they may surface information and point to sources. They may not act as the final authority for any claim.

### 3.2 Isolation Rules for Inadmissible or Unverified State

Inadmissible or unverified derived artifacts must not participate upstream in candidate formation or governance decisions:

- They must be marked `non-authoritative` explicitly before any use.
- They must not determine any field of a candidate state.
- They must not substitute for source resolution.
- They must not be forwarded through any boundary (execution, validation, queue admission) as authoritative inputs.

Non-participation is structural — not advisory. An inadmissible artifact present in a pipeline is a violation even if it is not "used" in the final output, if it was present during formation without explicit non-authoritative marking.

### 3.3 Specific Failure Modes

| Failure Mode | Description |
|---|---|
| `memory_drift` | Inadmissible memory events enter influential tiers (Tier 1–4) without admissibility verification |
| `derived_authority_leakage` | A wiki page, handoff packet, or computed summary is treated as the authority for a governance-critical claim |
| `summary_shadowing` | A derived summary replaces direct resolution against the canonical source it was derived from |
| `knowledge_authority_collapse` | A persistent fact or derived knowledge entry is used as final authority without canonical source resolution |
| `audit_trace_reentry` | Audit trace content enters a retrieval path and influences system behavior |
| `tier4_formation_bypass` | A Tier 4 persistent fact determines a governance-critical decision without canonical source resolution |

---

## 4. Isolation Rules Summary

| State Type | Isolation Requirement |
|---|---|
| Inadmissible memory events | Must not enter Tier 1 or Tier 3; must go to `audit_trace` only |
| Superseded Tier 4 facts | Non-participatory by `status: superseded`; excluded from injection |
| Unverified derived artifacts | Must be marked `non-authoritative` before any use; must not determine formation inputs |
| `audit_trace` entries | Must never be read by retrieval paths (`memory_access.py`, `memory_retrieval.py`) |
| Wiki-derived pages without provenance | Must be treated as `non-authoritative` and may not act as authority |
| canonical-mirror entries where mirror diverges from source | Mirror entry is invalid; canonical source takes precedence |

---

## 5. Relationship to Existing Contracts

| Contract | Relationship |
|---|---|
| `admissibility_invariant_extended.md` | Foundational invariant. §3.1 (memory state) and §3.2 (knowledge state) and §3.4 (derived artifacts) require this governance layer. This document specifies the per-layer enforcement rules. |
| `memory_separation_contract.md` | Defines `canonical_memory` / `audit_trace` separation and `non_influential: true` constant. This document adds: Tier 4 facts must also trace to admissible turns; retrieval isolation applies across all four influential tiers. |
| `memory_tier_definitions.md` | Defines the four memory tiers and their scope, visibility, and persistence. This document adds: admissibility classification governs what may enter each influential tier. |
| `memory_event_schema.md` | Defines the `memory_event` schema fields. This document adds: a `memory_admissibility_marker` is required on all events entering influential tiers. |
| `project-wiki/AGENTS.md` | Defines wiki authority classes and mutability rules. This document adds: authority classification governs whether a wiki entry may influence candidate formation or governance decisions. |
| `candidate_formation_admissibility.md` (WQ-112) | Formation inputs must carry provenance. This document specifies how memory events, knowledge entries, and derived artifacts must be classified before they can qualify as formation inputs. |

---

## Constraints

- Do not allow persistence of influence-bearing inadmissible state in any influential tier.
- Do not allow derived artifacts to act as authority without verification and provenance.
- Authority classification must be an explicit field — not inferred from folder position or structure.
- `audit_trace` entries must never enter retrieval paths.
- Superseded Tier 4 facts are non-participatory — do not reinstate them.
- If violated → governance is bypassed through persistence layers without detection.

---

## Authority

This document is the canonical definition for WQ-113.
It extends `memory_separation_contract.md` and `memory_tier_definitions.md` upstream without modifying them.
Engineering must implement `memory_admissibility_marker` on events entering Tier 1/Tier 3; must ensure Tier 4 extraction is gated to admissible turns.
QA must validate: inadmissible events absent from all influential tiers; audit_trace not read by retrieval paths; derived artifacts carry authority_class and source fields; non-authoritative entries cannot determine formation inputs.
