# Multi-Jurisdiction Sovereign LLM Architecture for OBEXGATE -- Research Artifact

**Ticket:** WQ-UNI-3188 (P4)
**Stage:** Engineering
**Date:** 2026-05-22
**Status:** Research artifact -- not implementation

---

## 1. Scope and Limitations

This document maps the implications of deploying OBEXGATE's governance runtime
across multiple legal jurisdictions where LLM inference may occur. It is a
**research artifact**, not an implementation plan, architectural design, or
legal opinion. Assumptions are stated explicitly; gaps are documented as such.

### 1.1 Assumptions

1. OBEXGATE operates as an evidence-floor governance layer, not as a model
   provider or inference platform.
2. The LLM being governed runs in a deployment topology defined by OBEXGATE's
   Sovereignty node (Local -> LAN -> Enterprise -> Cross-Jurisdiction Roaming).
3. Multi-jurisdiction means: the LLM processes data or makes decisions that
   cross legal boundaries (e.g., EU citizen data processed on US infrastructure,
   AI decision affecting Australian subject from Canadian-hosted model).
4. OBEXGATE enforces governance at the execution boundary -- it does not
   adjudicate jurisdictional disputes.

### 1.2 Limitations

- No legal advice is offered. Jurisdictional analysis is structural, not
  attorney-work-product.
- Jurisdictional comparison is limited to frameworks where OBEXGATE already
  has runtime modules (EU AI Act, GDPR, UK SMCR, NIST AI RMF, SOC 2, ISO 42001).
- The Cross-Jurisdiction Roaming topology tier is roadmap-only --
  implications below assume that tier exists.
- This research does not address model-export controls, training-data
  jurisdiction, or copyright.

---

## 2. Jurisdictional Landscape

### 2.1 Jurisdictions with OBEXGATE runtime coverage

| Jurisdiction | Key Framework | Module | Enforcement Depth |
|---|---|---|---|
| European Union | EU AI Act | `runtime/compliance/eu_ai_act/` | Articles 9, 13, 14, 16, 17, 26, 29, 31, 50, 72 |
| European Union | GDPR | `runtime/compliance/gdpr/` | Articles 5, 13, 14, 17, 20, 22, 25 |
| United Kingdom | SMCR / FCA / PRA | `runtime/compliance/` (via EU AI Act overlap) | Partial -- SMF designation (3041) incomplete |
| United States | NIST AI RMF | `runtime/compliance/nist/` | Govern, Map, Measure, Manage, plus incident response, privacy, supply chain |
| United States | SOC 2 | `runtime/reporting/soc2/` | TSC criteria mapped |
| International | ISO 42001 | `runtime/compliance/iso_42001/` | Clauses 4-10, Annex A controls |
| New Zealand | Te Tiriti / Indigenous data | `runtime/compliance/aku_oku/` | Āku/Ōku pre-gate for Indigenous data scope |
| Canada | PIPEDA / OCAP | (via UNDRIP/CARE/OCAP pluggable pattern) | Not independently modeled |

### 2.2 Cross-jurisdiction conflict surfaces

When OBEXGATE governs an LLM whose inference path crosses jurisdictions,
the following conflicts are structurally present:

| Conflict | Example | Structural status |
|---|---|---|
| Data residency vs model location | EU data processed by US-hosted LLM | Sovereignty node (2) -- topology tier roadmap |
| Enforcement standard mismatch | EU AI Act "high-risk" vs NIST "manage" category | Governance node (1) -- framework cross-mapping partial |
| Right-to-deletion vs audit retention | GDPR Art 17 vs SOC 2 evidence retention | Memory node (6) -- expiry policy exists but not jurisdiction-aware |
| Human-in-the-loop location | SMCR SMF must be UK-based; EU DPO must be accessible | Agency node (3) -- role binding exists but not jurisdiction-filtered |
| Automated decision appeal | GDPR Art 22 vs no equivalent in US frameworks | Liability node (4) -- appeal path designed (3360) but not jurisdiction-routed |

---

## 3. Architectural Implications per Sovereignty Stack Node

