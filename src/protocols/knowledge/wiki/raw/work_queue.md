# Work Queue

> **Migrated:** All open items (WQ-039 through WQ-046) moved to `innerlight_v_next/work_queue.md` on 2026-03-31.
> This file is retained for historical reference. `innerlight_v_next/work_queue.md` is canonical.

## WQ-046 — Add semantic continuity extraction layer

- **date:** 2026-03-31
- **status:** migrated → innerlight_v_next/work_queue.md
- **priority:** P1
- **signal:** structural_design
- **primary_owner:** Engineering
- **source:** gap_analysis + live_observation
- **core_contract:** InnerLight must carry forward durable semantic facts through a bounded persistent context layer that is injected before the recent-event window and kept structurally separate from operational replay.
- **goal:**
  - Carry forward durable user- and project-relevant context across sessions by extracting semantic signal from the event stream and injecting it at session start.
- **context:**
  - InnerLight currently persists events and exposes recent operational state, but does not extract durable semantic facts from those events for reuse in later sessions. Recent-event injection preserves recency, not relevance. This creates continuity loss when important signal falls below the recency horizon. Current runtime surfaces are optimized for execution truth and diagnostics, not semantic carry-forward. The `semantic-event-classifier` skill already provides directional signal/noise classification — this ticket is a wiring and continuity architecture problem, not a net-new classifier problem.
- **design:**
  - Introduce a continuity layer with four components:
    1. **extraction trigger** — session end / context pressure / explicit `/remember`
    2. **extraction pass** — classify events for durable semantic value via `semantic-event-classifier`; exclude operational noise
    3. **write target** — `persistent_context.md`, one fact per YAML-frontmatter block
    4. **session-start injection** — inject persistent context (bounded) before recent-event window
- **write_target_format:**
  - File: `persistent_context.md`
  - One fact per block with YAML frontmatter:
    ```yaml
    ---
    fact_id: <hash>
    extracted_at: <ISO 8601>
    source_session: <session_id>
    ---
    <human-readable fact>
    ```
  - Human-editable; diffs cleanly; explicit pruning by block deletion
- **injection_order:**
  1. persistent context *(bounded — max 10 facts at session start, v1)*
  2. recent event window *(bounded_query Tier 2 cap, post WQ-039)*
  3. live session input
  - Bound is by **fact count** (not line count) — more stable operationally
- **dedup_authority:**
  - Primary: `fact_id` when present
  - Fallback: normalized content hash
  - Extraction tracks `last_extracted_session` per session to prevent double extraction
- **tasks:**
  - Define extraction trigger point
  - Implement semantic extraction pass (reference: `innerlight-skills:semantic-event-classifier`)
  - Implement `persistent_context.md` writer with YAML-frontmatter fact blocks
  - Implement dedup check (fact_id → content hash fallback)
  - Track `last_extracted_session` to prevent re-extraction of same session
  - Wire persistent context injection at session start ahead of `bounded_query()` window
  - Expose fact count + last extraction timestamp in `/debug` (metadata only — no content dump)
- **files_to_review:**
  - `runtime/memory/memory_retrieval.py` (injection path)
  - `runtime/memory/memory_access.py` (bounded_query / Tier 2 cap)
  - `runtime/entry/runtime_entrypoint_wired.py` (session start / context injection)
  - `canonical/schemas/memory_tier_definitions.md` (tier authority)
- **success_criteria:**
  - A semantic fact introduced in one session surfaces in a later session even if below the recent-event horizon
  - Operational noise is excluded from persistent context
  - Persistent context is injected before event-window replay at session start
  - Duplicate extractions are prevented via fact_id or content hash
  - Double extraction of the same session is prevented via `last_extracted_session` tracking
  - `/debug` shows fact count + last extraction timestamp; no content dump
  - v1 injection cap: max 10 facts
- **constraints:**
  - Do not replace raw event store
  - Do not broaden command surface unless needed
  - Extraction must distinguish semantic signal from operational noise
  - Continuity layer must remain auditable and bounded
  - Any implementation requires explicit review before merge
- **dependencies:**
  - WQ-039 — recency window fix must be merged first
  - WQ-042 — `allowed-tools` per-skill gating
  - WQ-043 — minimal permission flow
  - WQ-044 — explicit AppState formalization

## WQ-045 — Enable InnerLight as MCP server

- **date:** 2026-03-31
- **status:** migrated → innerlight_v_next/work_queue.md
- **priority:** P2
- **signal:** structural_design
- **primary_owner:** Engineering
- **source:** claude_code_gap_analysis
- **goal:**
  - Allow InnerLight to act as a tool within external agent orchestration systems by exposing a controlled MCP server entrypoint.
- **context:**
  - Currently InnerLight consumes MCP but cannot participate as a server in chained agent workflows. Claude Code ships `mcp.ts` as the reference pattern.
- **tasks:**
  - Add MCP server entrypoint (reference: `src/entrypoints/mcp.ts` in Claude Code)
  - Define exposed tool surface (limited, controlled subset of commands)
  - Map internal commands → MCP tool schema
  - Implement request → dispatch → response loop
  - Add basic capability gating at the server boundary
