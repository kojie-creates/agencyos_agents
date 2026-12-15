# WQ-036 — Runtime Primitives Decision Memo
**Hooks · Skills · MCP**
*Investigation only — no behavior changes in this work item*
*2026-03-31*

---

## Investigation Note

The files listed in the work item (`memory_core/derived_store.py`, `staleness.py`, `embedding_pipeline.py`, `event_filter.py`, `projections/summary.py`, `projections/pattern.py`) do not exist in the current codebase. They represent the planned full system architecture — not the current prototype.

This memo maps lifecycle behaviors from what does exist (prototype runner, harness, context formatter, Obsidian boundary spec) and projects the hook model forward into the planned system. No behavior was inferred beyond what is already specified or implemented.

---

## Part 1 — Implicit Lifecycle Triggers

### Prototype (existing code)

These behaviors already fire in the running system. None are formally named or observable from outside their respective modules.

| Trigger point | Where it fires | Current behavior |
|---|---|---|
| Context packet loaded | `session_runner.py` — `run_session()` / `run_interactive()` | YAML loaded, formatted, injected into system prompt. No hook. |
| First-session branch | `context_formatter.py` — `format_context_packet()` | Branches on `first_session` flag, returns early with minimal context. No hook. |
| Engine initialized | `session_runner.py` — before turn loop | System prompt + context block assembled and passed to API client. No hook. |
| Turn received | `session_runner.py` — per-turn loop | User input appended to messages, engine called, response captured. No hook. |
| Artifact requested | `session_runner.py` — post-loop | Artifact emission triggered, extracted, validated. No hook. |
| Session complete | `run.py` | Transcript saved, manifest written, harness triggered. No hook. |
| Evaluation started | `harness.py` — `evaluate()` | Rubric loaded, artifact parsed, check sequence begins. No hook. |
| Check completed | `harness.py` — per-check | Each check (evaluation, because, outcome, posture, derivability) runs independently. No hook. |
| Derivability watch active | `harness.py` — conditional | Only fires if rubric enables `derivability_watch`. No hook. |

### Planned full system (from Obsidian boundary spec)

These behaviors are specified in the architecture but have no code yet.

| Trigger point | Where it fires | Specified behavior |
|---|---|---|
| Vault query | Plugin — inbound | Recent reflections, threads, decisions, patterns retrieved from Obsidian. |
| Context packet assembled | Plugin — inbound | Filtered, scoped payload delivered to InnerLight before session start. |
| Guidance cycle complete | InnerLight — post-session | Artifact emitted and ready for routing. |
| Artifact routed | Plugin — outbound | Artifact received, vault note created, tags applied, graph linked. |
| Raw event written | `memory_core` (planned) | New event appended to raw store — projection rebuild may be needed. |
| Projection built | `memory_core` (planned) | Summary or pattern derived from raw events. |
| Embedding invalidated | `memory_core` (planned) | Raw event changed after embedding — downstream must rebuild. |
| Retrieval used | `memory_core` (planned) | Context packet assembled from derived store — causality log entry warranted. |
| Pattern surfaced | `memory_core` (planned) | Pattern signal included in context packet for a session. |

---

## Part 2 — Minimal Hook Model

**Design rule:** hooks name existing fire points. They do not introduce new logic. The named hook is a registration point — code that fires at that point stays where it is. The hook makes it observable and optionally extensible.

### Prototype hooks (define now, implement when needed)

```
on_context_assembled(context_packet: dict, test_case: str)
on_engine_initialized(system_prompt: str, context_block: str, run_id: str)
on_turn_received(turn_number: int, user_text: str, run_id: str)
on_artifact_parsed(artifact: dict, run_id: str)
on_session_complete(transcript: Transcript, run_id: str)
on_evaluation_complete(result: dict, run_id: str)
```

### Full system hooks (names reserved now — contracts finalized when memory_core is built)

The names below are reserved. Signatures are provisional. Input/output contracts must be finalized against real code — do not treat these as implementation-ready.

```
on_context_packet_assembled(packet: dict, session_id: str)
on_guidance_cycle_complete(artifact: dict, session_id: str)
on_artifact_routed(artifact: dict, vault_path: str)
on_raw_event_written(event: dict)
on_projection_built(projection_type: str, source_events: list)
on_embedding_invalidated(event_id: str, reason: str)
on_retrieval_used(context_packet: dict, session_id: str)
on_pattern_surfaced(pattern: dict, session_id: str)
```

**Input/output contract for all hooks:**
- Input: structured dict or typed object (no raw strings)
- Output: none (hooks are observers, not modifiers)
- Timing: synchronous, fires before downstream action completes
- Failure behavior (prototype hooks): hook failure must not block the main execution path. This rule applies to the prototype observer layer only. Full-system hooks that serve compliance or integrity functions — such as causality logging on retrieval — may need to be blocking. Evaluate per hook when `memory_core` is built.

