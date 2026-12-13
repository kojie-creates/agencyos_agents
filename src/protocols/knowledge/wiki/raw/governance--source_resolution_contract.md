# Source Resolution Contract
# WQ-115 — Define source-resolution contract for governance-critical claims

Authority: innerlight_v_next/canonical/governance/
Relates to:
  canonical/governance/admissibility_invariant_extended.md (WQ-111 — foundational)
  canonical/schemas/commit_bound_contract_v0_2.md
  canonical/schemas/authority_context_contract.md

---

## Purpose

Define the source-resolution contract: any influence-bearing or governance-critical claim must be directly traceable to authoritative source artifacts. Derived summaries, wiki entries, and memory entries may surface information but cannot act as the final authority for any claim that influences execution, validation, queue admission, or governance decisions.

---

## Governing Rule

> **Any influence-bearing or governance-critical claim must be resolvable to an authoritative source artifact before it may cross any boundary — execution, validation, or queue admission.**

A claim that cannot be resolved to an authoritative source artifact is unsupported. Unsupported claims must not cross any boundary.

---

## 1. Source-Resolution Rule

For any claim used in an influence-bearing or governance-critical context, the following rule applies:

1. Identify the claim.
2. Identify the authoritative artifact class that can ground it (see §2).
3. Resolve the claim directly against that artifact — not against a summary, wiki entry, or memory entry derived from it.
4. If the artifact exists and the claim is supported: the claim is source-resolved.
5. If the artifact does not exist, or the claim is not supported by its contents: the claim is unresolved.
6. Unresolved claims must not proceed.

Source resolution is required before: execution, validation sign-off, queue admission, and candidate formation (for formation inputs asserting canonical or derived authority).

---

## 2. Authoritative Artifact Classes

The following artifact classes carry authority for source resolution:

| Class | Location Pattern | Authority Level |
|---|---|---|
| `canonical_schema` | `canonical/schemas/*.md` | Highest — defines contracts, schemas, and behavioral rules |
| `canonical_governance` | `canonical/governance/*.md` | Highest — defines governance rules and invariants |
| `canonical_adapter` | `canonical/adapters/*.md` | Scoped — authoritative for adapter-specific behavior |
| `canonical_router` | `canonical/router/*.md` | Scoped — authoritative for routing logic |
| `canonical_host` | `canonical/host/*.md` | Scoped — authoritative for host wrapper behavior |
| `canonical_identity` | `canonical/identity/*.md` | Scoped — authoritative for identity definitions |
| `canonical_commands` | `canonical/commands/*.md` | Scoped — authoritative for command registry |

The following artifact classes do **not** carry authority for source resolution of governance-critical claims:

| Class | Authority Level | Permitted Use |
|---|---|---|
| `project-wiki/wiki/*.md` | Derived — no authority | Continuity and context only |
| `project-wiki/raw/*.md` | Derived — no authority | Reference and navigation only |
| `handoff_packets/*.md` | Derived — no authority | Routing context only; not authority |
| `runtime_state/memory/memory_events.jsonl` | Operational — no governance authority | System behavior; not governance |
| `audit_trace.jsonl` | Observability — no authority | Debugging only; non-influential |

---

## 3. Traceability Requirements

All influence-bearing and governance-critical claims must carry a source reference that enables direct traceability:

```
source_reference:
  claim:              string        # the specific claim being made
  artifact_class:     string        # one of the authoritative classes in §2
  artifact_path:      string        # exact path within innerlight_v_next/
  artifact_section:   string        # heading or section containing the grounding text
  resolution_status:  string        # one of: "resolved", "unresolved", "conflicting"
```

A claim presented without a `source_reference` is treated as unresolved. Unresolved claims must not cross any boundary.

---

## 4. Handling Unsupported, Ambiguous, and Conflicting Sources

### 4.1 Unsupported Claims
- A claim with no grounding in any authoritative artifact is unsupported.
- Unsupported claims must be explicitly labeled as such and blocked from crossing any boundary.
- They may not be silently forwarded or treated as provisionally valid.
- Resolution: remove the claim, or ground it in a canonical artifact.