- **files_to_review:**
  - `innerlight_mcp.py` (existing MCP consumer surface)
  - `runtime/router/host_router.py` (dispatch layer)
  - `canonical/schemas/` (tool surface definitions)
- **success_criteria:**
  - External client can connect to InnerLight as MCP server
  - At least one tool callable end-to-end
  - Tool execution respects existing runtime constraints
- **constraints:**
  - No full registry integration in initial version
  - No OAuth required in initial version
  - Must not expose unrestricted tool access
  - Any implementation requires explicit review before merge

## WQ-044 — Formalize AppState as explicit shared context object

- **date:** 2026-03-31
- **status:** migrated → innerlight_v_next/work_queue.md
- **priority:** P2
- **signal:** structural_design
- **primary_owner:** Engineering
- **source:** claude_code_gap_analysis
- **goal:**
  - Replace implicit state passing in `host_router.py` with a defined runtime context object passed explicitly into tool invocation and routing decisions.
- **context:**
  - State currently flows implicitly through `host_router.py`, creating coupling and reducing observability. Claude Code's `AppState` pattern is the reference.
- **tasks:**
  - Define `AppState` object with: runtime metadata, session context, bounded tool context
  - Pass AppState explicitly into tool invocation and routing decisions
  - Define read/write boundaries (tools: read-only initially)
  - Expose limited AppState snapshot in `/debug` output
- **files_to_review:**
  - `runtime/router/host_router.py` (primary coupling point)
  - `runtime/entry/runtime_entrypoint_wired.py` (context threading)
  - `/debug` render path
- **success_criteria:**
  - Tools receive state via AppState, not ad-hoc injection
  - `/debug` shows structured AppState snapshot
  - No direct global state access in tool execution path
- **constraints:**
  - Do not expand state surface unnecessarily
  - Avoid circular dependencies
  - Backward compatible — existing tool behavior unchanged
  - Any implementation requires explicit review before merge

## WQ-043 — Introduce minimal permission flow (allow / deny / ask)

- **date:** 2026-03-31
- **status:** migrated → innerlight_v_next/work_queue.md
- **priority:** P2
- **signal:** structural_design
- **primary_owner:** Engineering
- **source:** claude_code_gap_analysis
- **goal:**
  - Add a formal execution gate before tool dispatch. Current system dispatches tools implicitly with no permission boundary.
- **context:**
  - Claude Code uses a 5-step permission flow (hooks → classify → interact → decide → queue). InnerLight has no equivalent gate. Retrofitting this later will be significantly harder.
- **tasks:**
  - Add `permission_check()` in `host_router.py` before tool execution
  - Define 3 states: allow → proceed / deny → block + return reason / ask → require explicit confirmation (stubbed initially)
  - Produce structured output per decision: decision, reason, tool_name
  - Integrate into all tool dispatch paths
  - Surface permission decision in `/debug`
- **files_to_review:**
  - `runtime/router/host_router.py` (dispatch paths)
  - `runtime/entry/runtime_entrypoint_wired.py`
  - `/debug` render path
- **success_criteria:**
  - At least one tool path is gated by permission_check()
  - Permission decision is visible in `/debug`
  - No tool executes without passing permission_check()
- **constraints:**
  - No ML / auto-mode in this version
  - No queuing system yet (keep minimal)
  - Must not break existing tool behavior
  - Any implementation requires explicit review before merge

## WQ-042 — Add `allowed-tools` per-skill gating

- **date:** 2026-03-31
- **status:** migrated → innerlight_v_next/work_queue.md
- **priority:** P3
- **signal:** implementation
- **primary_owner:** Engineering
- **source:** claude_code_gap_analysis
- **goal:**
  - Introduce tool-level access control at the skill boundary to prevent unintended capability expansion as skill count grows.
- **context:**
  - Skills currently have no restriction on which tools they can invoke. Claude Code's SKILL.md schema declares `allowed-tools` as a whitelist. InnerLight's SKILL.md schema does not.
- **tasks:**
  - Extend SKILL.md schema: add optional `allowed-tools: [tool_name_1, ...]` field
  - Update skill loader to parse and store `allowed-tools`
  - Enforce at dispatch layer: if tool ∉ allowed-tools → block execution
  - Default: if `allowed-tools` not defined → current unrestricted behavior (backward compatible)
- **files_to_review:**
  - Skill loader (loadSkillsDir equivalent in InnerLight)
  - Dispatch layer in `host_router.py`
  - Existing SKILL.md files (to confirm schema extension is safe)
- **success_criteria:**
  - Skill with restricted tool list cannot access non-listed tools
  - Existing skills without `allowed-tools` continue to function unchanged
  - `/debug` reflects allowed tool scope per active skill
- **constraints:**
  - No change to tool implementations
  - Enforcement must occur before execution
  - Must be fully backward compatible
  - Any implementation requires explicit review before merge

## WQ-041 — Investigate operational-event dominance in memory retrieval surfaces

