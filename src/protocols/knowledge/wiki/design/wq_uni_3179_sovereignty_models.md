# Sovereignty Models — Survey and Pluggable Template Recommendation

**WQ ticket:** WQ-UNI-3179 (P2)
**Stage:** architect (research deliverable, §4.5b Kind B — no runtime code)
**Created:** 2026-05-08
**IP Owner:** Kojie / InnerLight OS
**Lock list enforced:** No changes to `runtime/` or `context/governance/`. Document lives in `knowledge/wiki/design/` only.
**Companions:** `indigenous_deployment_strategy.md` (WQ-UNI-462), `ida_data_sovereignty_posture.md`, `project_obexgate_deployment_topology.md`, `project_aku_oku_scope_indigenous_only.md`, `project_obexgate_multi_tenancy.md`.

---

## 1. Purpose and Scope

### 1.1 Problem statement

OBEXGATE's Phase-3 pre-gate currently activates only when the tenant context carries Indigenous data scope (per `project_aku_oku_scope_indigenous_only.md`). The pre-gate enforces dual-authority (individual data-subject rights + collective Indigenous authority) against the ā/ō structural distinction.

Two open architectural questions follow:

1. Which **sovereignty frameworks** must be representable in the pre-gate slot for current and near-horizon customers (IDA Aotearoa NZ, Australia, Canada; EU pilot; UK clients)?
2. How is the Phase-3 pre-gate **generalized to a pluggable authority template** so non-Indigenous group authorities (covered-entity / fiduciary / platform-operator) attach via the same contract without code forks?

### 1.2 What this document is

A bounded research survey + pluggable-template recommendation. Outputs are structural constraints for Engineering — no production code is mandated by this document.

### 1.3 What this document is NOT

- Not a regulatory compliance opinion. Where I cite GDPR Art 22 / EU AI Act articles, the cited articles are framing for engineering scope, not a legal interpretation.
- Not a replacement for `ida_data_sovereignty_posture.md`. That document remains the IDA-specific guarantee statement; this document sits one level up.
- Not a definitional pass on ā/ō boundaries. That definitional work is Lisa's per Q4 reply (`project_aku_oku_obexgate_operational_plan.md`).

---

## 2. Indigenous Data Sovereignty Frameworks Surveyed

### 2.1 UNDRIP (UN Declaration on the Rights of Indigenous Peoples, 2007)

- International instrument. Articles 3, 18–19, 31 establish self-determination, FPIC (Free Prior and Informed Consent), and right to maintain/control/protect cultural heritage including traditional knowledge.
- For OBEXGATE: provides the **legitimacy floor** that justifies treating Indigenous collective authority as more than a contractual courtesy. Does not specify enforcement primitives.
- Pluggable-slot mapping: contributes to `authority_basis` provenance but not to enforcement mechanics.

### 2.2 CARE Principles (GIDA, 2019)

- **C**ollective benefit / **A**uthority to control / **R**esponsibility / **E**thics.
- Designed to complement FAIR (Findable/Accessible/Interoperable/Reusable) — CARE is people/purpose, FAIR is data/technical.
- For OBEXGATE: most directly mappable to enforcement primitives. "Authority to control" maps to the dual-authority gate; "Responsibility" maps to Witness/PRISM trace requirement; "Ethics" connects to Phase-3 pre-gate. "Collective benefit" is a tenant-policy input, not a runtime check.
- Pluggable-slot mapping: provides the closest 1:1 with the Phase-3 contract surface.

### 2.3 OCAP (First Nations Information Governance Centre, Canada)

- **O**wnership / **C**ontrol / **A**ccess / **P**ossession of First Nations data.
- Stronger than CARE on physical-possession/locality requirements — implies federated or community-held storage (Topology Option 4 in `project_obexgate_deployment_topology.md`).
- For OBEXGATE: drives data-residency constraint into the authority record itself, not just deployment config. Possession ≠ access; the system must track both.
- Pluggable-slot mapping: adds a `possession_authority` field to the dual-authority record, distinct from `access_authority`.