---

## Part 3 — Skill Extraction Candidates

### Candidate evaluation

**`context_formatter.py` → "context assembly skill"**
- Hard to test independently? No — it's already a pure function with no side effects.
- Hard to modify independently? No — it has no external dependencies.
- Reused across multiple surfaces? Currently one surface (runner). Will be reused when plugin is built.
- **Verdict: already a de facto skill. Formal naming deferred — extract when the plugin is built and a second consumer exists.**

**Pattern-card generation**
- Hard to test independently? Yes — currently no code at all. Lives as a manual process.
- Hard to modify independently? Yes — no isolated unit to modify.
- Reused across multiple surfaces? Not yet.
- **Verdict: not an extraction candidate. There is nothing to extract. This becomes a skill when the first implementation is written.**

**Semantic event classification (`event_filter.py`)**
- Hard to test independently? Yes — the file doesn't exist yet.
- Hard to modify independently? Yes — same reason.
- Reused across multiple surfaces? Will be (retrieval, projection, embedding pipeline).
- **Verdict: high-value extraction candidate. Build as a named skill from the first line of code — do not let it become embedded logic first.**

**Trust-boundary response shaping**
- Hard to test independently? Yes — lives entirely in the system prompt.
- Hard to modify independently? No — the system prompt is already a discrete file.
- Reused across multiple surfaces? No — single engine instance.
- **Verdict: not an extraction candidate. The system prompt is already its own unit. No further extraction needed.**

**`artifact_parser.py` → "artifact validation skill"**
- Hard to test independently? No — already a pure extraction and validation function.
- Hard to modify independently? No — self-contained.
- Reused across multiple surfaces? Runner and harness both use it.
- **Verdict: already a de facto skill. No action needed.**

### Criteria for when a behavior should become a formal skill

A behavior warrants extraction into a named skill when **two or more** of the following are true:
1. It is invoked from more than one surface (runner, harness, plugin, pattern engine)
2. Its failure mode is distinct from the failure mode of the surrounding code
3. Its inputs and outputs can be fully specified without reference to session state
4. Changing it requires understanding the whole system rather than just one file
5. It would benefit from independent testing (unit tests, input/output validation)

---

## Part 4 — MCP Readiness

**Current external callers:** None. The prototype is entirely self-contained. No system outside the prototype calls into InnerLight or reads from it at runtime.

**Potential future caller:** The Obsidian plugin. Per the prototype architecture spec, the plugin is explicitly deferred ("Not needed to test engine behavior"). No timeline is set.

**What an external interface would need to expose:**
- Session start: `POST /session/start` with context packet
- Turn delivery: `POST /session/{id}/turn` with user text
- Session close: `POST /session/{id}/close`
- Artifact retrieval: `GET /session/{id}/artifact`

**Integration demand confirmed?** No.

**Decision:** No action. Revisit when Obsidian plugin development begins. Do not build an MCP surface speculatively.

---

## Decision Summary

| Primitive | Decision | Rationale |
|---|---|---|
| **Hooks (prototype)** | Define only — no implementation | Fire points are named above. Implement as registration mechanism only when the first subscriber is needed. |
| **Hooks (full system)** | Names reserved — contracts finalized when code exists | Signatures are provisional. Blocking vs non-blocking decided per hook at implementation time. |
| **Skills — context formatter** | Defer — extract when second consumer exists | Already well-bounded. No action until plugin creates a second caller. |
| **Skills — semantic event classifier** | Extract on first write | Build as a named skill from line one. Do not embed it. |
| **Skills — pattern-card generation** | Additive, not extraction | No code to extract. Write as a skill when first implemented. |
| **Skills — trust-boundary shaping** | No action | System prompt is already its own unit. |
| **MCP** | No action | No current or confirmed near-term external caller. |

---

## Recommended Next Steps

1. **Name the prototype hooks** — add a `hooks.py` stub with the six prototype hook signatures above. No implementation. This makes the fire points visible without changing any behavior.
2. **Treat semantic event classifier as a skill from day one** — when `event_filter.py` is written, write it to the skill interface spec, not as embedded logic.
3. **Revisit MCP when plugin development begins** — the plugin boundary spec already defines the interface. Converting it to an MCP surface is a small step from there.

Nothing in this memo changes any existing runtime behavior.

---

**Summary:** Name the fire points, write the classifier as a skill from day one, and do nothing on MCP until something real needs to call in.

---

*Investigation scope: `session_runner.py`, `harness.py`, `context_formatter.py`, `obsidian_boundary_spec.md`, `prototype_architecture.md`. Files listed in WQ-036 (`memory_core/*.py`) confirmed absent — investigation conducted against existing code and architectural specs.*