- **date:** 2026-03-31
- **status:** migrated → innerlight_v_next/work_queue.md
- **priority:** P2
- **signal:** validation
- **owner:** Architecture / Engineering
- **source:** live_observation
- **goal:**
  - Assess whether repeated operational events such as `/verify` are dominating visible memory retrieval surfaces, and define whether a retrieval-layer or projection-layer filtering rule is warranted without changing raw recording behavior.
- **tasks:**
  - Measure the proportion of operational vs. semantic events in current visible memory windows
  - Confirm whether repeated `/verify` events are overwhelming retrieval usefulness in practice
  - Distinguish clearly between: raw event recording / retrieval display behavior / semantic projection/filtering behavior
  - Identify whether this issue should be addressed at: retrieval surface only / projection/filtering layer / or not at all
  - Review consistency with existing WQ-035 direction: raw remains complete; exclusion happens only in derived/projection or retrieval logic
  - If action is recommended, propose the smallest non-architectural filtering or display rule
- **files_to_review:**
  - `runtime/memory/memory_access.py`
  - `runtime/memory/memory_retrieval.py`
  - Any semantic filtering or event classification rules already in place
  - Related notes from WQ-035 and current memory behavior
- **success_criteria:**
  - Operational-event dominance is confirmed or disproven with evidence
  - The layer at which the issue exists is clearly identified
  - Any proposed mitigation preserves full raw recording
  - Recommendation is limited to retrieval/projection behavior, not storage architecture
  - If implementation is proposed, it is explicitly scoped and review-gated
- **constraints:**
  - Do not suppress or rewrite raw `/verify` events
  - Do not change memory architecture in this ticket
  - Do not assume semantic filtering should be applied without confirming the correct layer
  - Any mitigation must preserve traceability and audit honesty
  - Any hard change requires explicit review before implementation

## WQ-040 — Investigate `/verify` why-field classification

- **date:** 2026-03-31
- **status:** migrated → innerlight_v_next/work_queue.md
- **priority:** P2
- **signal:** validation
- **owner:** Architecture / Engineering
- **source:** live_observation
- **goal:**
  - Determine why repeated `/verify` events are receiving the same "first verified proof of runtime behavioral correctness this session" `why` label, and define a bounded correction path if the label is stale after the first event.
- **tasks:**
  - Inspect the current `why` classification logic for `/verify` events
  - Confirm whether the "first verified proof…" label is intended to apply only to the first `/verify` in a session
  - Identify how session scope is currently determined for this label
  - Verify whether repeated `/verify` calls in the same session should receive a different `why`, no `why`, or a repeat-verification label
  - Document whether the issue is: stale session-state logic / classifier simplification / or expected behavior needing better naming
  - If correction is recommended, propose the smallest possible label logic adjustment
- **files_to_review:**
  - `/verify` event creation/classification logic
  - Any `why` classifier or event labeling module
  - Session-scope / session-state logic related to runtime verification
  - Existing tests covering `/verify` event labeling
- **success_criteria:**
  - Current `/verify` `why` behavior is confirmed with evidence
  - Intended meaning of the current label is documented
  - Gap between intended and actual labeling is clearly stated
  - A bounded correction path is proposed if needed
  - No changes are made to raw event architecture or verification proof flow in this ticket
- **constraints:**
  - Do not change `/verify` execution proof behavior
  - Do not change raw event storage model
  - Do not broaden this into semantic filtering or retrieval logic
  - Any label logic change must preserve audit clarity
  - Any hard change to event semantics requires explicit review before merge

## WQ-039 — Investigate bounded_query() recency window

- **date:** 2026-03-31
- **status:** migrated → innerlight_v_next/work_queue.md
- **priority:** P1
- **signal:** validation
- **owner:** Architecture / Engineering
- **source:** live_observation
- **goal:**
  - Determine whether `bounded_query()` should default to returning the most recent N memory events instead of the oldest N, and document the current behavior, expected behavior, and any low-risk correction path.
- **tasks:**
  - Inspect current `bounded_query()` behavior and confirm whether results are oldest-first, newest-first, or insertion-order
  - Verify whether the current behavior is intentional, inherited, or accidental
  - Document how the current window affects operator visibility in live use
  - Identify whether changing the default return order would affect any existing command, harness, or audit assumptions
  - Propose one of: no change / safe default flip to newest-first / explicit parameterized ordering with current default preserved
  - If a correction is recommended, define the smallest possible implementation and test surface
- **files_to_review:**
  - `runtime/memory/memory_access.py` (bounded_query implementation)
  - Any memory status command path using bounded queries
  - Any tests or harness logic that depend on current ordering
- **success_criteria:**
  - Current `bounded_query()` ordering is confirmed with evidence
  - Impact of current ordering on live operator use is documented
  - Downstream dependencies on current behavior are identified
  - A recommendation is made that does not silently alter architectural guarantees
  - If implementation is proposed, it is explicitly scoped as a bounded retrieval behavior change only
