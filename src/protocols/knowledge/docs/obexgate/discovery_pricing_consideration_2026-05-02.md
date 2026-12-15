# Discovery as Pricing On-Ramp — Consideration Note

**Date:** 2026-05-02
**Status:** Consideration. Recommends separate ticket for formal pricing-architecture amendment.
**Source ticket:** WQ-UNI-3153 (marketing surface), WQ-UNI-3147 (Discovery wiring).

---

OBEXGATE Discovery has unusually low customer-side commitment cost compared to the rest of the platform. It is read-only by construction (no policy authoring, no enforcement coupling, no deployment-pipeline integration), runs out-of-band against a customer's existing cloud accounts and IaC repos, and produces a single artefact — the `ShadowAgentDiscoveryReport` — that is immediately useful as an EU AI Act Article 16 inventory deliverable. A customer can run it once, get auditable value, and be under no obligation to adopt the rest of the stack. That asymmetry — high standalone value, near-zero adoption friction — is the textbook shape of an on-ramp tier.

The recommendation is to formalize a **Discovery tier** distinct from the four-tier GBP+FTE pricing structure: free or low-cost (e.g. one scan per environment per month), output capped to the inventory report and the corresponding `shadow_agent.discovered` Witness events, with the upgrade path being the Witness/Enforce/Reflect bundle as the customer moves from "I now know what I have" to "I need governance over it." This converts the EU AI Act Art 16(c) record-keeping pressure into a structured upsell while keeping Observer Mode as the natural next step. **Suggest opening a dedicated pricing-architecture ticket** to amend `project_obexgate_pricing_architecture.md` and the dual-contract structure with Niti Logic accordingly; this note is the rationale stub, not the formal proposal.
