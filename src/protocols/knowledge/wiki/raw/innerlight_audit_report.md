# InnerLight OS — Capability Audit

**Extensions, Latent Opportunities, Unrevealed Features**
Kojie Montanez · March 29, 2026

---

## What's Built

The runtime is production-grade with high implementation maturity. The core runtime layer (`runtime/`) has no TODO or FIXME markers in Python source, though `server/main.py` contains an explicit artifact handoff stub ("Phase 1 stub — conservative and honest"). Here's the surface area:

- 10 commands fully wired (5 public, 5 developer) + 7 legacy compatibility aliases
- 3 host shims (Claude 605 lines, GPT 723 lines, Grok 192 lines — intentionally minimal)
- 6 agents with friction-aware activation (Router/Dispatcher, Kernel Observer, Profile Resolver, Build Orchestrator, Renderer/Theme Guardian, Capability/Handoff, Verifier)
- 5 canonical signal categories (decision, boundary, creation, care, insight) with archetype mapping
- 3-tier memory system (session volatile, kernel injection, persistent JSONL)
- 3 renderers (host-native, reportlab, markdown fallback) across 3 approved themes (dark, minimal, classic)
- 6 provider records (gpt, claude, grok, gemini, copilot, deepseek) with frozen dataclass caching
- Full artifact lifecycle (staged → rendered → packaged → handed_off → user_visible)
- 7 delivered client profiles with PDFs, agent prompts, and zip bundles
- 1 GPT runpack built and zipped; Claude and Grok manifests defined

---

## 1. THE COMMAND ROUTER GAP

**What exists:** A 23-section canonical spec (`command_router.md`) describing a pre-model routing layer that enforces command discipline before the model interprets input.

**What exists in runtime:** There is real host-side routing code — `runtime_entrypoint_wired.py` handles slash-prefix dispatch, and host wrappers contain command detection logic. The system does route commands today.

**What's not yet unified:** The architecture still treats the pre-model router as incomplete. The spec says: "The current failure pattern is not primarily a wording problem. It is a missing pre-model routing layer." The gap is that command mode enforcement, conversational fallback prevention, and registry validation before model interpretation are not yet fully authoritative across all hosts.

**Why this matters:** This is the main place where "spec" and "fully locked runtime behavior" are not yet the same thing. Build contracts and artifact governance are explicit and operational. Host-side routing is meaningful but not yet unified to the level the spec describes.

**Opportunity:** Closing this gap would make InnerLight one of the first multi-host AI systems with pre-model command validation that's authoritative across every surface. The routing code is there — the architectural question is making it the single, canonical enforcement point.

---

## 2. PHASE 4 SKILL PLACEHOLDERS

Four governance skills are declared but not implemented:

| Skill | Declared In | What It Would Do |
|---|---|---|
| Bridge Packet | `bridge_packet.md` | Structured MCP ingress/egress automation — stop relying on manual packet construction |
| Truth Boundary | `truth_boundary.md` | Runtime-enforced truth validation — claims checked against evidence programmatically |
| Work Queue | `work_queue_skill.md` | Automated work item selection and routing — Product Steward as executable code |
| Regression Tracker | `regression_tracker.md` | Behavioral regression detection across runs — systematic drift catching |

These are all governance surfaces. They exist as markdown authority today and work because the operator (you) enforces them manually. Phase 4 turns manual enforcement into executable code.

**Latent opportunity:** The Regression Tracker in particular could become a powerful feature. Right now, behavioral regressions are caught ad hoc (like we caught the closure language drift this session). An automated tracker that compares `/runtime` and `/verify` output across sessions would catch drift before it compounds.

---

## 3. UNREVEALED PROVIDER CAPACITY

The provider registry already has 6 hosts defined:

| Provider | Adapter | Status |
|---|---|---|
| gpt | generic+gpt | Full shim, runpack built |
| claude | generic+claude | Full shim, manifest ready |
| grok | generic+grok | Minimal shim (correct for constraints), manifest ready |
| gemini | generic+gemini | Registered, runpack material present |
| copilot | generic+copilot | Registered, runpack material present |
| deepseek | generic+deepseek | Registered in `registry.py` only — no runpack or adapter material confirmed |

Gemini and Copilot have the strongest evidence — they appear in generated runpacks and schema material, not just the provider registry. DeepSeek has a registry entry (`ProviderRecord`) but no supporting adapter or distribution material found in this pass. The provider policy is already designed for Phase 5b/5c extension with cost, latency, and capability fields.

**Latent opportunity:** Gemini is the most interesting near-term. It has large context windows that could change how identity injection works, and it already has runpack material staged. Copilot has similar readiness. DeepSeek's registry presence suggests it was considered, but expanding there would require confirming the intent before building a shim.

---

## 4. MEMORY RETRIEVAL (DEFERRED V2)

The memory system is fully built for write and count but has no retrieval intelligence. Today:

