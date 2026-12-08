# InnerLight OS — Project One-Sheet
_Updated: 2026-03-28_

---

## What it is

InnerLight OS is a custom Python runtime that owns the ingress boundary for all user input before any model interaction occurs. Every turn is classified and routed deterministically. The model is downstream infrastructure — not the control plane.

The system runs live on two surfaces: a FastAPI UI server and an MCP connector (Claude). Both surfaces feed through the same `handle_user_turn()` boundary.

---

## Where we are

**Runtime: fully wired and verified.**

| Layer | Status |
|---|---|
| Ingress boundary (FastAPI + MCP) | ✅ Live |
| Slash-command routing | ✅ Deterministic |
| Turn classification (command / system_query / command_followup / general) | ✅ Active |
| Provider registry + selection policy | ✅ Active |
| Identity context injection (SOUL / IDENTITY / USER) | ✅ Active |
| Memory layer (store + recall + /memory command) | ✅ Active |
| Signal engine (Read → Collapse → Archetype → Response) | ✅ Active |
| Execution proof (/verify nonce-write-hash-readback) | ✅ Confirmed live |
| UI surfaces (Home / Chat / Agents / Sessions / Persistence) | ✅ Active |
| GPT runpack (v1_gpt_runpack) | ✅ Manifest authoritative |
| Two-machine sync | ✅ Resolved — git push/pull |

**Open queue: 7 tickets, all documentation / architecture layer. No implementation blocked.**

---

## What we just closed (2026-03-28)

| Ticket | Resolution |
|---|---|
| Clarify `packaging_readiness: conditional` | `conditional` is correct idle truth. Canonical doc written to `canonical/schemas/packaging_readiness_states.md`. No code change needed. |
| Close manifest and runpack truth gap | `runtime/memory/memory_store.py` was undeclared. Manifest updated. Bootstrap duplicate documented. Manifest is now authoritative. |
| Rebuild GPT runpack from current manifest | Already satisfied. All three flagged dirs (`identity/`, `providers/`, `signal/`) present and populated. |
| Two-machine sync friction | Resolved. Repo cloned directly to Mac desktop as the active `innerlight_v_next` folder. Workflow is now: push from PC, pull on Mac. Manual copy pattern retired. |

---

## What's open

### Architecture / documentation (no implementation blocked)

| # | Ticket | What it does |
|---|---|---|
| 4 | `RuntimeStateUpdate` parameter object | Cleans up `_finalize_route_state` and `_update_runtime_health_state` — removes long repeated kwarg lists. Behavior-preserving refactor only. |
| 5 | Define host capability contract | Makes host capabilities (path support, handoff, download, staging, delivery confirmation) explicit and inspectable. Currently inferred, not declared. |
| 6 | Add artifact lifecycle model | Formalizes artifact state transitions: `staged → rendered → packaged → handed_off → user_visible`. Delivery truth becomes a lifecycle, not a binary. |
| 7 | Unify runtime and debug state terminology | Normalizes field names across `/runtime`, `/debug`, kernel snapshot, and handoff state. Reduces operator-facing drift. |
| 8 | Formalize memory tier definitions | Distinguishes runtime memory, kernel memory, and persistent/profile memory. Canonically scoped. |
| 9 | Add lightweight MCP-facing health endpoint | Simple server-up check that doesn't require a full runtime command. Lets tooling verify bridge availability fast. |
| 10 | Bounded trace and replay validation surface | Structural replay of last decisive execution path using router events, delta packets, and handoff packets. |

### Recommended sequence

Tickets 5, 6, 7 are closely related — capability contract, lifecycle model, and terminology unification all touch the same delivery and handoff surface. Good to do together.

Ticket 4 (`RuntimeStateUpdate`) is self-contained — can go any time.

Tickets 8, 9, 10 are independent and can be sequenced freely.

---

## Where we're going

**The near frontier: observation and integrity.**

All seven open tickets are about making the system more inspectable, self-describing, and honest — not about adding new capabilities. The runtime executes correctly. The next layer is making that execution easier to reason about, audit, and extend.

After that, the natural next phase is **the human UI**. The FastAPI server has a working interface but it's a stub. The production UI frontier — Chat surface behavior, session continuity across page loads, agent reveal UX, and client artifact delivery — is the next major build layer.

**Dev workflow:** PC is the primary codebase. Mac hosts the live MCP server. Sync is git — push from PC, pull on Mac, restart MCP server to activate. No manual copy required.

---

## Runtime health (live as of session start)

```
execution_readiness:  complete
packaging_readiness:  conditional  ← correct idle truth; no /client run this session
identity_context_loaded: true
memory_events_recorded: 3
ingress_surface: mcp
/verify: SYSTEM VERIFIED ✅
```
