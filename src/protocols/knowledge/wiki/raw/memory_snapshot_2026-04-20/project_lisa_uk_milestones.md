---
name: Lisa / IDA first customer + UK contact milestones
description: Lisa / Indigenous Data Authority validation meeting happened 2026-04-20 3pm — outcome is OBEXGATE positioning IDA as first customer / design partner. UK contact still active.
type: project
originSessionId: 37bd4f3e-451c-4315-9a5a-3868438742d5
---
**IDA as OBEXGATE's first customer (established 2026-04-20):**

The 2026-04-20 3pm meeting — Kojie + Amelie Kingsbury Barry (Niti Logic) + Lisa Pizzoni (Indigenous Data Authority, Aotearoa New Zealand) — was a **discovery pass**, meeting 1 of N. Kojie's intent: position IDA as OBEXGATE's first design partner / prospective customer. Lisa confirmed some architectural claims (gatekeeper model, 3-tier certification, DUI-analog revocation/remediation, inclusion of inferred/derived data). Material commitment-bearing questions (structural vs. policy enforcement appetite, consent scope model, training-time vs. inference-time enforcement, IP/attribution protocols for tech partnership) are **unanswered and pending follow-up**. IDA is best described as a *prospective first design partner*, not a confirmed first customer.

**Meeting-confirmed answers:**

- **Q15 (structural vs. policy enforcement appetite):** Lisa wants **structural**. OBEXGATE's value prop lands — EVF as blocking gate, runtime enforcement at execution, continuous auditability. Make-or-break question; answered yes.
- **Q21 (partnership preconditions — what IDA needs from a tech partner):** answered via the four-topology framing. Lisa felt safest on Option 1 (on-prem Indigenous-owned/governed), open to Option 2 (sovereign cloud, Indigenous-controlled governance board with formal decision-rights — not contractual assurances). Options 3 and 4 exist as architectural possibilities but require strongest structural governance; Option 4 (federated) maps directly to Kojie's Witness tetrad. See `project_obexgate_deployment_topology.md`. This answers Q21 at the infrastructure-authority layer; IP / attribution / cultural-protocol components of Q21 remain open.
- **Q10 (collective Indigenous authority vs. individual data-subject rights under GDPR / LGPD / CCPA):** **both required simultaneously.** Dual-authority model — collective/tribal sovereignty adds scope; individual data-subject rights are binding floor. Neither supersedes the other. Individual GDPR Article 17 erasure must be honoured regardless of collective authority; collective authority applies additionally to community/cultural-scope data. Architectural implication: consent artifact carries both scopes (individual + collective fields, separate revocation paths), two distinct authorization gates, both must clear.
- **Q11 (consent scope / withdrawal) — partial:** consent lives at both individual and Nation/community level, layered and nested. Individual can withdraw individual consent at will. Collective consent withdrawal follows IDA's governance process. Residual open: exact scope boundary of "community / Nation" withdrawal (single Nation / consortium / iwi-level / other) — governance-authority mapping Lisa defines, not architecture.
- **Q3 (jurisdictional scope) — partial:** IDA operates across **Aotearoa New Zealand, Australia, and Canada** — three-jurisdiction scope. Each jurisdiction carries distinct Indigenous sovereignty law traditions. Legal-vs-moral weight boundary still to be clarified per jurisdiction.
- **Q9 (standards anchor) — partial:** **UNDRIP + OCAP + CARE** simultaneously. UNDRIP (UN international), OCAP (First Nations Canada — Ownership/Control/Access/Possession), CARE (GIDA international — Collective benefit/Authority to control/Responsibility/Ethics). Conflict-resolution rule when frameworks diverge: not yet specified; likely jurisdiction-dependent.
- **Q22 (IDA-certified platform pathway):** OBEXGATE undergoes review against IDA's framework — verifies governance properties protect identities at four lifecycle touchpoints (**collection, use, sharing, storage**) from actors capturing data without consent/transparency. Not an abstract certification label; concrete demonstration of execution-time enforcement at each point. Cultural principle: "for the people, the people, the people" — bar is "does the system actually serve the people it affects," not "are technical controls in place." Concrete stake: moko kauae and similar cultural identity markings capturable by facial-recognition systems carry whakapapa / Mana / iwi affiliation — extraction without consent extracts sacred cultural information.
- **Q14-adjacent:** "retrospective ethics processes fail" — ethics review happens before execution, not after. Reinforces Q15 structural-not-advisory answer.
- **Q23 (IDA funding) — partial:** IDA is a **non-profit** and receives **government money**. Constrains commercial arrangements (rules out revenue share / equity / endorsement-for-value / exclusive-partner framing).