- `append()` writes events to JSONL
- `read_all(n)` returns the last N events chronologically
- `/memory` exposes the count and recent entries
- Kernel injection (Tier 2) pushes the last 20 events into the model's context per turn

**What's missing:** Semantic retrieval. The system records meaningful state shifts but has no way to query them by topic, agent, friction type, or time range. The `memory_event_schema` already captures `who`, `where`, `how` — all filterable dimensions that aren't being filtered.

**Opportunity:** A retrieval layer would let the system say "the last time Build Orchestrator hit a pdf_render_or_delivery blocker was 3 sessions ago, and the resolution was X." That's not just diagnostics — it's institutional memory across sessions.

---

## 5. PORTABLE MODE (SPECCED, UNTESTED)

The command router spec defines a portable fallback: when `/client` routing succeeds but PDF rendering fails (due to host limitations), the system may return markdown sources instead of PDFs but must report `status: blocked`.

**Current state:** The render pipeline already has a MarkdownRenderer as the zero-dependency fallback. The artifact lifecycle defines `pdf_render_or_delivery` as a blocked stage. The pieces exist but the end-to-end portable path has never been tested.

**Opportunity:** This is a free feature. If validated, InnerLight could deliver client packages on any host — including ones without PDF rendering capability — with honest status reporting. Grok in particular would benefit, since its shim is chat-only.

---

## 6. UNFINISHED PROFILES

| Profile | Status | What's Missing |
|---|---|---|
| josh-arteca | Directory created, artifacts partially staged | Final zip packaging |
| minh-gia | Candidate JSON exists | `/profile` execution, full build pipeline |
| suraj-singh | Candidate JSON exists | `/profile` execution, full build pipeline |

**Opportunity:** These are immediate deliverables. The pipeline is proven on 7 other profiles. Running `/client` on these three would complete the current client roster.

---

## 7. RUNPACK PACKAGING

| Host | Manifest | Packaged | Zipped |
|---|---|---|---|
| GPT | Yes | Yes | Yes (158 KB) |
| Claude | Yes | No | No |
| Grok | Yes | No | No |

**Opportunity:** Claude and Grok runpacks are ready to package — manifests are explicit, all source files exist. This is a distribution-packager skill execution away from completion.

---

## 8. CROSS-HOST PARITY TESTING

This session proved that live paired comparison works and catches real divergence. But there's no automated version of this. Every comparison today is manual: run `/runtime` on Claude, run `/runtime` on GPT, eyeball the output.

**Opportunity:** A `/parity` developer command (or extension of `/test`) that programmatically runs the same command across available hosts via the MCP server and diffs the output. The MCP layer already supports per-call `host` — the infrastructure is there.

---

## 9. SIGNAL ENGINE → AGENT ACTIVATION BRIDGE

The signal engine detects 5 signal categories and maps them to archetypes. The agent system has 6 agents with friction-based activation. But the signal engine feeds into conversation mediation, and the agent system activates from delta packets. These two systems don't talk to each other.

**Opportunity:** Connecting signal classification to agent activation would let the system route non-command conversational input through the agent layer. Today, signals produce response types (clarify, reflect, resolve) but don't trigger agent-level reasoning. A bridge would make general conversation turns as structurally disciplined as command execution.

---

## 10. EXECUTION HOOKS (SPECCED, NOT RUNTIME-ENFORCED)

The governance layer defines pre-execution and post-execution hooks for Engineering:

- **Pre-execution:** Packet must be valid, task must be in Engineering scope
- **Post-execution:** Output satisfies stop condition, no scope exceeded, files exist

These are enforced by the operator today (through QA and RTK). They could be runtime-enforced — the verifier agent already does 9+ validation checks on command output. Extending it to validate role execution packets would close the loop.

---

## Summary: Priority Map

| # | Opportunity | Effort | Impact | Unlocks |
|---|---|---|---|---|
| 1 | Unify command routing into fully authoritative pre-model layer | High | Critical | Command discipline locked across all hosts |
| 2 | Phase 4 skills (especially Regression Tracker) | Medium | High | Automated governance enforcement |
| 3 | Unfinished profiles (josh, minh, suraj) | Low | Medium | Complete client roster |
| 4 | Claude + Grok runpack packaging | Low | Medium | Full distribution coverage |
| 5 | Memory retrieval layer | Medium | High | Cross-session institutional memory |
| 6 | Portable mode validation | Low | Medium | Host-agnostic delivery |
| 7 | Cross-host parity testing command | Medium | High | Automated divergence detection |
| 8 | Gemini/Copilot host shims (DeepSeek TBD) | Medium | Medium | Expanded host surface |
| 9 | Signal → Agent bridge | Medium | Medium | Structurally disciplined conversation |
| 10 | Runtime-enforced execution hooks | Medium | Medium | Closed-loop governance |
