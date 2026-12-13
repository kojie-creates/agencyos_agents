# Witness

**The architectural pattern beneath the Orin project.**

Every product built in this repository — OBEXGATE for regulated institutions, InnerLight for personal practice — is an application of the same four primitives to different domains. This document is the canonical description of that pattern, its parts, and how they express across the products.

---

## Core principle

**The author of a claim is structurally prevented from being its final verifier.**

Wherever a Deed is done, the architecture produces a Witness that is not the doer. No claim survives self-certification. This is not enforced by policy or trust — it is enforced by structure.

> *You cannot be the witness for yourself.*

---

## The tetrad

Four primitives. Each plays a distinct role. Together they form a complete accountability loop.

```
 DEED  →  WITNESS  →  TESTIMONY  →  ARBITER
 (done)   (requires)   (evidences)    (decides)
```

> **The Deed is Witnessed. Testimony is given. Arbiter decides.**

| Primitive | Role |
|---|---|
| **Deed** | The thing actually done — the runtime action, the experiment, the code that runs. Subject of the whole architecture. |
| **Witness** | The mechanism requiring the Deed be verified rather than self-certified. |
| **Testimony** | The evidence substrate — what the Witness examines about the Deed. |
| **Arbiter** | The structurally-separate actor that examines Testimony against the claim and renders verdict. |

Without any one of these, the pattern collapses:

- **Deed without Witness** = bypassed governance
- **Witness without Testimony** = empty ritual
- **Testimony without Arbiter** = evidence unexamined
- **Arbiter without structural separation** = self-certification in disguise

---

## Why "Witness"

The word inherits five thousand years of compressed meaning:

- **Legal** — due process; the third party who makes truth verifiable
- **Scientific** — replication by someone not you
- **Spiritual** — to bear witness is to stand publicly behind
- **Relational** — to be seen truthfully, which is the foundation of trust

It works as both noun and verb, and as a proper-noun methodology name (the way "Agile" or "Lean" works). The word does what the pattern does.

The name was chosen 2026-04-18 after progressively-descriptive candidates ("Structural Witness," "Consequence-Binding Architecture," "Recursive Separation of Duties") all fell short — they were definitions dressed as names. *Witness* is the name. The rest was explanation.

---

## How it manifests per product

### OBEXGATE — tetrad applied to institutions

| Primitive | Expression |
|---|---|
| Deed | Runtime AI action, producer-lane work, governance mutation |
| Witness | §4.5 attestation in producer lane contracts |
| Testimony | Attestation note bodies, handoff packets, evidence files (currently EVF) |
| Arbiter | Lane D (Runtime Truth Keeper) — has no mutation authority over what it verifies |

The architecture watches the institution more honestly than the institution can watch itself. Competitors let AI systems or their developers self-certify; OBEXGATE refuses self-certification at the structural level.

### InnerLight — tetrad applied to the self

| Primitive | Expression |
|---|---|
| Deed | Small experiment the user tries |
| Witness | Framework demand for observation, not just awareness |
| Testimony | What actually happened when the experiment was run |
| Arbiter | The observation-reflection step — not-you observing what unfolded |

The framework watches the user more honestly than the user can watch themselves. Awareness alone is self-certification; experiments with observable outcomes are witnessed.

---

## PRISM's role

PRISM captures the Deed's internal trace — *how* the Deed unfolded, decision by decision. It is not one of the four Witness primitives. It is an adjunct module that attaches to Deed: when you need to understand what happened inside a Deed (not just that it happened), PRISM is the engine that decomposes it.

Metaphor: a prism takes opaque white light and reveals its constituent colors. PRISM takes an opaque AI decision and reveals its constituent steps.

---

## Where Witness lives in the code today