**Commercial shape for OBEXGATE is NOT YET agreed with Amelie** — this is a working-gap as of 2026-04-20. What IS on record:
- A **subscription model** was discussed between Kojie and Amelie, but only in a *grassroots* context (smaller clients, bottom-up adoption) — not enterprise certification
- Kojie's guess at IDA collaboration value: **data patterns + framework validation + first-mover credibility in emerging Indigenous-data-governance market — not direct customer revenue from IDA**
- IDA gives OBEXGATE: reference architecture, deployment coverage of an emerging segment, compounding credibility
- IDA needs from OBEXGATE: **a demonstrable proof the system addresses the pain points Lisa named.** Lisa is not technical; privacy and security are paramount; abstraction does not land with her.
- **Q24 (fee model) — resolved 2026-04-20:** dual-contract structure agreed with Amelie. See `project_obexgate_pricing_architecture.md` for architecture (4-tier + hard caps + Observer Mode default + category-creator anchor). Do not route Q24 to Lisa follow-up.
- Q25 (timelines: pilot / first certification / formal partnership announcement) open — Lisa follow-up.

## Product target (established 2026-04-20)

**IDA is a certifying meta-authority, not an infrastructure operator.** IDA sets the governance bar; downstream Indigenous authorities (iwi, First Nations, Aboriginal communities, etc.) are sovereign and operate their own infrastructure independently.

**OBEXGATE's MVP target with IDA is narrow and specific: become IDA's own trusted governance appliance** — the tool IDA itself uses to operate its certification function. One customer (IDA), one deployment, one clear trust relationship. This is the concrete objective.

**Downstream Indigenous authorities and client orgs are NOT assumed OBEXGATE customers.** The governance space is new territory; little is established. OBEXGATE does not presume default placement at the downstream-authority tier or at the client-org tier. If adoption happens in those tiers, it is earned later — not planned-for in MVP.

## "Trusted governance appliance" — product form

Not SaaS. Not a platform. An **appliance** — packaged, deployable, self-contained unit IDA trusts enough to run as their own infrastructure:

- Self-contained / minimal external dependencies — IDA controls the environment
- Strong integrity boundaries — provably does what it says, resists tampering, emits verifiable traces
- Independently auditable from outside — IDA can certify their own instance
- Deployable under their control — Option 1 on-prem is the natural MVP topology
- Transparent in what it enforces — trust is earned through visibility, not marketing
- Commercial shape — closer to license + support than to subscription. Pricing-research with Amelie found no comparable (uniqueness = no anchor).

## Next-action orientation

The right next action toward IDA is **a concrete working demo**, not more architecture documents. Demo should target specific pain points Lisa named:
- Facial-recognition / image-ingest that attempts to capture moko-kauae-adjacent data and gets **blocked structurally at the collection boundary**
- Cross-boundary data-sharing attempt gated by the Arbiter (IDA-representative authority) and visibly does not proceed
- Trace output showing in plain language **why** the block happened (Witness/Testimony surfacing reasoning for a non-technical viewer)