### 2.4 Te Mana Raraunga (Māori Data Sovereignty Network, Aotearoa NZ)

- Six principles: rangatiratanga (authority), whakapapa (relationships), whanaungatanga (obligations), kotahitanga (collective benefit), manaakitanga (reciprocity), kaitiakitanga (guardianship).
- Operationalized via IDA (Lisa Pizzoni). Direct binding to OBEXGATE's first deployment.
- For OBEXGATE: this is the framework Phase-3 was built to enforce. ā/ō structural distinction (`project_aku_oku_obexgate_operational_plan.md`) sits inside this frame.
- Pluggable-slot mapping: reference implementation of the slot. Other Indigenous frameworks bind by analogy.

### 2.5 Maiam nayri Wingara (Australia)

- Aboriginal and Torres Strait Islander Data Sovereignty principles; published 2018 communique.
- Emphasises data as both a means (governance instrument) and an end (cultural artifact). Explicit on data being subject to laws of the Nations from which it was collected.
- For OBEXGATE: introduces `nation_of_origin` as a first-class authority dimension distinct from current-jurisdiction. Implies routing decisions follow data origin, not data location.
- Pluggable-slot mapping: contributes `origin_authority` field.

### 2.6 First Nations Data Governance Centre (Canada)

- Implements OCAP at federation level; certifies First Nations community governance bodies; operates the FNDA.
- Structurally analogous to IDA: a meta-authority that certifies downstream community authorities. **Confirms IDA-shape generalizes** — this is an existing analogue, not a hypothetical.
- For OBEXGATE: validates the multi-tier authority pattern (meta-authority → community-authority → individual). Slot must support hierarchical authority resolution, not flat.

### 2.7 Convergent primitives across Indigenous frameworks

| Primitive | UNDRIP | CARE | OCAP | Te Mana Raraunga | Maiam nayri Wingara |
|---|---|---|---|---|---|
| Collective authority distinct from individual | yes | yes | yes | yes | yes |
| FPIC / consent at point of collection | yes | yes | yes | yes | yes |
| Cultural / relational data class | implicit | yes | yes | yes (ō) | yes |
| Data residency / possession requirement | implicit | implicit | explicit | yes | yes |
| Responsibility for downstream use | yes | yes | yes | yes (kaitiakitanga) | yes |
| Auditability / trace | implicit | yes | yes | yes | yes |

All five frameworks share a structural core. Differences are weight and articulation, not substance.

---

## 3. EU AI Act Compatibility

### 3.1 Where Indigenous frameworks mesh with EU AI Act

- **Art 9 (Risk management)** — CARE's "Responsibility" + Te Mana Raraunga's kaitiakitanga align with continuous risk monitoring; both demand ongoing rather than one-shot review.
- **Art 13–14 (Transparency, human oversight)** — directly compatible. PRISM trace-to-plain-language is the shared enforcement mechanic.
- **Art 16–17 (Risk-management system, quality management)** — substrate-level. Indigenous frameworks operate at authority-layer, not implementation-layer. No conflict.
- **Art 50 (Transparency obligations)** — Indigenous FPIC is a stronger transparency standard than Art 50; satisfying Indigenous bar satisfies Art 50 by construction.

### 3.2 Where Indigenous frameworks clash with EU AI Act

- **GDPR Art 22 (Solely automated decision-making)** + **EU AI Act Art 14 (Human oversight)** — both centre individual data-subject rights with individual-recourse remedies. **Collective authority does not have a direct article home.** The dual-authority model in OBEXGATE addresses this by making collective authority *additive* — never substituting for individual rights, only adding a second gate.
- **GDPR Art 17 (Right to erasure)** — requires individual erasure on demand. ō-category data carries collective stake (e.g. moko kauae imagery). Compromise pattern from `project_aku_oku_obexgate_operational_plan.md`: individual erasure is honoured immediately; collective record (existence-of-record, not content) may persist for whakapapa/lineage continuity if collective authority requires. This is a tenant-policy decision, not a system decision.
- **EU AI Act Annex III high-risk classification** — focuses on individual-impact categories. Collective-impact harm (e.g. cultural-identity model training) is not separately recognised. Indigenous framing fills this gap; EU framing does not actively prevent it but does not require it.
- **Cross-border transfer (GDPR Chapter V)** — adequacy decisions are state-to-state. Indigenous data sovereignty is Nation-to-state, which has no direct mechanism. Practical handling: data-residency contracts at deployment level (Topology Option 1/2/4) substitute for absent regulatory mechanism.