- **constraints:**
  - Do not change raw storage order or memory architecture
  - Do not change event semantics or filtering behavior in this ticket
  - Any implementation must be limited to retrieval-window behavior
  - Any hard behavioral default change requires explicit review before merge

## WQ-025 — Multi-provider stabilization baseline

- **date:** 2026-03-30
- **status:** closed
- **closed_date:** 2026-03-30
- **resolution:** All 5 live providers verified clean — `/verify` confirmed with unique execution proof on each: claude (e8a5ad2c), gpt (4a6261dc), grok (01836f1c), gemini (89059fd0), llama (8a8b6516). Zero regressions. Registry tiers match observed shim behavior: claude/gpt → implemented; grok/gemini/llama → partial. Baseline frozen at 2026-03-30T02:41Z. Provider Layer stable at 4 of 5 runtime-class denominator live.
- **priority:** P1
- **signal:** validation
- **owner:** QA / Runtime Truth Keeper
- **goal:**
  - Run `/runtime`, `/debug`, `/verify` across all 5 live providers (Claude, GPT, Grok, Gemini, Llama); confirm registry tiers match reality; record current state as the verified stable provider baseline
- **success_criteria:**
  - All 5 providers return clean `/runtime`, `/debug`, `/verify` results
  - Registry tier for each provider matches observed shim behavior
  - No regressions from Gemini + Llama landing
  - Baseline recorded in resolution
- **constraints:**
  - Observation only — no implementation changes
  - Any regression found must be reported explicitly, not silently fixed

## WQ-026 — DeepSeek go/no-go decision

- **date:** 2026-03-30
- **status:** closed
- **closed_date:** 2026-03-30
- **resolution:** Decision: Option A — keep deferred. DeepSeek remains in the runtime-class denominator as a deferred future provider. No implementation ticket opened. Rationale: architecture fully proven across 5 live providers; DeepSeek adds no new structural capability at this stage — it would land as partial via the same shim pattern; governance constraints from WQ-024 unchanged; implementing now is expansion not closure. Provider Layer active baseline locked at Claude/GPT/Grok/Gemini/Llama (WQ-025). DeepSeek re-entry condition: governance constraints lift or a specific product need requires it.
- **priority:** P2
- **signal:** structural_design
- **owner:** Architect / Product Steward
- **goal:**
  - Decide whether to implement DeepSeek and complete the Provider Layer denominator, or formally defer it and treat Provider Layer as complete for active runtime-class providers
- **success_criteria:**
  - Explicit go or no-go decision recorded
  - If go: WQ created with implementation scope
  - If no-go: Provider Layer declared complete at 4 of 5 with rationale
- **constraints:**
  - Decision must be evidence-based — not aspirational
  - Do not open a build ticket without a credible implementation path

## WQ-024 — Constrained provider classification review

- **date:** 2026-03-30
- **status:** closed
- **closed_date:** 2026-03-30
- **resolution:** Architect decision: (1) Provider Layer denominator = runtime-class providers only — those with a real shim or credible shim path; product-boundary-constrained providers excluded. (2) Copilot → registry_only preserved, excluded from runtime maturity denominator — no independent Copilot API surface exists; blocker is Microsoft product boundary, not InnerLight engineering gap. (3) DeepSeek → registry_only preserved, included in denominator as deferred runtime-class provider — OpenAI-compatible API exists, shim is technically feasible, governance constraints defer but do not disqualify. (4) No new tier values added to registry.py — existing 3-tier model sufficient; classification lives in maturity map and WQ resolution. (5) Runtime-class denominator = 5: claude, gpt, grok, gemini (WQ-022), deepseek (deferred) + llama (WQ-023, on registration). WQ-022 and WQ-023 each advance numerator by 1 when verified.
- **priority:** P2
- **signal:** structural_design
- **owner:** Architect
- **goal:**
  - Decide how Copilot and DeepSeek should be classified in the Provider Layer given current connector limitations
- **context:**
  - Both providers appear constrained by product boundaries rather than InnerLight engineering gaps
  - Treating them as straightforward implementation-ready providers muddies the Provider Layer maturity denominator
  - Need an honest classification decision before WQ-022 / WQ-023 can use a clean denominator baseline
- **scope:**
  - Review Copilot limitations
  - Review DeepSeek limitations
  - Decide whether each should remain `registry_only`, move to a constrained-provider class, or be excluded from the runtime maturity denominator
  - Clarify whether the Provider Layer row measures all registered providers or only viable runtime-class providers
- **inputs:**
  - `runtime/providers/registry.py`
  - Provider maturity map definition
  - Observed connector limitations for Copilot / DeepSeek
- **success_criteria:**
  - Classification decision recorded for Copilot and DeepSeek
  - Provider Layer denominator explicitly defined
  - Registry and maturity-map interpretation aligned
- **constraints:**
  - Do not force either provider into `implemented` or `partial` without real runtime support
  - Do not muddy runtime-class provider meaning
  - Keep the Provider Layer denominator honest

## WQ-022 — Gemini provider runtime support