### 3.1 Governance (node 1) -- Enforcement selectivity

**Implication:** The enforcement engine must be able to apply different rule
sets depending on where the governed action "lands" jurisdictionally. A single
action may trigger multiple framework evaluations.

**Current state:** OBEXGATE's enforcement gate evaluates against all active
frameworks. Framework-to-jurisdiction binding is implicit (framework name
implies jurisdiction). Explicit jurisdiction routing does not exist.

**Gap:** No jurisdiction-selector in the enforcement path. An action that is
compliant under NIST AI RMF but non-compliant under the EU AI Act cannot
currently route to different enforcement outcomes per jurisdiction --
it receives a combined evaluation and may fail on the stricter framework.

**Recommendation:** Add a `jurisdiction` field to the enforcement context
passed to the gate engine. When the deployment topology layer signals a
cross-jurisdiction inference, the enforcement gate evaluates per-jurisdiction
and produces a vector of outcomes, not a scalar.

### 3.2 Sovereignty (node 2) -- Cross-Jurisdiction Roaming topology

**Implication:** The fourth topology tier (Cross-Jurisdiction Roaming) is the
architectural prerequisite for multi-jurisdiction governance. Without it,
OBEXGATE can govern within a jurisdiction but cannot handle the transition
when data or decisions cross.