The demo IS the WQ-UNI-338 integration contract made real. The architecture doc is downstream of the demo, not upstream of it. Build what can be shown; let the design doc catch up.

## Four-enforcement-point model (load-bearing architectural consequence)

IDA's operating vision: *"durable governance structures that embed Indigenous decision-making at the point of data collection, use, sharing, and storage, and preserve sovereignty for future generations."*

Four enforcement points map to Witness tetrad at each lifecycle stage:
- **Collection** — first Deed; Witness captures authority at ingress; Arbiter (IDA-certified policy) decides ingest.
- **Use** — subsequent Deeds; every downstream operation re-presents the authority question.
- **Sharing** — Arbiter gates cross-boundary release (federated / Option 4 topology).
- **Storage** — continuous Witness maintains ongoing attestation authority still holds (maps to `valid_until` + drift detection).

Temporal depth: "for future generations" — authority persists across generations, not bounded by individual lifetime. Connects to Governance Window paper's HNDL argument.
- **Gatekeeper model:** IDA is an execution-time gate, not advisory.
- **3-tier certification, DUI-analog lifecycle, inferred/derived data included in scope** — all confirmed.

**Consequence for OBEXGATE architecture:**

- IDA's enforcement architecture (Mana / Whakaae / Whakapapa / Haepapa — authority / consent / lineage / accountability) is a live deployment target, not just a cited existence proof
- The Āku/Ōku Framework (ā-category = things acted upon; ō-category = relationships of belonging that cannot be administered as property) must be a first-class concept in OBEXGATE's enforcement layer, not bolted on later
- OBEXGATE's three-layer architecture (substrate / enforcement / navigation) gets its first end-to-end test against IDA's requirements — proves or disproves that Kingsbury Barry's structural thesis generalizes beyond the incentive-inverted sectors (healthcare / finance / government) described in "The Governance Window"
- Lisa's framing (per The Governance Window §3.2): *"legitimacy must be evidenced, embedded, and enforced at execution, and independently auditable on a continuous basis."* OBEXGATE must actually do this for IDA, not describe it

**OBEXGATE IP stack (corrected 2026-04-20):**

OBEXGATE = **EVF + InnerLight (Witness) + PRISM**. Three-component IP stack only.
- Kojie — InnerLight / Witness (enforcement), substrate architecture, OBEXGATE integration
- Amelie / Niti Logic — EVF (Assess) + PRISM (Explain) under inbound license

**Lisa / IDA is NOT part of the OBEXGATE IP stack.** Lisa's role is:
- **Customer-side relationship:** prospective first design partner; OBEXGATE's MVP target is to become IDA's trusted governance appliance
- **Cited external reference:** Āku/Ōku framework captured at `context/governance/references/pizzoni_2026_aku_oku_framework.md` with attribution and open-permission flags

Earlier "three-party IP stack" framing was drift — conflated customer relationship with IP ownership. Correcting.

**How to apply:**

- Do not treat IDA as an abstract case study. It is the actual first deployment.
- Any architecture decision that would fail IDA's requirements (ā/ō classification, four-principle certification, continuous enforcement, independent audit) is wrong regardless of how well it serves hypothetical healthcare/financial customers.
- New tickets may need to flag "IDA-blocking" when they gate first-deployment readiness.
- Cite The Governance Window §3 (Kingsbury Barry 2026, DOI 10.5281/zenodo.19433302) for the existence-proof argument; cite Āku/Ōku Framework (Pizzoni 2026b) for the category-boundary concept.
- Lisa's direct engagement is now operational input, not just citation permission. Future decisions about her framework's representation in OBEXGATE require her consultation.

**UK contact (unchanged from prior memory):**

Has clients ready who need what OBEXGATE provides. Meeting scheduled (date TBD). Amelie: *"Get on it fast and treat it as a design input, not just a sales call."* First potential paying enterprise customer. UK contact feedback should inform WQ-UNI-225 (UK regulatory layer) scope.
