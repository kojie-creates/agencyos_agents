# Voice Of Kojie — Sequencing Plan

**Status:** Canonical reference for WQ-UNI-246
**Authored:** 2026-04-20 (Architect)
**Parent ticket:** WQ-UNI-246 (umbrella / program spine)
**Preconditions:** Feature lock declared (WQ-UNI-237, closed). Pre-launch P0 gates (190/191/192/184/189) all closed.

## 1. Purpose

WQ-UNI-246 is a multi-ticket program spine, not a single engineering task. This doc maps
the existing P0/P1 UX + commercial tickets into sequenced phases and declares which
net-new child tickets are required to reach first-customer-ready posture (IDA MVP).

Pricing/tier structure is out of scope here — settled in the OBEXGATE pricing
architecture memo (see user memory `project_obexgate_pricing_architecture.md`).
**NOTE 2026-05-02:** Original 4-tier GBP+FTE structure superseded by 5-tier USD
pricing (Starter/Growth/Mid-market/Enterprise/Regulated) + add-ons. Pricing memory
file updated to reflect current structure.

## 2. Phase Map

### Phase 0 — Pre-launch gates (COMPLETE)
All closed; retained here for traceability.
- WQ-UNI-190 injection gate — closed
- WQ-UNI-191 hash-chain log — closed
- WQ-UNI-192 governance-plane RBAC — closed
- WQ-UNI-184 Tier-1 never-exceptionable — closed
- WQ-UNI-189 capability narrative reconciliation — closed

### Phase 1 — Product identity & boundary (in flight)
Must land before any first-customer packaging.
- WQ-UNI-235 — Product boundary contract (OBEXGATE provides / customer owns) [architect]
- WQ-UNI-236 — Product architecture declaration (OBEXGATE / Niti Logic / PRISM / EVF naming) [architect]
- WQ-UNI-234 — Onboarding content tracks (SMB + Enterprise) [architect]

### Phase 2 — Accessibility posture
Blocking P0s first, then broad WCAG conformance, then public statement.
- WQ-UNI-228 — PRISM decision-trace screen-reader a11y (P0) [engineering]
- WQ-UNI-229 — Enforcement gate session-timeout warning (P0) [engineering]
- WQ-UNI-232 — WCAG 2.2 AA general UI conformance (P1) [architect]
- WQ-UNI-231 — PDF/UA compliance for exported reports (P1) [architect]
- **NEW:** Accessibility statement publication (see Phase 5)

### Phase 3 — Deployment topology & admission
Already decomposed under Pillar 5 — reused here, not re-ticketed.
- WQ-UNI-288 — Deployment/jurisdiction admission-gate design contract [engineering]
- WQ-UNI-289 — Wire DeploymentContract into EnforcementGate [product_steward]
- Topology options (on-prem / sovereign cloud / partner cloud / federated) frozen in
  user memory `project_obexgate_deployment_topology.md`.

### Phase 4 — Commercial infrastructure
Tier structure already settled (see §1). These are integration/wiring tickets.
- WQ-UNI-218 — Usage metering framework (events-based billing surface) [engineering, existing]
- **NEW:** Stripe / billing integration — wire pricing architecture + metering into Stripe
- **NEW:** SOC 2 scope declaration for OBEXGATE (separate from Niti Logic's scope)

### Phase 5 — Public-facing posture
Blocks first enterprise conversation.
- **NEW:** Accessibility statement publication (depends on 228/229/232/231 landed or in-progress with attestation)

## 3. Dependency Edges

- Phase 1 (235/236) precedes Phase 5 a11y statement (naming in statement must match declaration).
- Phase 2 P0s (228/229) must close before accessibility-statement publication.
- Phase 4 Stripe wiring depends on 218 (metering) landing AND pricing memo (already locked).
- Phase 3 topology (288/289) is independent of Phase 4 but both precede first-customer go-live.
- SOC 2 scope ticket depends on Phase 1 boundary (235/236) — scope cannot be drawn until boundary is declared.

## 4. Feature-Lock Posture

Per WQ-UNI-237, no new product-feature tickets after 2026-04-15. Child tickets under
Phase 4 + Phase 5 are commercial-infrastructure and compliance-posture, explicitly
exempt under the 237 exception list. P0s/bugs/UX/demo exemptions cover Phase 2.

## 5. Closure Model for WQ-UNI-246

WQ-UNI-246 becomes an umbrella/tracking ticket. It closes when:
1. All Phase 1 tickets are closed.
2. All Phase 2 P0s (228, 229) are closed; P1s (231, 232) are either closed or explicitly deferred by Kojie.
3. Phase 3 (288, 289) closed.
4. Phase 4 metering (218) + Stripe-integration child + SOC 2 scope child closed.
5. Phase 5 a11y-statement child closed.

Routing: returns to product_steward as umbrella tracking (not engineering).

## 6. Out of Scope For This Doc

- Pricing tier values — frozen in pricing-architecture memo.
- Tetrad/Witness code decomposition — separate track.
- Framework-library wedge product — separate track.
- Regulatory map publish gate — separate track (see user memory).
