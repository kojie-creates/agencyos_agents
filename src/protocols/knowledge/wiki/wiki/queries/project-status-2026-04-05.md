---
authority: derived
type: query-output
date: 2026-04-05
question: What is the current status of the project — architecture, wiki, and governance?
sources:
  - work_queue.md
  - canonical/governance/admissibility_invariant_extended.md
  - canonical/governance/candidate_formation_admissibility.md
  - canonical/governance/persistence_layer_governance.md
  - canonical/governance/queue_admissibility_contract.md
  - canonical/governance/source_resolution_contract.md
  - raw/docs--SYSTEM_LAYERS.md
  - raw/docs--project_one_sheet.md
  - project-wiki/AGENTS.md
---

# InnerLight OS — Project Status One-Sheet
_2026-04-05_

---

## What It Is

InnerLight OS is a custom Python runtime that owns the ingress boundary for all user input before any model interaction occurs. Every turn is classified and routed deterministically. The model is downstream infrastructure — not the control plane.

Live on two surfaces: FastAPI UI server and MCP connector (Claude). Both feed through the same `handle_user_turn()` boundary.

---

## Runtime Status

| Layer | Status |
|---|---|
| Ingress boundary (FastAPI + MCP) | ✅ Live |
| Slash-command routing | ✅ Deterministic |
| Turn classification (command / system_query / command_followup / general) | ✅ Active |
| Signal engine (Read → Collapse → Archetype → Response) | ✅ Active |
| Identity context injection (SOUL / IDENTITY / USER) | ✅ Active |
| Memory layer (4 tiers — session, kernel, persistent JSONL, persistent context) | ✅ Active |
| Execution proof (/verify nonce-write-hash-readback) | ✅ Confirmed live |
| Admissibility gate (execution boundary) | ✅ Enforced — commit_bound_contract_v0_2.md |
| Verification engine | ✅ Active — first-class runtime component (WQ-099) |
| Mutation surface registry | ✅ Defined — 2 files, 3 gated paths, 0 ungated mutations (WQ-100) |
| Runtime drift detection | ✅ Active (WQ-103) |
| Self-defense assertions | ✅ Active (WQ-104) |
| GPT + Claude runpacks | ✅ Manifest authoritative |

---

## Architecture

Four primary layers — strictly separated:

```
canonical/        definition layer — contracts, schemas, governance (not execution)
runtime/          execution layer — host_router.py owns the boundary
distributions/    external packaging — runpacks per target host
project-wiki/     knowledge layer — derived continuity, not canonical authority
```

**Execution path (slash command, GPT host):**
```
user input → gpt_host_wrapper → handle_user_turn → HostRouter.route
           → admissibility gate → command schema + builder → output
```

**Authority order** (when files conflict):
1. `commands/command_registry.md` — command validity
2. `schemas/innerlight_schemas.md` — output structure
3. `builder/artifact_builder.md` — artifact build execution
4. `adapters/generic_adapter.md` — shared runtime behavior
5. `host/host_wrapper_spec.md` — host orchestration
6. `router/conversation_mediation_contract.md` — non-command path

---

## Project Wiki

The wiki (`project-wiki/`) is the knowledge continuity layer. It is **derived** — it navigates and surfaces canonical content but does not replace it.

```
project-wiki/
├── AGENTS.md        — operating rules and authority class definitions
├── raw/             — authority: source   — immutable inputs
├── canonical/       — authority: canonical-mirror — exact mirrors only
└── wiki/            — authority: derived  — LLM-maintained pages
    ├── index.md     — updated every ingest
    ├── log.md       — append-only
    ├── entities/    — named entities
    ├── concepts/    — themes and concepts
    ├── decisions/   — decision records
    ├── handoffs/    — handoff packets filed
    └── queries/     — writeback from useful query outputs
```

Authority class rule: wiki pages may surface and point; they may not act as final authority for any governance-critical claim. Final authority always resolves to `canonical/`.

---

## Governance — Where We Ended Today (WQ-111 through WQ-115)

Five P1 structural design tickets closed today. Together they close a governance gap: the admissibility invariant previously only applied at the execution boundary. It now covers all upstream influence-bearing state.

### What Was Built

| Document | Governs |
|---|---|
| `canonical/governance/admissibility_invariant_extended.md` | Foundational extended invariant — no influence-bearing state may participate unless admissible or explicitly non-authoritative. Covers 5 state classes, 2 classification categories, 7 failure modes. |
| `canonical/governance/candidate_formation_admissibility.md` | Rules for candidate state construction — admissibility criteria (source validity, provenance, freshness, authority class), provenance schema, non-authoritative marking, 6 prohibited paths. |
| `canonical/governance/persistence_layer_governance.md` | Memory, knowledge layer, and derived artifact governance — classifies all 4 memory tiers, wiki authority classes, verification requirements, isolation rules, 6 failure modes. |
| `canonical/governance/queue_admissibility_contract.md` | Work queue admission — 5 ordered admission checks gate `status: open`; speculative or ungrounded items blocked. |
| `canonical/governance/source_resolution_contract.md` | Source resolution for governance-critical claims — direct traceability to canonical artifacts required; derived substitution prohibited; conflict surfacing mandatory. |

### The Invariant (plain language)

> No state that can influence execution — memory, knowledge entries, queue items, derived artifacts, candidate proposals — may do so unless it is admissible or explicitly marked non-authoritative.

The execution boundary (`commit_bound_contract_v0_2.md`) is unchanged. The five new documents add an upstream enforcement layer — everything that feeds into the boundary is now governed by the same principle.

### Failure Modes Now Covered

`memory_drift` · `derived_authority_leakage` · `unverified_input_trust` · `queue_contamination` · `knowledge_authority_collapse` · `summary_shadowing` · `audit_trace_reentry` · `assumption_leakage` · `implicit_authority` · `source_shadowing` · `summary_drift` · `conflict_silenced`

---

## Work Queue Summary

| Range | Status |
|---|---|
| WQ-084 through WQ-110 | All closed — runtime hardening, verification, memory, wiki scaffold |
| WQ-111 through WQ-115 | All closed today — governance gap closure (admissibility invariant extended) |
| Open tickets | 0 |

All 115 tickets through today are closed. No open work.

---

## What's Next (Natural Frontier)

The governance surface is now structurally complete through the formation layer. Natural next areas:

- **Engineering implementation** of the new governance contracts — provenance fields on formation inputs, admission checks at queue entry, source_reference fields on governance-critical claims
- **QA validation pass** against WQ-112, WQ-113, WQ-114, WQ-115 testability requirements
- **Human UI layer** — the FastAPI server is a working stub; Chat surface behavior, session continuity, agent reveal UX, and client artifact delivery are the next major build layer

---

_This page is authority: derived. Resolve all governance questions against `canonical/governance/`. Resolve all schema questions against `canonical/schemas/`._
