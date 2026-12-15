# Product Architecture Declaration

**WQ Reference:** WQ-UNI-236
**Cross-reference:** WQ-UNI-274 (IP Lineage), WQ-UNI-275 (Vocabulary Alignment)
**Status:** Authoritative

## §1 Purpose

This document is the authoritative vocabulary source for InnerLight OS / OBEXGATE.
All external communications, whitepapers, and code must align to the definitions below.

## §2 Name Usage Matrix

| Name | Owner | Context |
|------|-------|---------|
| OBEXGATE | Kojie / InnerLight | Runtime enforcement engine; the blocking gate in the four-gate admission system |
| InnerLight OS | Kojie / InnerLight | Full governance operating system; OBEXGATE is its enforcement layer |
| Niti Logic | Amelie (external) | Partner organisation; provides EVF and PRISM as peer packages |
| EVF | Niti Logic | Evidence Validation Framework; Testimony layer in the Witness tetrad |
| PRISM | Niti Logic | Explanation / audit surface layer; peer package plugged into InnerLight |
| Witness Core | Kojie / InnerLight | Witness tetrad implementation: Deed → Witness → Testimony → Arbiter |

## §3 Bind-Time Admissibility Vocabulary

| Term | Definition |
|------|------------|
| **OBEXGATE** | The runtime enforcement engine that makes binding governance decisions at admission time. A blocking gate, not an advisory system. |
| **Governance decision** | A decision made by OBEXGATE at enforcement time that is binding and cannot be reinterpreted post-hoc. |
| **Consequence owner** | The party designated as responsible for the outcome of a governance decision. Consequence ownership is the lead differentiator of OBEXGATE vs. advisory tools. |
| **Admissible** | An evidence claim or input that meets the bind-time criteria required to pass through OBEXGATE's admission gates. |
| **Binding** | Enforceable at decision time; not subject to later reinterpretation. The Arbiter primitive in the Witness tetrad enforces binding outcomes. |

## §4 Architectural Layers

1. **Assess** (EVF / Niti Logic) — evidence validation; blocking gate
2. **Enforce** (OBEXGATE / InnerLight OS) — consequence-owned runtime decisions
3. **Witness** (Witness Core) — Deed → Witness → Testimony → Arbiter; author ≠ final verifier
4. **Own** — consequence ownership contract; T1 controls are never-exceptionable
5. **Explain** (PRISM / Niti Logic) — audit surface and explanation layer
6. **Sovereign** — data residency, on-prem deployment, federated model

## §5 Regulatory Surface

60 compliance engines across Brazil, EU, US, and Canada.
See `context/governance/regulatory_coverage_map.md` for the authoritative per-line status.