- **date:** 2026-03-30
- **status:** closed
- **closed_date:** 2026-03-30
- **resolution:** Gemini host shim built at `runtime/host_shims/gemini/` (wrapper + response_guard); `"gemini"` added to `VALID_HOSTS` in `host_validation.py`; gemini branch added to `_load_runtime_handler()` in `innerlight_bootstrap.py`; registry promoted from `registry_only` to `partial` with capabilities `{host_wrapper, response_guard}`; verified live — `/runtime` returns `model_host: gemini` / `adapter: generic+gemini`, `/debug` executed, `/verify` confirmed with execution proof written.
- **priority:** P2
- **signal:** implementation
- **owner:** Engineering
- **goal:**
  - Move Gemini from `registry_only` to live runtime provider support
- **context:**
  - Gemini is a viable runtime-class provider and a real candidate for completing the remaining Provider Layer runtime gap
  - Blocked on WQ-024 completing denominator definition first
- **scope:**
  - Add Gemini host shim / wrapper
  - Wire bootstrap / provider selection path
  - Update `registry.py` tier/capabilities to match actual live support
  - Verify `/runtime`, `/debug`, `/verify`
  - Confirm capability gate behavior on supported turns
- **inputs:**
  - `runtime/providers/registry.py`
  - `runtime/providers/policy.py`
  - `runtime/providers/capability_gate.py`
  - Bootstrap / host shim loading path
  - Existing Claude / GPT / Grok shim patterns
- **success_criteria:**
  - Gemini resolves without fallback on a live runtime path
  - `/runtime` reports correct `model_host` and adapter
  - `/debug` and `/verify` succeed
  - Capability gate allows supported turns and blocks unsupported ones explicitly
  - Registry tier/capabilities match proven runtime behavior
- **constraints:**
  - Do not mark Gemini `implemented` until runtime path is live and verified
  - Do not weaken provider gate rules
  - Preserve existing Claude / GPT / Grok behavior
  - Explicit rejection required if Gemini path is incomplete

## WQ-023 — Llama provider runtime support

- **date:** 2026-03-30
- **status:** closed
- **closed_date:** 2026-03-30
- **resolution:** Llama host shim built at `runtime/host_shims/llama/` (wrapper + response_guard); `"llama"` added to `VALID_HOSTS` in `host_validation.py`; llama branch added to `_load_runtime_handler()` in `innerlight_bootstrap.py`; Llama registered in `registry.py` and promoted from `registry_only` to `partial` with capabilities `{host_wrapper, response_guard}`; sovereign/local provider — no model connection in shim, command surface only; verified live — `/runtime` returns `model_host: llama` / `adapter: generic+llama`, `/debug` executed, `/verify` confirmed with execution proof written.
- **priority:** P2
- **signal:** implementation
- **owner:** Engineering
- **goal:**
  - Add Llama as a governed runtime-class provider
- **context:**
  - Llama is the strongest sovereign/self-hosted provider candidate and fits InnerLight's provider model better than constrained external products
  - Blocked on WQ-024 completing denominator definition first
- **scope:**
  - Add Llama provider record in registry
  - Implement local/self-hosted shim path
  - Wire bootstrap / provider selection path
  - Define tier/capabilities based on actual supported runtime surface
  - Verify `/runtime`, `/debug`, `/verify`
  - Confirm provider gate compatibility
- **inputs:**
  - `runtime/providers/registry.py`
  - Bootstrap / host shim loading path
  - Local model runtime choice (e.g. Ollama-backed or equivalent)
  - Existing provider shim patterns
- **success_criteria:**
  - Llama resolves as a real runtime provider
  - `/runtime` shows correct provider identity
  - `/debug` and `/verify` run successfully on supported path
  - Registry tier/capabilities match actual implementation
  - Provider gate enforces Llama capability boundaries correctly
- **constraints:**
  - Do not fake parity with hosted providers if Llama surface is smaller
  - Capabilities must reflect actual working support
  - Preserve existing host behavior
  - Explicit block required where Llama is not ready

## WQ-020 — Wire bounded_query() into memory injection path

- **date:** 2026-03-30
- **status:** closed
- **closed_date:** 2026-03-30
- **resolution:** Replaced `_mem_read_all(n=20)` with `_mem_bounded_query()` (from `memory_access.bounded_query`) at both callsites — `_handle_general_conversation()` in `host_router.py` and `_render_memory()` in `runtime_entrypoint_wired.py`; direct `read_all` import removed from both files; verified live — `/memory` returns 26 events through governed Tier 2 path with no errors
- **owner:** Engineering
- **goal:**
  - Replace direct `_mem_read_all()` calls in the injection path with `bounded_query()` from `memory_access`, so the Tier 2 cap and governed access layer are actually enforced at runtime
- **context:**
  - `memory_access.bounded_query()` is fully implemented with a hard Tier 2 cap (20 events) and declared authority against `canonical/schemas/memory_tier_definitions.md`
  - `_handle_general_conversation()` in `host_router.py` calls `_mem_read_all(n=20)` directly from `memory_store`, bypassing the governed layer entirely
  - `_render_memory()` in `runtime_entrypoint_wired.py` also calls `_mem_read_all(n=20)` directly
  - Zero callsites exist for `bounded_query()` — the access control layer has never been invoked