**Current state:** Local, LAN, and Enterprise tiers exist. Cross-Jurisdiction
Roaming is roadmap-only (Sovereignty Stack maturity §5.1 gap #4).

**Recommendation:** Scope the Cross-Jurisdiction Roaming tier as a
Sovereignty-class engineering ticket. Minimum viable: jurisdiction declaration
in deployment topology config, jurisdiction-transition event emission, and
jurisdiction-awareness in the evidence envelope (WQ-UNI-3274 cross-layer
evidence schema).

### 3.3 Agency (node 3) -- Jurisdiction-filtered role binding

**Implication:** Accountable Decision Makers and Information Providers are
jurisdiction-bound. An SMF in the UK cannot be the Decision Maker for a
US-only regulatory decision. A DPO registered in Germany cannot be the
Information Provider for data governed under NZ Indigenous data authority.

**Current state:** Role identity resolution (WQ-UNI-179) and authority
legitimacy (WQ-165) exist but are not jurisdiction-filtered. The human
accountability layer (WQ-UNI-3377 / runtime/evf/human_accountability.py)
binds named humans to decisions but does not check jurisdictional eligibility.

**Recommendation:** Add a `jurisdiction` field to the AccountableDecisionMaker
entity. The inventory-completeness check (3377 §5.5) should validate that the
bound Decision Maker's jurisdiction matches the system's jurisdiction context.
This is additive to the 3521/3522 workstream.

### 3.4 Liability (node 4) -- Cross-border consequence attribution

**Implication:** When a governed LLM action in jurisdiction A causes harm in
jurisdiction B, liability must be traceable across the boundary. Trust
receipts become cross-border liability receipts.

**Current state:** Liability node is the thinnest (Sovereignty Stack maturity
§5.1 gap #1). Incident records (3277) capture within-jurisdiction events.
No cross-border attribution model exists.

**Recommendation:** Promotable only after Agency jurisdiction-filtered role
binding is in place. The incident record schema (3277) should add
`affected_jurisdiction` and `originating_jurisdiction` fields. Trust receipts
should carry jurisdiction provenance.

### 3.5 Negotiation (node 5) -- Pre-action jurisdictional contract

**Implication:** Before a governed LLM action crosses a jurisdictional
boundary, the governance systems of both jurisdictions must agree on terms.
This is the Negotiation node's multi-jurisdiction function: real-time
contract formation between governance systems.

**Current state:** Negotiation protocol skeleton exists (3383) with
message catalog, state machine, and receipt subtype. Single-jurisdiction
only -- no multi-party jurisdictional negotiation modeled.

**Recommendation:** Extend the negotiation protocol to support
multi-jurisdiction pairings. The message catalog should include
`jurisdiction_proposal`, `jurisdiction_accept`, `jurisdiction_reject`,
and `jurisdiction_escalate` message types. Gated on Sovereignty
Cross-Jurisdiction Roaming.

### 3.6 Memory (node 6) -- Jurisdiction-aware evidence retention

**Implication:** Evidence retention policies differ by jurisdiction.
GDPR Art 17 (right to erasure) conflicts with SOC 2 evidence retention
requirements. OBEXGATE's evidence packager and witness chain must be
jurisdiction-aware.

**Current state:** Evidence packager produces jurisdiction-agnostic
bundles. Witness chain rotation (3200) is deferred. Expiry policy exists
(claims/expiry_policy.py) for claims but not for evidence records.

**Recommendation:** Add `jurisdiction` to the evidence envelope
(WQ-UNI-3274). Evidence retention policy should be configurable per
jurisdiction. Expiry sweeper should be jurisdiction-aware.

### 3.7 Reflection (node 7) -- Cross-jurisdiction learning

**Implication:** The reflection gate (3384) compares outcomes against
governing rules. In a multi-jurisdiction context, "expected outcome" may
differ by jurisdiction for the same action -- the gate must be
jurisdiction-aware.

**Current state:** Reflection gate exists as singleton (3384). Wiring audit
(3376) pending. Single-jurisdiction CONFIRMED | ANOMALOUS | DRIFTED output.

**Recommendation:** Extend reflection gate output to include
`per_jurisdiction` outcome when the governed action spans jurisdictions.
This is deferred until the preceding nodes have jurisdiction awareness.

---

## 4. Deployment Topology Implications

### 4.1 Current topology tiers

| Tier | Jurisdiction model | Enforcement model |
|---|---|---|
| Local | Single jurisdiction | On-device governance |
| LAN | Single jurisdiction | Network-local governance |
| Enterprise | Single jurisdiction (org) | Central governance server |
| Cross-Jurisdiction Roaming | Multiple jurisdictions | **Not built** |

### 4.2 Cross-Jurisdiction Roaming -- minimum viable definition

For the roaming tier to support the architectural implications in §3:

1. **Jurisdiction declaration:** Deployment config declares which jurisdiction(s)
   the governed system operates under.
2. **Jurisdiction transition event:** When inference or data crosses a boundary,
   an event fires. The event carries source jurisdiction, target jurisdiction,
   and the governed action payload.
3. **Per-jurisdiction enforcement:** The enforcement gate evaluates each
   jurisdiction's framework independently and produces a vector.
4. **Jurisdiction-aware evidence:** The evidence envelope tags each record
   with the jurisdiction it was produced under.
5. **Conflict resolution:** When jurisdictions produce conflicting enforcement
   outcomes, the stricter outcome wins by default (fail-closed). Override
   requires explicit jurisdiction-equalization authorization.

### 4.3 Deployment patterns

| Pattern | Description | OBEXGATE role |
|---|---|---|
| Sovereign cloud | All inference in one jurisdiction's cloud | Standard Enterprise tier |
| Federated sovereign | Inference distributed across jurisdiction-specific clouds | Requires Cross-Jurisdiction Roaming |
| Client-side sovereignty | Inference on end-user device; governance at device boundary | Local tier with jurisdiction metadata |
| Transit sovereignty | Inference passes through intermediate jurisdiction (e.g., CDN edge) | Requires jurisdiction-transition events |

The InDA partnership (2026-05-18) targets Sovereign Cloud for NZ Indigenous
data -- this is Enterprise tier, not Cross-Jurisdiction Roaming.
Cross-Jurisdiction becomes relevant when InDA data is processed by an
EU-hosted LLM for regulatory reporting.

---

## 5. Evidence and Admissibility

### 5.1 Evidence chain across jurisdictions

For an evidence record to be admissible across jurisdictions:

1. **Provenance:** The record must carry jurisdiction of origin.
2. **Chain integrity:** The Witness tetrad must not break at jurisdiction
   boundaries -- a Deed emitted in jurisdiction A must be verifiable in B.
3. **Translation:** Evidence format, regulatory vocabulary, and enforcement
   status must be translatable between jurisdictions without loss of fidelity.

### 5.2 Current admissibility posture

OBEXGATE's evidence chain (Witness tetrad + evidence packager + trust
receipts) is jurisdiction-agnostic. Records are verifiable regardless of
where they were produced, but they do not carry jurisdiction metadata.
This is sufficient for single-jurisdiction governance but insufficient
for multi-jurisdiction admissibility.

### 5.3 Minimum admissibility extension

Add three fields to the evidence envelope:
- `originating_jurisdiction: str` -- ISO 3166 country code
- `governing_framework: str` -- e.g., "EU_AI_ACT", "NIST_AI_RMF"
- `jurisdiction_transition: bool` -- whether this record was produced
  during a cross-jurisdiction transition

These are additive to the existing envelope schema (WQ-UNI-3274) and
backward-compatible.

---

## 6. Research Gaps

The following questions cannot be answered from available evidence and
require external research or stakeholder input:

1. **Conflict-of-laws resolution:** When two jurisdictions' frameworks
   produce contradictory requirements (e.g., GDPR Art 17 erasure vs SOC 2
   retention), which takes precedence? OBEXGATE can enforce whichever rule
   is configured but cannot determine which rule is legally correct.

2. **Jurisdictional discovery:** How does OBEXGATE discover which
   jurisdiction(s) an LLM action falls under? Static config? Per-request
   metadata from the inference platform? Geographic IP lookup? Each has
   different accuracy/failure-mode profiles.

3. **Evidence portability:** Can an OBEXGATE evidence bundle produced under
   one jurisdiction's framework be submitted as evidence in another
   jurisdiction's regulatory proceeding? This is a legal question, not
   a technical one.

4. **Sovereign LLM definition:** What makes an LLM "sovereign" for a given
   jurisdiction? Is it model provenance (trained in-jurisdiction), data
   residency (inference in-jurisdiction), governance authority (regulated
   by jurisdiction's framework), or all three?

5. **Non-aligned jurisdictions:** How does OBEXGATE handle jurisdictions
   without a mapped regulatory framework? The current answer is "not
   assessed," which is honest but incomplete for a multi-jurisdiction
   deployment.

---

## 7. Relationship to Active Tickets

| Ticket | Relationship |
|---|---|
| WQ-UNI-3109 | Roopa Patel medical app -- Indigenous data authority under NZ jurisdiction; Enterprise-tier single jurisdiction |
| WQ-UNI-3274 | Cross-layer evidence schema -- evidence envelope that would carry jurisdiction metadata |
| WQ-UNI-3383 | Negotiation protocol -- skeleton for pre-action jurisdiction contract |
| WQ-UNI-3384 | Reflection gate -- post-execution check that must become jurisdiction-aware |
| WQ-UNI-3385 | Sovereignty Stack maturity -- §5.1 gap #4 (Cross-Jurisdiction Roaming) is the prerequisite for this research's implications |
| WQ-UNI-3521 | EVF accountability binding -- Decision Maker entity that would need jurisdiction field |
| WQ-UNI-3376 | Second-order monitor -- wiring audit that should include jurisdiction-awareness check |

---

## 8. Conclusion

Multi-jurisdiction sovereign LLM governance is structurally gated on the
Cross-Jurisdiction Roaming topology tier (Sovereignty node, roadmap-only).
Without that tier, OBEXGATE can govern within any single jurisdiction but
cannot handle the transition when governance crosses boundaries.

The minimum viable path is:
1. Add `jurisdiction` field to evidence envelope (WQ-UNI-3274 extension)
2. Add `jurisdiction` field to AccountableDecisionMaker (3521 extension)
3. Scope Cross-Jurisdiction Roaming topology tier
4. Extend enforcement gate for per-jurisdiction evaluation vectors

None of the above is currently in an active ticket. WQ-UNI-3188 (this
research artifact) identifies the path but does not commit to it.

---

*Research complete 2026-05-22. Not legal advice. Not an implementation plan.*