| Primitive | Current location |
|---|---|
| Witness (mechanism) | `team/harness_prompts/lane_{A,B,C,D}.md` — the §4.5 attestation gate, the Arbiter's re-verification, the atomic restage on bounce |
| Testimony (substrate) | `runtime/evf/` — EVF (Evidence Verification Framework); proposed rename to `testimony/` pending Niti Logic consultation |
| Arbiter (examiner) | Lane D in the harness prompt model; `runtime/compliance/invariant/enforcement_gate.py` at runtime for governance decisions |
| Deed (subject) | Not its own module — flows through every layer; every module handles Deeds in its domain |

---

## Planned code decomposition (Phase 2)

The project logically decomposes into five peer packages:

```
witness/       # Core — the tetrad primitives + attestation schema + lane model
testimony/     # Evidence substrate (currently runtime/evf/, rename pending)
prism/         # Decision trace engine (Niti Logic IP)
obexgate/      # Regulatory compliance product (enterprise layer)
innerlight/    # Personal practice product (consumer layer)
```

All products depend on `witness/`. No product depends on another product. Extraction is Phase 2 work — to be done after the current CI baseline work (WQ-UNI-290 and its children) settles.

---

---
## Bounded-Time-Commit

Witness is not only structurally separate from Deed — it is also bounded in time. For every governed action, Witness must commit within a velocity-appropriate latency:

| Velocity class | Bound | Governance implication |
|---|---|---|
| SUB_SECOND | 100ms | Fully automated. No human-in-the-loop per decision. |
| HUMAN_READABLE | 5s | Human can review a single decision. Selective sampling. |
| BATCH | 60s | Human can review per decision. Standard EVF gate. |

If Witness cannot meet the bound, the action is queued or blocked per the admission policy. This is not a performance target — it is a governance invariant, itself witnessed. Every log entry carries `actual_witness_latency_ms`, and the Arbiter verifies it against policy.

The bounded-time-commit turns a deployment-time configurable throughput dimension into a verifiable structural claim. A deployment that cannot meet its configured bounds has a structural Witness gap, not a scaling problem.

Latency bounds are configurable per deployment in `runtime/state/witness_bandwidth.py`.

---

## What Witness is NOT

- **Not the same as zero trust.** Zero trust is about network/identity boundaries. Witness is about author/verifier boundaries. Different problem.
- **Not defense in depth.** Defense in depth is redundancy. Witness is asymmetry of authority between doer and verifier.
- **Not separation of duties.** SoD is a specific compliance instance of the Arbiter primitive. Witness is the broader architectural pattern of which SoD is one expression.
- **Not a branding exercise.** The word precedes the product. The architecture already was Witness before it had the name.
- **Not a claim of novelty.** The principle is ancient — legal due process, scientific replication, Aristotelian witness. What is distinctive is the *application pattern*: expressing the same tetrad at both personal and institutional scale with the same structural shape.

---

## Why it matters commercially

Witness is the underlying mechanism beneath the **consequence ownership** competitive moat. The AI governance market (Credo AI, Lakera, Holistic AI, CalypsoAI, Monitaur) mostly lets AI systems — or the organizations running them — self-certify via frameworks, audit logs, or attestations the vendor writes about themselves. Witness refuses self-certification at the structural level. That refusal is the defensible differentiator.

The tetrad makes the refusal articulable: every competitor's architecture can be audited for whether the author of a claim can also be its final verifier. When they can, the competitor has a Witness gap. When they can't, they have implemented some form of Witness — and the question becomes whose implementation is stronger and has more generality.

---

## Recurring phrases worth remembering

- *"You cannot be the witness for yourself."*
- *"The Deed is Witnessed. Testimony is given. Arbiter decides."*
- *"No Deed without Witness. No Witness without Testimony. No Testimony without Arbiter."*

---

## References

- `context/governance/witness_pattern.md` — the governance-weight declaration that binds this project to preserve the pattern
- `project_witness_pattern.md` (Claude memory) — the originating conversation and naming notes
- `knowledge/wiki/ip_lineage_evf_to_obexgate.md` — the IP path showing how Niti Logic's EVF became the Testimony substrate
- `knowledge/wiki/product_architecture_declaration.md` — the external-facing architecture declaration