- **tasks:**
  - Replace `_mem_read_all(n=20)` in `_handle_general_conversation()` with `bounded_query()` from `memory_access`
  - Replace `_mem_read_all(n=20)` in `_render_memory()` with `bounded_query()`
  - Remove or narrow the direct `memory_store` import in `host_router.py` if `read_all` is no longer needed there
- **files_to_modify:**
  - `runtime/router/host_router.py` (injection path)
  - `runtime/entry/runtime_entrypoint_wired.py` (`_render_memory`)
- **success_criteria:**
  - `bounded_query()` is the sole retrieval path for injection and `/memory` display
  - Direct `_mem_read_all()` calls are removed from both injection and display paths
  - Tier 2 cap is enforced through `memory_access`, not hardcoded at the callsite
  - Verified via `/memory` live MCP call returning events through the governed layer
- **constraints:**
  - Do not modify `memory_access.py`, `memory_retrieval.py`, or `memory_store.py`
  - Do not change the Tier 2 cap value
  - Do not alter the injection block format or context block rendering
  - Scope to callsite wiring only — no new commands, no new enforcement logic

## WQ-021 — Expose dimension-filtered retrieval via /memory command

- **date:** 2026-03-30
- **status:** closed
- **closed_date:** 2026-03-30
- **resolution:** Extended `_render_memory()` in `runtime_entrypoint_wired.py` to accept `args_text`; added `_parse_memory_filters()` to extract `who`/`where`/`how` tokens; when filters present, calls `memory_retrieval.query()` with parsed dimensions; when no args, preserves `bounded_query()` path; added `/memory` to `_ARGS_PERMITTED` in `host_router.py` so trailing args are not rejected; moved `/memory` to prefix-allowed in MCP allowlist; verified live — `/memory who:Router` executes with filter applied, returns `events: none` (no Router-tagged events in store, correct behavior)
- **owner:** Engineering
- **goal:**
  - Wire `memory_retrieval.query()` into the `/memory` command so the who/where/how/when filter dimensions are actually usable from a command surface, making retrieval inspectable without reading raw store files
- **context:**
  - `memory_retrieval.query()` supports four filter dimensions: `who` (agent name), `where` (substring), `how` (substring), `when_from`/`when_to` (ISO 8601 range)
  - No callsite exists for `memory_retrieval.query()` — the filter layer has never been invoked from any command or MCP surface
  - `/memory` currently renders the 20 most recent events with no filter support
  - The MCP `memory_status` tool wraps `/memory` and inherits the same limitation
- **tasks:**
  - Extend `/memory` argument parsing to accept optional filter tokens (e.g. `who:<name>`, `where:<value>`, `how:<value>`)
  - When filter args are present, call `memory_retrieval.query()` with the parsed dimensions instead of `bounded_query()`
  - When no args are present, preserve current behavior (bounded 20-event display)
  - Update `_render_memory()` to render filtered results with a filter summary header
- **files_to_modify:**
  - `runtime/entry/runtime_entrypoint_wired.py` (`_render_memory`, argument parsing)
- **success_criteria:**
  - `/memory who:Router` returns only events where Router is in the who list
  - `/memory where:mcp` returns only events with mcp in the where field
  - Unfiltered `/memory` behavior is unchanged
  - `memory_retrieval.query()` is the callsite for filtered queries
  - Verified via live MCP call with at least one filter dimension
- **constraints:**
  - Do not modify `memory_retrieval.py` or `memory_access.py`
  - Do not add a new slash command — extend `/memory` only
  - Do not expose `memory_retrieval.query()` directly from injection paths (injection uses `bounded_query()` only, per WQ-020)
  - Filter parsing must be additive — no breaking change to unfiltered `/memory`

## WQ-001 — Investigate `/runtime` Output Divergence Across Environments

- **date:** 2026-03-29
- **status:** closed
- **closed_date:** 2026-03-29
- **root_cause:** wrapper behavior — caller surfaces invoking MCP tools without explicit host parameter; now enforced at generic adapter layer via host_required_for_mcp gate
- **goal:**
  - Determine why `/runtime` appears to differ across Claude and GPT environments even when `/debug` shows identical core runtime state
- **success_criteria:**
  - Confirm whether compared Claude and GPT runs were on the same build/revision
  - Compare `/runtime` formatter/render path across both environments
  - Verify whether either client wrapper enriches, truncates, or remaps `/runtime` output
  - Confirm whether header/banner text can resolve from an internal handler name instead of the public command name in any branch
  - Run `/verify` across both environments and determine whether divergence is isolated to `/runtime` presentation
  - Produce a final root-cause conclusion categorized as one of: formatter divergence, wrapper behavior, build mismatch, or other confirmed cause