### 3.3 Net assessment

EU AI Act is **compatible-but-silent** on Indigenous collective authority. Phase-3 pre-gate adds enforcement above the Act's floor without violating it. The architectural risk is asymmetric: a system designed only against EU AI Act fails Indigenous sovereignty bar; a system designed against Indigenous sovereignty bar over-satisfies EU AI Act on the affected data classes.

---

## 4. UK DPA / UK GDPR Overlay

- UK GDPR mirrors GDPR substantively post-Brexit; UK DPA 2018 layer adds limited derogations.
- **UK GDPR Art 22** is materially identical to EU GDPR Art 22 — open ticket WQ-UNI-3044 (per `project_uk_smcr_eu_overlap_pattern.md`) addresses the ADM gap.
- **No UK-specific Indigenous data sovereignty regime** — UK has no recognised Indigenous-Nation framework to plug into.
- For OBEXGATE: the UK overlay does not require a distinct sovereignty model. It rides the same individual-rights floor as EU. UK pilot tenants configure the Phase-3 pre-gate as **disabled** (non-Indigenous scope) and inherit the EU/GDPR + SMCR/FCA/PRA stack per `project_uk_smcr_eu_overlap_pattern.md`.

---

## 5. Convergence Analysis — Universal vs Sovereign-Specific Controls

### 5.1 Universal controls (all surveyed regimes)

- Authority-validation gate at decision time (not advisory)
- Plain-language decision trace per consequential decision
- Tamper-evident audit log
- Individual data-subject rights (consent, access, rectification, erasure)
- Transparency at point of collection
- Drift / normalisation detection on authority erosion

### 5.2 Sovereign-jurisdiction-specific controls

| Control | Indigenous frameworks | EU AI Act / GDPR | UK GDPR / DPA | Observation |
|---|---|---|---|---|
| Collective-authority gate | required | absent | absent | Phase-3 pre-gate, Indigenous-only |
| Cultural / relational data class (ō-category) | required | absent | absent | classification-time, Indigenous-only |
| Possession ≠ access distinction | OCAP-required | absent | absent | OCAP-tenant-only |
| Nation-of-origin authority | Maiam nayri Wingara | absent | absent | optional, configured per tenant |
| Article 22 ADM individual recourse | implicit (FPIC stronger) | required | required | always-on, never disabled |
| Annex III high-risk classification | absent | required | absent (UK floor lighter) | EU-tenant-only; UK ride-along |
| FCA/PRA SMCR overlay | absent | absent (EU has DORA-adjacent) | required | UK-financial-tenant-only |

### 5.3 Implication

The pluggable Phase-3 pre-gate slot must accept **0..N authority-layer plugins** stacked above the always-on individual-rights floor. Plugins are compositional, not exclusive. A single tenant in Aotearoa NZ may stack: Te Mana Raraunga (Indigenous) + EU AI Act (if exporting to EU) + UK GDPR (if UK clients) + GDPR (always). Each plugin contributes its own gate; all gates must clear.

---

## 6. Pluggable Template Proposal

### 6.1 Slot contract (structural, not code)

A **sovereignty-authority plugin** registers against the Phase-3 pre-gate slot and exposes the following surface:

| Field | Type | Purpose |
|---|---|---|
| `plugin_id` | str | unique identifier (e.g. `te_mana_raraunga`, `care_principles`, `ocap`, `eu_ai_act_collective`) |
| `activation_predicate` | callable | given tenant context + data scope, returns whether plugin applies |
| `data_classifier` | callable | classifies inbound data items into plugin-specific categories (e.g. ā/ō, public/community/sacred, OCAP-possessed) |
| `authority_resolver` | callable | given classified data + action, identifies which authority body must clear the action |
| `decision_gate` | callable | given resolved authority + presented evidence, returns allow/deny/needs-more-evidence |
| `trace_emitter` | callable | emits PRISM-compatible plain-language record naming the plugin and its grounds |
| `withdrawal_handler` | callable | propagates authority revocation when the plugin's authority body changes posture |
| `attribution_record` | static | names framework, citation, attribution discipline (per `project_aku_oku_obexgate_operational_plan.md`) |

### 6.2 Always-on individual-rights floor (NOT a plugin)

The individual-rights floor (GDPR/UK GDPR/LGPD/CCPA equivalents) is **not** a plugin — it is the substrate. Plugins layer above it. Individual erasure, individual consent withdrawal, and individual access requests bypass plugin gates and are honoured directly.

### 6.3 Composition rules

1. **All plugins gate.** When >1 plugin activates, all must clear independently. No weighted voting.
2. **Plugins cannot weaken the individual-rights floor.** A plugin that says "erase no" cannot override an Article 17 erasure request.
3. **Plugins compose additively.** Stacking Te Mana Raraunga + EU AI Act adds gates; it does not produce a merged gate.
4. **Activation is data-scoped, not tenant-global.** Within one tenant, some data may activate Phase-3 (Indigenous scope) and other data may not. Same tenant, different routes.
5. **Plugin failure is plugin-local.** A plugin returning `needs-more-evidence` halts the action with that plugin's plain-language reason; other plugins do not paper over it.

### 6.4 Generalization beyond Indigenous frameworks

The slot accepts non-Indigenous group authorities by the same contract:

| Tenant domain | Plugin candidate | Group-authority body |
|---|---|---|
| Healthcare | `hipaa_covered_entity` | Covered entity + BAA scope |
| Finance (UK) | `fca_smcr` | FCA/PRA + Senior Manager regime |
| Platform governance | `platform_operator_authority` | Platform's governance board + audit regime |
| EU public-sector | `public_sector_proportionality` | Member-state designated authority |

These are not Indigenous-data plugins — they are non-Indigenous applications of the same compositional pattern. Phase-3 remains *Indigenous-only* in the sense that **only Indigenous data scope activates Indigenous plugins**; the slot mechanism itself is universal.

### 6.5 What this is NOT

- Not a request to refactor existing code. The slot contract is a target shape; current `runtime/compliance/aku_oku/ucl013_bridge.py` is a single-plugin hardcoded reference implementation. Migration path is additive: introduce the slot registry, port aku_oku into it as plugin #1, then add further plugins per ticket.
- Not a request to ship multi-plugin stacking before MVP. IDA MVP is single-plugin (Te Mana Raraunga via aku_oku). Slot contract is the **shape we do not paint into a corner**, not the shape we ship on day one.

---

## 7. Recommendations

### 7.1 For IDA MVP (immediate)

- **Plugin set:** `te_mana_raraunga` (via existing aku_oku module) + always-on individual-rights floor (NZ Privacy Act 2020 + GDPR-equivalent).
- **Topology:** Option 1 on-prem (per `project_obexgate_deployment_topology.md`).
- **Slot contract:** not required to be implemented. Document target shape in design notes; do not refactor existing module.
- **Engineering scope:** none from this ticket. WQ-UNI-3179 closes on architect-stage research delivery.

### 7.2 For EU pilot (near-horizon)

- **Plugin set:** EU AI Act gates (Art 9/13/14/16/17/50/Annex III) + GDPR floor. **No** Indigenous plugin (data scope does not trigger Phase-3).
- **Pre-gate behaviour:** Phase-3 bypass to Phase-4 admissibility, per `project_aku_oku_scope_indigenous_only.md`.
- **Article 22 ADM:** open ticket WQ-UNI-3044 (UK) and EU-equivalent must close before EU pilot tenant can rely on pre-gate.