### 4.2 Ambiguous Claims
- A claim where the authoritative artifact exists but does not clearly support or contradict the claim is ambiguous.
- Ambiguity must be surfaced explicitly — not resolved by interpretation.
- Ambiguous claims must not cross any boundary until the ambiguity is resolved against the canonical artifact.
- Resolution: request clarification of the canonical artifact, or reclassify the claim as non-authoritative.

### 4.3 Conflicting Sources
- A claim where two or more authoritative artifacts produce contradictory grounding is conflicting.
- Conflicts must be surfaced explicitly. The conflict must name both artifacts and the specific contradiction.
- No silent reconciliation. No inference-based resolution. No "best fit" selection.
- Conflicting claims must not cross any boundary until the conflict is resolved.
- Resolution: architectural decision required — one artifact must be updated to resolve the contradiction, or one must be explicitly superseded.

---

## 5. Rule: Derived Artifacts Cannot Replace Source Resolution

Derived artifacts (summaries, wiki entries, handoff packets, memory entries) may assist navigation — they may point to canonical artifacts, surface relevant sections, or summarize for readability. They may not act as the authority for any claim.

Specifically:
- A wiki entry summarizing a canonical schema is not equivalent to the schema.
- A handoff packet describing a constraint is not equivalent to the canonical governance document defining it.
- A memory entry recording a prior decision is not equivalent to the canonical artifact that records the decision.
- A derived summary may identify what to resolve against; it may not substitute for the resolution itself.

Failure mode: `source_shadowing` — a derived artifact is treated as the authoritative ground for a claim, replacing direct resolution against the canonical source.

Failure mode: `summary_drift` — the derived artifact's representation of a canonical claim has diverged from the canonical source, and the derived version is used as authority.

---

## 6. Failure Modes (Enumerated)

| Failure Mode | Description |
|---|---|
| `source_shadowing` | A derived artifact (wiki, summary, packet) is treated as authoritative for a claim, replacing direct resolution against the canonical source |
| `summary_drift` | A derived artifact's representation has diverged from its canonical source; the derived version is used as authority |
| `implicit_authority` | A claim is treated as authoritative without any source reference or resolution step |
| `ambiguity_forwarded` | An ambiguous claim is forwarded through a boundary without explicit surface of the ambiguity |
| `conflict_silenced` | Conflicting canonical sources are silently reconciled rather than surfaced |
| `unresolved_claim_admitted` | A claim with no source resolution is admitted through a boundary |

---

## 7. Relationship to Existing Contracts

| Contract | Relationship |
|---|---|
| `admissibility_invariant_extended.md` | Foundational invariant. §3.2 (knowledge state) and §3.4 (derived artifact state) require source resolution. This document defines that requirement precisely. |
| `commit_bound_contract_v0_2.md` | Execution boundary. Causal Provenance condition (§ "Admissibility Conditions") requires traceable origin. This document defines what traceability means for governance-critical claims. |
| `authority_context_contract.md` | Binds authority to identity. This document binds claims to artifacts. Both required. Neither substitutes for the other. |
| `candidate_formation_admissibility.md` (WQ-112) | Formation inputs must carry provenance. Source resolution is the mechanism by which `canonical` and `derived` provenance chains are verified. |

---

## Constraints

- Do not allow wiki-only or memory-only grounding as final authority for governance-critical claims.
- Do not silently reconcile conflicting sources.
- Do not allow unresolved claims through any boundary.
- Derived artifacts may surface but not replace source resolution.
- Conflicts and missing sources must be surfaced explicitly.
- If violated → governance can be bypassed through interpretation layers.

---

## Authority

This document is the canonical definition for WQ-115.
All roles producing or evaluating governance-critical claims must apply source resolution before crossing any boundary.
Engineering must implement source_reference fields on governance-critical claim structures.
QA must validate: unresolved claims are rejected at boundaries, conflicts are surfaced not silenced, derived artifacts do not substitute for canonical resolution.
Runtime Truth Keeper must confirm alignment with canonical governance definitions.
