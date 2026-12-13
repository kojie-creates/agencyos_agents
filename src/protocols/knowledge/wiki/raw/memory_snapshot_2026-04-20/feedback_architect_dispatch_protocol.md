---
name: Architect dispatch requires full authoritative input set up-front
description: Structural changes built on partial inputs drift; drift is discovered late and produces rework. Before dispatching an architect subagent, assemble every authoritative reference the design must satisfy and hand them over in one packet.
type: feedback
originSessionId: 37bd4f3e-451c-4315-9a5a-3868438742d5
---
Before dispatching the architect subagent for any structural_design task, assemble the **full authoritative input set up-front** and hand it over in the initial brief. Do not iterate-correct after the fact.

**Why:** Session 2026-04-20 produced three successive architect drafts of the EVF→PRISM pipeline contract that each got fundamental structure wrong because inputs arrived in fragments:
- Rev 1 was drafted against a 6-domain placeholder because the authoritative 10-domain Niti Logic EVF instrument had not been shared.
- Rev 2 was drafted against the corrected 10-domain instrument but still modeled PRISM as institutional posture reporting because the PRISM sample output had not been shared.
- The real PRISM is case-scoped navigation infrastructure — only visible once the sample was read.

Each correction cost a full architect dispatch (~30–45 min), memory amendments, and user context switches. Kojie: "the architect should have all the documentation at one time when making any structural or general architecture changes." The drip-feeding pattern inverts scoping discipline: the architect can only reason from what it's given, so giving it less produces confident-wrong designs that must be unwound later.

**How to apply:**

Before firing an `architect` Agent call for structural_design work:

1. **Ask "what authoritative inputs define this structure?"** For every referenced product/IP/workflow, is the canonical document in the conversation? If not, request it from the user before dispatch.
2. **Ask "what surfaces predate current governance and haven't been reconciled?"** If the structure being designed sits on top of older surfaces (e.g. ui/ pages predating the governance updates), flag the drift risk explicitly in the brief — or block on reconciling the older surface first.
3. **Ask "what IP/licensing layer governs this?"** If any input is third-party IP, surface the licensing state in the brief so the architect doesn't silently absorb external IP into canonical docs.
4. **Bundle all authoritative inputs in the initial brief.** Long briefs are correct when the domain demands them. Do not truncate instrument text, sample outputs, or governance references to save tokens — token savings on dispatch are amplified losses on rework.
5. **State explicitly which inputs are pre-governance placeholders vs. post-governance authoritative.** The architect must know which surfaces to trust vs. reconcile.
6. **If inputs are incomplete at dispatch time, do not dispatch — block and report.** Producing a partial-input design and labeling it "Draft" is not safer; it still anchors downstream thinking and must be unwound.

**Applies to:** any Agent call with `subagent_type: architect` on structural_design tickets. Also applies to engineering dispatches that depend on a canonical contract — if the contract was built on partial inputs, the engineering work will inherit the drift.

**Anti-pattern to flag:** "I'll dispatch with what I have and refine after." This is how today went wrong. If a refinement loop is necessary, it should be between Kojie and the architect brief itself, not between successive architect-produced drafts.