### 7.3 For mixed deployments (Aotearoa NZ tenant exporting to EU)

- **Plugin set:** Te Mana Raraunga + EU AI Act + GDPR. Three gates stacked. All clear independently.
- **Data routing:** ō-category data must not cross EU adequacy boundary unless plugin authority resolver explicitly clears cross-border transfer. Default deny.
- **Trace:** PRISM emits one record per plugin contribution; aggregator surfaces all three to the tenant's auditor.

### 7.4 For UK clients (UK contact pipeline)

- **Plugin set:** UK GDPR floor + FCA/PRA SMCR overlay (where applicable, per `project_uk_smcr_eu_overlap_pattern.md`). No Indigenous plugin.
- **WQ-UNI-3041** (SMF designation) and **WQ-UNI-3044** (UK GDPR Art 22 ADM) gate UK pilot readiness.

---

## 8. Engineering Constraints (downstream)

This document produces **no engineering ticket on its own** — it is an architect-stage research deliverable (§4.5b Kind B). When a follow-on engineering ticket is opened to introduce the slot registry, the constraints below apply:

1. **Do not relocate** `runtime/compliance/aku_oku/`. The slot registry composes around it; aku_oku becomes plugin #1.
2. **Always-on individual-rights floor is substrate, not a plugin.** Implement at gate-substrate level, not as a registered plugin.
3. **Plugin activation is data-scoped.** Activation predicate runs per data item, not per tenant session.
4. **Trace attribution is mandatory.** Every plugin contribution to a gate decision MUST be named in the PRISM trace with framework citation. Per `project_aku_oku_obexgate_operational_plan.md`.
5. **Withdrawal propagation is plugin-local.** A plugin cannot revoke another plugin's authority; only its own.
6. **No silent merges.** When plugins stack, the trace shows N records, not 1 merged record.
7. **Codebase-multi-tenancy is required.** Per-tenant plugin configuration; no code forks per tenant. Per `project_obexgate_multi_tenancy.md`.

---

## 9. Open Questions (deferred, NOT blockers)

1. **Conflict-resolution rule** when two plugins disagree (e.g. Te Mana Raraunga collective-stake retention vs GDPR Art 17 individual erasure). Working answer: individual floor wins on its own scope; collective authority retains existence-of-record only. Lisa to confirm definitionally for IDA pilot scope. (`project_aku_oku_obexgate_operational_plan.md` Inputs-owed list.)
2. **Plugin certification process** — who certifies that a `te_mana_raraunga` plugin is faithful to Te Mana Raraunga? Working answer: IDA-analogue meta-authority for each framework; for Indigenous frameworks, a four-touchpoint certification (collection/use/sharing/storage) per Q22.
3. **Plugin-versioning** — frameworks evolve; plugin versions must be traceable in the audit log. Defer to engineering scope.

---

## 10. Closing Position

The Phase-3 pre-gate is already operating as a **template for one** (aku_oku). The work to generalize it to a **template for N** is structural-only: register a slot, port aku_oku into it, leave the floor in place. This document defines the slot contract and the activation rules. No engineering required to close WQ-UNI-3179 — only architect-stage acceptance and packet-level handoff.

The pluggable shape is necessary because we already see, in surveyed frameworks, **five Indigenous regimes that share 80% of primitives but differ in articulation**, and **non-Indigenous regimes (HIPAA / FCA-SMCR / EU AI Act collective gaps) that bind to the same compositional contract**. Painting Phase-3 into Te-Mana-Raraunga-only shape forecloses the second, third, and Nth deployment. Painting it into "everyone" shape forces Indigenous epistemic framing onto non-Indigenous data flows, which is wrong by design. The slot contract is the only configuration that satisfies both constraints.

---

**End of document.**
