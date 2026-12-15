---
name: Meta-governance — OBEXGATE applied to ourselves
description: Self-consistency principle — the project's own development process must be governed by the same principles OBEXGATE enforces externally; WQ-UNI-295 is the first proof
type: project
originSessionId: 573331a0-c996-4e45-8550-fc92fd0ef0a2
---
The OBEXGATE product exists to enforce governance consequences on AI systems — authorship binds the author, claims require evidence, enforcement is non-bypassable. If the project's own development process does not meet the same bar, the product claim is hollow.

**Why:** Articulated by Kojie 2026-04-18 during WQ-UNI-290 investigation when it surfaced that main had been red for every commit since 2026-04-13 with no branch protection. His framing: "our first proof that governance works within the system." The project's own main branch became the first concrete test case of the governance model we sell.

**How to apply:**

- When proposing rigor to producer lanes or ticket contracts, ask whether the same rigor applies to *this project itself*. If not, the inconsistency is load-bearing — name it.
- When encountering process gaps (CI silently red, attestations skipped, stage/status drift), treat them as governance failures, not just bugs. They erode the trust contract.
- When filing process/governance tickets, explicitly frame them as meta-governance where applicable. Don't let them drift into "best practice hygiene" framing.
- The first concrete anchor ticket is **WQ-UNI-295** (branch protection + CI-green-to-merge). It is blocked_by WQ-UNI-290 — branch protection cannot be enabled while CI is red or the whole team is blocked. When CI is green, WQ-UNI-295 graduates.
- Subsequent meta-governance tickets should link back to the principle so the thread stays coherent.

**Load-bearing implications to watch for:**

- Orchestrator (me) taking direct state-mutating actions instead of routing through the lane model weakens the self-governance claim. Strong preference: diagnose + route, not diagnose + execute. Direct action is justifiable only for policy-level changes that fall outside the lane contract scope.
- The per-ticket coverage rigor tightened 2026-04-18 (100% merged unit+integration, waiver↔pragma bridge) depends on a working CI baseline. Until WQ-UNI-290 is closed, the rigor is aspirational rather than enforced.
- If we tighten internal ritual (attestations, waivers, gates) but bypass external governance (branch protection), we widen the self-governance hypocrisy. The two fronts should move together.