- **constraints:**
  - Do not assume GPT-only host resolution failure without evidence
  - Treat matching `/debug` output as current source-of-truth for core runtime parity
  - Do not diagnose host identity resolution as root cause unless supported by direct output
  - Scope investigation to presentation/rendering, wrapper behavior, and version/build parity unless new evidence appears

## WQ-002 — Add per-call host propagation to MCP runtime tools

- **date:** 2026-03-29
- **source:** live_runtime_gap
- **status:** closed
- **closed_date:** 2026-03-29
- **resolution:** host parameter present and enforced across all three MCP tools; no-host behavior updated to hard block (host_validation_failed); Grok shim wiring fixed (normal_conversation_handler made optional) — all three hosts verified live
- **owner:** Architecture / MCP Integration
- **goal:**
  - Ensure InnerLight host identity is resolved consistently per request across all MCP invocation surfaces by passing an explicit host signal on each call, rather than relying on process-scoped environment state or context-dependent fallback behavior
- **tasks:**
  - Audit MCP tool entrypoints to identify where host identity is currently omitted
  - Add optional `host` parameter to runtime-executing MCP tools: `runtime_status`, `verify_runtime`, `debug_runtime`, and any client-executing tool such as `/client`
  - Validate allowed host values: `claude`, `gpt`, `grok`
  - Pass the selected host through to bootstrap as explicit `--host <value>`
  - Preserve truthful behavior when no host is passed: block with `host_validation_failed`, do not silently collapse to Claude or GPT
  - Verify runtime output remains transparent and accurate for the current call: `model_host`, `adapter`, snapshot blocks
  - Confirm host identity resolves consistently across different caller surfaces using the same MCP server process
  - Document the enforcement rule explicitly: omitting `host` is a hard block, not a fallback
- **files_to_review:**
  - `innerlight_mcp.py`
  - `innerlight_bootstrap.py`
  - `runtime/entry/runtime_entrypoint_wired.py`
  - `runtime/router/host_router.py`
  - Any MCP tool registration surface that invokes runtime commands
- **success_criteria:**
  - The same MCP server process can truthfully serve Claude, GPT, and neutral calls without sticky host bleed
  - `/runtime` reports `model_host: claude` and `adapter: generic+claude` when called with `host=claude`
  - `/runtime` reports `model_host: gpt` and `adapter: generic+gpt` when called with `host=gpt`
  - All tools return `status: blocked` + `reason: host_validation_failed` when no host is passed — silent fallback to any host identity is not permitted
  - `/verify`, `/debug`, and client-executing calls follow the same host-resolution behavior
  - No caller surface depends on inherited process env alone for correct host identity
- **constraints:**
  - No command registry changes
  - No new public slash commands
  - Preserve locked shared-runtime vs host-layer truth model
  - Do not infer host from assistant identity unless that signal is explicitly available in the request path
  - No silent default to Claude or GPT when host is absent

## WQ-019 — Wire ClosureGate into post-turn execution flow

- **date:** 2026-03-29
- **status:** closed
- **closed_date:** 2026-03-29
- **resolution:** ClosureGate wired into `handle_user_turn_structured()` in `runtime_entrypoint_wired.py`; reads hook record via `VerificationResultConsumer.get_post_turn(turn_id)`, evaluates gate, writes `closure_verdict_{turn_id}.json` to `STATE_ROOT/hooks/`; fully non-blocking (bare try/except); verified live — two consecutive turns produced `eligible: true`, `basis: queue_rules.md Section 3`, `gap: null`
- **owner:** Engineering
- **goal:**
  - Call `ClosureGate.evaluate()` automatically after post-turn evidence is written, and record the verdict in a machine-readable surface for downstream inspection
- **context:**
  - `ClosureGate` is fully implemented in `runtime/entry/closure_gate.py` with three gates (evidence present, verifier called, verdict ok) plus Section 8 cross-env path
  - `fire_post_turn_hook()` writes hook records with verifier evidence after every command turn
  - `VerificationResultConsumer` reads those records back as `HookResult`
  - Currently `ClosureGate` has zero callsites — it is never invoked automatically
- **tasks:**
  - Locate `VerificationResultConsumer` and confirm it can read the hook record written by `fire_post_turn_hook()` for the same `turn_id`
  - After `fire_post_turn_hook()` completes in `runtime_entrypoint_wired.py`, call `VerificationResultConsumer.get_post_turn(turn_id)` and pass the result to `ClosureGate.evaluate()`
  - Write the `ClosureVerdict` to a machine-readable record (alongside or within the existing hook file, or as a separate verdict file)
  - Ensure errors in gate evaluation are caught and do not propagate to the turn result
- **files_to_modify:**
  - `runtime/entry/runtime_entrypoint_wired.py` (primary — add gate call post-turn)
  - `runtime/entry/closure_gate.py` (read-only reference)
  - `runtime/entry/verification_result_consumer.py` (read-only reference)
- **success_criteria:**
  - After every command turn, a `ClosureVerdict` is produced and written automatically
  - `eligible: true` verdicts are recorded when verifier passes
  - `eligible: false` verdicts carry an explicit `gap` field
  - Gate evaluation failure does not block or alter the turn result
  - No manual invocation required
