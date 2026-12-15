# Praesidium "AI Control Stack" vs OBEXGATE "Action Governance Field"

**Date:** 2026-04-20
**Audience:** Amelie (Niti Logic)
**Purpose:** Structural comparison of Praesidium's stack-layer positioning against OBEXGATE's per-action field model.

---

## 1. The two positioning frames at a glance

| Axis | Praesidium AI Control Stack | OBEXGATE Action Governance Field |
|---|---|---|
| Core metaphor | Vertical stack / foundation layer | Radial field / invariants around an action |
| Governance locus | A **layer beneath** the AI stack | A **field around every action** |
| Unit of governance | The system / platform | The individual AI action |
| Flow model | Bottom-up: control enables intelligence | Non-linear: governance surrounds execution |
| Position of control | Centralized foundation | Distributed, per-action |
| Governance primitives | 5 generic: execution control, policy, authorization, audit, provenance | 6 structured pillars: Assess, Enforce, Witness, Consequence Ownership, Explain, Sovereign |
| Primary failure mode addressed | Absence of a control layer | **Bypass** of a control layer |
| Accountability model | Audit + provenance (post-hoc) | Consequence ownership (pre-bound, non-transferable) |
| Verification model | Implicit — audit trail after the fact | Explicit — independent Witness, externally verifiable |
| Explanation | Not named as a pillar | First-class: regulator-legible per-action (PRISM surface) |
| Sovereignty / topology | Not named | First-class pillar (operator-controlled deployment) |
| Tagline | "Intelligence decides. Control governs." | "Action binds. Governance persists." |

---

## 2. What Praesidium has that OBEXGATE's card doesn't foreground

- A **clean stack diagram** (5 layers) that resonates with how buyers already think about AI platforms.
- Simple analogy: "the missing layer" — easy to slot alongside Stripe (payments), Auth0 (identity), Datadog (observability).
- Visual parity with diagrams buyers have seen before. Low cognitive load in a first meeting.

This is a real advantage for initial buyer comprehension. OBEXGATE's six-pillar radial is structurally stronger but requires more setup to explain.

## 3. What OBEXGATE has that Praesidium structurally cannot claim

1. **Action-level binding.** A stack layer governs what passes through it. An action an agent takes on its own — out-of-band call, unsanctioned tool invocation, side-effect — does not traverse the stack layer. OBEXGATE binds at the action, so there is no "around the side" path.

2. **Witness as an independent primitive.** Praesidium's audit is a side-effect of its control layer — the same author verifying its own claims. OBEXGATE's Witness tetrad (Deed → Witness → Testimony → Arbiter) enforces that the author of a claim cannot be its final verifier. This is what makes evidence admissible, not just collected.

3. **Consequence Ownership.** Praesidium has "authorization" (who was allowed to act). OBEXGATE has ownership (who is accountable for the outcome). These are different objects. Ownership is non-transferable and persists after execution — the bind survives the action.

4. **Explanation as a pillar, not an export.** Regulator-legible justification is a governance primitive (PRISM), not a report generator bolted onto an audit log.

5. **Sovereignty / deployment topology.** OBEXGATE makes jurisdiction and topology a governance object — on-prem, sovereign cloud, partner cloud, federated. Praesidium doesn't name it; implicitly one-size-fits-all SaaS control, which is a non-starter for regulated jurisdictions that cannot export data to a US control plane.

6. **Six dimensions vs five.** Praesidium's five collapse into OBEXGATE's Assess + Enforce + Explain (roughly). Witness, Consequence Ownership, and Sovereign have no mapping in Praesidium — they are the differentiators.

---

## 4. The structural critique OBEXGATE makes of Praesidium — using Praesidium's own words

Praesidium's right panel states:

> "Unauthorized actions create unseen risk."
> "Unpredicted consequences erode trust."
> "Gray zones of responsibility break accountability."
> **"Nothing breaks technically. But governance does."**

Each of these is a failure mode of the layered model they are selling.

- A layer beneath the stack governs what passes through it. It does not govern what an agent does on its own.
- "Nothing breaks technically, but governance does" is the admission: the control layer is intact, and yet governance fails.

That is the OBEXGATE thesis in Praesidium's own words. OBEXGATE's right panel maps 1:1 as the rebuttal:

| Praesidium warning | OBEXGATE answer |
|---|---|
| Unauthorized actions create unseen risk | Enforcement: runtime intervention at every action |
| Unpredicted consequences erode trust | Witness + Explain: independent verification + regulator-legible justification |
| Gray zones of responsibility | Consequence Ownership: every action bound to an accountable owner |
| Nothing breaks technically, but governance does | Action-level binding: governance cannot be bypassed by acting outside the stack |

---

## 5. Positioning summary

- **Praesidium** is selling a **horizontal infrastructure layer** — same shape as observability, identity, billing. Easy to buy, easy to bypass. Their diagram is a familiar container.
- **OBEXGATE** is selling a **per-action structural invariant** — a shape buyers haven't seen before, harder to explain in one slide, but Praesidium cannot claim it without rebuilding as OBEXGATE.

**Competitive move:** use Praesidium's diagram as the *setup* (the stack view is familiar and already in the buyer's head) and OBEXGATE's field as the *payoff* (what the stack view cannot catch). Their deck hands us the problem statement; ours is the structural answer.

---

## 6. Open questions for Amelie

1. Does the six-pillar radial diagram read cleanly at first glance for regulator-side audiences, or should we produce a reduced three-pillar version (Assess / Enforce / Explain = EVF / InnerLight / PRISM) for non-technical stakeholders?
2. Is "Action Governance Field" the right external label, or should we lead with something more industry-legible (e.g. "Per-Action Governance") and use "Field" as the underlying model?
3. PRISM's role as the Explain pillar is under-foregrounded in the diagram. Worth adding a named component label inside the Explain dimension?
4. Does Niti Logic want to co-sign or independently review this positioning before we use it in external conversations?
