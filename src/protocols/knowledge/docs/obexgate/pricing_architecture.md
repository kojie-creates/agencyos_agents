# OBEXGATE Pricing Architecture

**Status:** Canonical. Supersedes the high-level summary in `product_features.md` §9 (which now points here).
**Last updated:** 2026-05-02 (WQ-UNI-3155)
**Locked elements:** 4-tier GBP+FTE structure (locked 2026-04-20 with Amelie / Niti Logic); dual-contract scope; Observer Mode default; category-creator anchor.

---

## 1. Structure overview

OBEXGATE pricing is a **named on-ramp offering plus a 4-tier paid ladder**:

```
                   OBEXGATE Discovery   (on-ramp, no FTE axis)
                            │
                            ▼  (customer has inventory; needs governance)
   ┌────────────┬────────────┬────────────┬────────────┐
   │  Starter   │   Growth   │ Enterprise │ Sovereign  │
   │  Tier 1    │   Tier 2   │   Tier 3   │   Tier 4   │
   └────────────┴────────────┴────────────┴────────────┘
                  GBP + FTE hard caps; Niti dual-contract; Observer Mode default
```

The Discovery offering is **not** a 5th tier on the GBP+FTE axis. It is structurally orthogonal: read-only, out-of-band, no enforcement, no FTE binding, no Niti EVF/PRISM dual-contract entanglement. It functions as the entry vestibule to the platform.

---

## 2. OBEXGATE Discovery — on-ramp offering

| Property | Value |
|---|---|
| **Position** | On-ramp; below and outside the 4-tier ladder |
| **Axis** | Single dimension — number of scans per environment |
| **Cap** | 1 scan per environment per calendar month (default) |
| **Output** | `ShadowAgentDiscoveryReport` (PRISM-format) + `shadow_agent.discovered` Witness events |
| **Coupling** | Read-only against customer's existing cloud accounts and IaC repos. No policy authoring. No enforcement. No deployment-pipeline integration. |
| **Niti dual-contract** | Not in scope. Discovery does not require Niti's EVF instrument. |
| **Pricing** | Free or low-cost. Final number set commercially; the architectural property is "near-zero adoption friction." |
| **Standalone value** | Immediately useful as an EU AI Act Article 16(c) record-keeping deliverable; populates Annex IV §1(b) technical-documentation system inventory. |
| **Upgrade trigger** | Customer has enumerated ungoverned agents and needs governance over them → Starter (Observer Mode). |

### Why not a 5th tier
The 4-tier ladder is structurally GBP+FTE. Discovery has no FTE axis. Adding it as Tier 0 would dilute the category-creator anchor by mixing axes, and would imply feature-set continuity with the paid tiers (Witness / Enforce / Reflect) that does not exist — Discovery produces inventory, not governance.

### Why not bundled into Starter
Starter carries FTE caps, Witness/Enforce coupling, and Niti dual-contract scope. Bundling Discovery into Starter would force a customer to commit to the dual-contract before they have inventory of what needs governing — inverting the natural sales motion.

---

## 3. Paid ladder — 4-tier GBP+FTE (unchanged)

The 4-tier ladder is locked. This document does not modify pricing levels, FTE caps, or dual-contract terms.

| Tier | Axis | Niti dual-contract | Observer Mode default | Status |
|---|---|---|---|---|
| **Starter** (Tier 1) | GBP + FTE hard cap | Yes | Yes | Locked 2026-04-20 |
| **Growth** (Tier 2) | GBP + FTE hard cap | Yes | Yes | Locked 2026-04-20 |
| **Enterprise** (Tier 3) | GBP + FTE hard cap | Yes | Yes | Locked 2026-04-20 |
| **Sovereign** (Tier 4) | GBP + FTE hard cap | Yes | Yes | Locked 2026-04-20 |

Specific GBP figures and FTE caps are commercial terms held outside this repository.

---

## 4. Customer journey

1. **Discovery** — Customer runs OBEXGATE Discovery against their environment (cloud + IaC). Receives `ShadowAgentDiscoveryReport`. Standalone artefact; no commitment to Witness/Enforce.
2. **Starter (Observer Mode)** — Customer registers discovered agents under Witness; Enforce runs in non-blocking mode. Niti dual-contract becomes in scope at this step (EVF intake instrument is Tier-1 onward).
3. **Starter (Enforce)** — Customer flips Observer → Enforce when policy authoring is mature.
4. **Growth / Enterprise / Sovereign** — Scale up FTE cap, deployment topology, and regulatory-framework coverage as customer footprint grows.

---

## 5. Niti Logic dual-contract reconciliation

- Discovery does **not** touch the Niti dual-contract. EVF intake and PRISM rendering remain Niti's IP and remain paid-tier features (Starter onward).
- Discovery's report uses PRISM-format output for consistency with paid-tier reporting; this does not change PRISM's IP attribution or commercial terms.
- The 4-tier structure agreed with Amelie 2026-04-20 is preserved exactly.

---

## 6. Marketing copy alignment

**Required messaging discipline (LinkedIn variants, sales decks, product_features.md):**

- "Discovery" is an **offering name**, not a tier name. Do not write "Tier 0" or "5-tier pricing."
- Always pair Discovery with EU AI Act Article 16(c) framing — that is its standalone-value anchor.
- Upgrade path is described as **Discovery → Starter (Observer Mode) → Starter (Enforce) → higher tiers**, never as "upgrade from Discovery tier."
- Discovery's selling line: *"Know what you have, before you govern it."* Pair with: *"Find ungoverned AI agents in your environment. No policy authoring. No deployment integration. One read-only scan, one auditable report, EU AI Act Article 16 ready."*
- Do not imply Discovery includes Witness registration, Enforce, or Reflect. It produces a `WitnessRegistrationRecommendation`; adoption is a Starter-tier action.

**LinkedIn variants** (`knowledge/docs/marketing/linkedin_discovery_shadow_ai_2026-05-02.md`) should preserve this distinction. If a variant frames Discovery as a tier, it must be revised on next pass.

---

## 7. Provenance

- Decision ticket: WQ-UNI-3155 (architect handoff `team/handoffs/WQ-UNI-3155_architect_design.md`)
- Originating consideration: `knowledge/docs/obexgate/discovery_pricing_consideration_2026-05-02.md` (WQ-UNI-3153 closure follow-up)
- Locked 4-tier source: memory `project_obexgate_pricing_architecture` (2026-04-20, Amelie aligned)
- Discovery scanner shipped: WQ-UNI-3147 (commits a4d3e81 + 38b79d3)