- **constraints:**
  - Do not modify `ClosureGate` logic
  - Do not block turn execution on gate failure
  - Do not alter existing hook record format
  - Scope to post-turn wiring only — no new commands, no new public surfaces

## WQ-038 — Environment Parity Preflight

- **date:** 2026-03-31
- **status:** closed
- **closed_date:** 2026-03-31
- **resolution:** `prototype/harness/environment_parity.py` created — 7 preflight checks (config accessible, required config keys, Python ≥3.10, cwd reachable, fixture dir + context_packet.yaml, outputs dir writable, manifest parent exists); detect-only, never raises, fail-closed on missing config; blocking vs. warning distinction (outputs_dir = non-blocking); `run_preflight()` wired into `run_one()` and `run_interactive_session()` in `run.py`; `--skip-parity` override added; live check returns clean PASS against current environment. QA: PASS. RTK: truth_cleared_final_report.
- **priority:** P2
- **signal:** implementation
- **owner:** Engineering
- **goal:**
  - Detect environment mismatches before harness execution begins; surface blocking vs. non-blocking conditions; never auto-repair; fail closed when config is absent
- **success_criteria:**
  - 7 preflight checks implemented with blocking/warning distinction
  - Integrated into both run paths with --skip-parity override
  - Returns structured ParityResult, never raises
  - Live parity check passes clean against current environment
- **constraints:**
  - Detect-only — no auto-repair logic
  - Fail closed on missing config
  - Must not alter run behavior on clean environment

## WQ-037 — Regression Tracker

- **date:** 2026-03-31
- **status:** closed
- **closed_date:** 2026-03-31
- **resolution:** `prototype/harness/regression_tracker.py` created — 4-state model (proven/unproven/regressed/blocked) derived entirely from `run_manifest.jsonl`; state transitions tracked per system_prompt_hash bucket; cross-hash transitions reset bucket state; public API: `evaluate()`, `query(test_case)`, `report()`; `run_post_regression()` wired into `run_one()` and `run_interactive_session()` in `run.py`; live result: 8 proven, 1 regressed (REAL_001 under hash b0a7e16aaff7), 0 blocked, 0 unproven. QA: PASS. RTK: truth_cleared_final_report.
- **priority:** P2
- **signal:** implementation
- **owner:** Engineering
- **goal:**
  - Derive regression state from run_manifest.jsonl per test case; surface proven/unproven/regressed/blocked without inference; alert on regression after each manifest write
- **success_criteria:**
  - 4-state model with per-hash-bucket tracking
  - State derived only from recorded manifest evidence
  - Wired into both run paths with post-run regression alert
  - Live evaluation correctly identifies REAL_001 as regressed
- **constraints:**
  - No inference beyond recorded manifest evidence
  - Cross-hash transitions must reset bucket state
  - Must not modify manifest or any source file

## WQ-018 — Surface provider capability gate in runtime/debug output

- **date:** 2026-03-29
- **status:** closed
- **closed_date:** 2026-03-30
- **resolution:** `provider_capability_gate` written to `runtime_health_state` in `_route_conversation()` (host_router.py); pre-initialized in `_runtime_health_defaults()` so field is present from startup; rendered in both `/runtime` (single line) and `/debug` (section with allowed/tier/reason); verified live — `/runtime` returns `provider_capability_gate: True`
- **owner:** Engineering
- **goal:**
  - Expose `mediation_summary.capability_gate` on a runtime-visible audit surface so provider enforcement is inspectable via MCP commands without reading hook files
- **context:**
  - `capability_gate` result is populated per turn in `mediation_summary` (host_router.py lines 372–375) and flows into `RouteResult.payload`
  - It is correctly enforced — blocks with `provider_capability_gate` when a provider lacks a required capability
  - It is NOT currently surfaced in `/runtime` or `/debug` output — only reachable in hook JSON files
  - Making it visible completes the audit surface for provider enforcement
- **tasks:**
  - Identify where `runtime_health_state` is assembled for `/runtime` and `/debug` output
  - Add a `provider_capability_gate` field to the runtime health state that captures the last evaluated gate result (allowed/blocked, tier, reason if blocked)
  - Update it on each mediated turn from `mediation_summary["capability_gate"]`
  - Verify the field appears in `/runtime` and `/debug` output via live MCP calls
- **files_to_modify:**
  - `runtime/router/host_router.py` (write gate result to health state)
  - `runtime/entry/runtime_entrypoint_wired.py` (verify health state flows to output)
- **success_criteria:**
  - `/runtime` or `/debug` output includes a `provider_capability_gate` field after any mediated turn
  - Field shows `allowed: true` for passing turns and `allowed: false` + `reason` for blocked turns
  - No change to gate enforcement logic — surfacing only
  - Verified via live MCP call on at least one host
- **constraints:**
  - Do not modify `CapabilityGate` or `capability_gate.py`
  - Do not alter policy.py turn class mappings
  - Surfacing only — no new enforcement behavior
  - No new public slash commands
