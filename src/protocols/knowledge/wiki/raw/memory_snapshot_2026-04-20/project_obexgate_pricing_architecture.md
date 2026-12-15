---
name: OBEXGATE pricing architecture
description: 4-tier pricing model with hard FTE/customer caps, Observer Mode as default, and category-creator anchor for pricing authority
type: project
originSessionId: 37bd4f3e-451c-4315-9a5a-3868438742d5
---

**OBEXGATE pricing architecture — agreed with Amelie 2026-04-20**

Dual-contract structure: one contract between Amelie/Niti Logic and the customer (EVF + PRISM license), separate contract between Kojie and the customer (OBEXGATE / InnerLight / Witness). Q24 resolved. See `project_lisa_uk_milestones.md` for context.

## 4-tier structure

| Tier | GBP hard cap | FTE / customer cap | Features |
|---|---|---|---|
| practitioner | — | 1 | Self-run; no support contract |
| tier_1 | £5M | ≤50 FTE | Core OBEXGATE + EVF + PRISM |
| tier_2 | £50M | ≤250 FTE | + advanced PRISM + drift monitoring |
| tier_3 | £100M+ | 250+ FTE | Full suite + dedicated support |

Recommended tier derivation: architect maps composite indicators + blockers from `evf_diagnostic_summary` to tier levels. Amelie holds hard-cap thresholds. Engineering dispatch blocked pending Amelie review of proposed mapping.

## Observer Mode as default

New prospective customers run in Observer Mode (`decision_state = OBSERVING` in `prism_decision_trace`) until they pass EVF assessment. Observer Mode is the default starting state, not an upgrade path. Rationale: governance-before-enforcement; no customer runs production loads without baseline EVF clearance.

## Category-creator anchor

The entity that creates a new governance category (defines new domain/gap/control class) anchors pricing at tier_3 floor regardless of FTE/count. Category creation is the highest-scope governance work; pricing reflects that.

## How to apply

- Do not quote pricing without Amelie agreement — dual-contract means two signatories
- Tier derivation logic belongs in the `recommended_tier` field of `evf_diagnostic_summary`; engineering maps it from composite indicators
- Observer Mode state (`OBSERVING` in `prism_decision_trace`) is a runtime flag, not a schema addition — already in schema v1.0.0
