---
name: OBEXGATE three-layer canonical architecture — Assess / Enforce / Explain
description: Canonical three-layer naming established by Amelie Kingsbury Barry (Niti Logic) 2026-04-20. EVF = Assess, InnerLight = Enforce, PRISM = Explain. EVF is a blocking gate, not advisory — the entire compliance-forcing-function thesis depends on it.
type: project
originSessionId: 37bd4f3e-451c-4315-9a5a-3868438742d5
---
**Canonical three-layer architecture for OBEXGATE** (established 2026-04-20 in direct conversation between Kojie and Amelie Kingsbury Barry):

- **Assess = EVF** (Niti Logic IP, licensed-in) — pre-admission diagnostic that produces a `viable | constrained | blocked` verdict. Runs *before* framework registry lookup as an admission gate.
- **Enforce = InnerLight** (Kojie's IP) — the runtime that honours EVF's gate verdicts and produces the decision events that flow through the compliance stack. The enforcement layer that makes verdicts operational.
- **Explain = PRISM** (Niti Logic IP, licensed-in) — decision-reasoning trace (Problem > Rules > Inputs > Strategy > Move) per decision event, plus the Compliance Posture aggregate per entity with the `niti_render` client-facing rendering contract.

## EVF is a gate, not advisory

**EVF is a compliance forcing function.** That property is structural — a gate *prevents* the evaluated thing from proceeding; an advisory merely reports on it. Amelie's canonical framing (2026-04-20): *"An advisory EVF is just another risk framework. The entire argument for EVF as a compliance forcing function rests on it being a gate."*

Operationally:
- `blocked` verdict → evaluation TERMINATES. Does not continue. Returns a structured non-deployability finding.
- `viable` or `constrained` verdict → evaluation proceeds to framework applicability lookup and control validation.
- No advisory mode. If OBEXGATE documents describe EVF as advisory anywhere, that is drift to be corrected.

This maps directly to the admission-gate pattern already codified in `context/governance/pre_existence_admissibility_invariant.md` (inadmissible state cannot be represented). EVF pre-flight is admission-gate, not soft recommendation. Direct overlap with WQ-UNI-289 (Pillar 5 admission-gate).

## How to apply

- **When describing the system publicly, to investors, or in product material:** Use "Assess / Enforce / Explain" framing with the correct IP attribution (Niti Logic owns Assess and Explain; Kojie owns Enforce). Do not describe EVF as advisory.
- **When authoring or reviewing any integration/architecture doc:** Search for "advisory" in EVF context and correct it to gate/blocking language. A Kojie-authored integration document was identified by Amelie on 2026-04-20 as containing advisory framing; that divergence must be reconciled (document location TBD as of this memory write).
- **When designing runtime or dashboard behaviour:** A `blocked` verdict must terminate downstream evaluation. No fallback to "continue with warnings." The structured non-deployability finding IS the output.
- **When writing governance contracts:** Cite EVF pre-flight as an admission-gate with reference to `pre_existence_admissibility_invariant.md`. Do not reinvent the admissibility model; apply it.

## Evidence

Established by direct Kojie-Amelie conversation 2026-04-20 during the EVF/PRISM integration planning that followed the WQ-UNI-338 drift pattern. Memory written the same day as a response to the drift, so future sessions inherit the correct framing by default rather than re-discovering it.
