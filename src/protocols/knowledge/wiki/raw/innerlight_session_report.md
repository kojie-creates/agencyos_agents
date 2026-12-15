# Building a Multi-Host AI Runtime That Doesn't Lie to Itself

*A session report from InnerLight OS development*

Kojie Montanez · March 29, 2026

---

## What We Were Doing

InnerLight OS is a personal operating system that runs across multiple AI hosts—Claude, GPT, and Grok—through a shared MCP (Model Context Protocol) runtime. Each host connects to the same backend, but resolves its own identity at call time. This session focused on a deceptively simple question: when two hosts run the same command, do they produce the same output? And when they don't, how do you close that gap without lying about what you found?

## What We Found

- **Host identity wasn't propagating.** GPT was calling MCP tools without passing its host parameter, causing the runtime to fall back to "host_unspecified." Claude passed it correctly. The fix wasn't per-host—it was a shared behavioral rule added to the generic adapter layer.

- **Closure language was outrunning evidence.** Early in the session, I closed a work item using words like "resolved" and "identical" before running a live paired comparison. That's drift. We formalized an evidence-gated closure discipline—six rules governing when you're allowed to say "fixed."

- **Architecture questions need to be answered before implementation.** The fix worked, but we'd placed the rule before confirming it was in the right file. We separated the functional fix from the structural question, closed each independently, and routed the architectural decision through a formal role chain.

## What I Learned

The hardest part of working with AI agents isn't getting them to produce output. It's getting them to stop claiming completion before the evidence supports it. This session was a live exercise in building that discipline—not as a philosophy, but as enforceable governance rules inside the system itself. Every closure now requires paired evidence. Every claim gets truth-checked by a dedicated role. The system doesn't trust itself by default, and that's the point.

## By the Numbers

- 4 work items opened, 4 closed with evidence
- 6 roles executed per item (Product Steward → Architect → Engineering → QA → Truth Keeper → Packager)
- 2 hosts verified in live paired comparison (Claude + GPT via same MCP server)
- 1 new governance section added (Section 8: Evidence-Gated Closure Discipline)
- 0 changes to the MCP server or bootstrap layer—fix was purely in the shared adapter

---

## Image Prompt for GPT (DALL-E)

*Use this prompt to generate a visual for the LinkedIn post:*

> A clean, modern digital illustration in a dark navy-to-deep-blue gradient background. In the center, three glowing nodes arranged in a triangle—labeled "Claude," "GPT," and "Grok"—each emitting soft light in different warm colors (gold, coral, teal). Thin luminous lines connect all three nodes to a central hub labeled "Runtime" with a subtle heartbeat pulse effect. Below the triangle, a single horizontal line of small text reads "same command · same evidence · same truth." Minimal, no clutter, slightly futuristic but warm. Suitable as a LinkedIn post header image, landscape 1200x627.
