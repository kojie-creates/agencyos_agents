# Claude Code Gap Analysis — InnerLight Applicability
**Date:** 2026-03-31
**Source:** https://github.com/nirholas/claude-code (npm source map, ~512k lines TypeScript, released March 31 2026)
**Scope:** Five areas — Agent Loop / Tool Execution / Permission System / MCP Integration / Skill-Plugin System / Security

---

## 1. Agent Loop & Tool Execution

### What Claude Code Does
- Entry: `main.tsx` → `Commander.js` → `QueryEngine.ts` (~46k lines — the core agent loop)
- Loop: LLM API call → parse response → if tool_use block → dispatch tool → inject result → repeat until no tool_use
- Tools are self-contained modules: each declares Zod-validated input schema, permission requirements, `isConcurrencySafe()` flag, execution impl, and an Ink/React UI component for terminal rendering
- `AppState` is passed into every tool invocation as shared context — tools can read session state without going through the router
- Concurrency: Claude Code runs concurrent tool calls when `isConcurrencySafe()` returns true for all selected tools

### InnerLight Current State
- Routing is handled in `host_router.py` — single-threaded, sequential
- Tools (slash commands) are dispatched by pattern match, not a formal tool schema
- No declared concurrency model — everything blocks
- No shared AppState object — tools access state through whatever the router injects at invocation time

### Gaps / Actionable
| Gap | Priority | Notes |
|-----|----------|-------|
| No formal tool schema (input contract + permission declaration per tool) | Medium | Would make tool validation and auditing tractable |
| No concurrency model | Low | InnerLight is single-user/single-session; not urgent |
| No tool-level UI component separation | Low | Terminal rendering is Ink-specific; not directly portable |
| AppState as shared context object | Medium | Currently implicit; formalizing would reduce coupling in host_router |

---

## 2. MCP Integration

### What Claude Code Does
- Supports **6 transport types**: stdio, SSE, HTTP streaming, WebSocket, SDK-controlled, Claude.ai proxy
- Tool discovery via `fetchToolsForClient()` with LRU cache (20-server hard limit)
- Also acts as **MCP server** itself (`src/entrypoints/mcp.ts`) — Claude Code can be a tool in another agent's context
- Channel permissions in `channelPermissions.ts` / `channelAllowlist.ts` — per-server capability gating
- Official registry at `api.anthropic.com/mcp-registry/v0/servers` — fail-closed, 5s timeout, commercial-visibility filtered
- MCP server config is stored in CLAUDE.md (project-level) or user-level config — auto-discovered on load

### InnerLight Current State
- MCP is consumed (InnerLight runtime exposes tools via MCP to Cowork/Claude)
- InnerLight is not itself acting as an MCP server in a chained-agent capacity
- No per-server channel permission model — capability gating is implicit in tool dispatch
- No registry integration — servers are configured manually

### Gaps / Actionable
| Gap | Priority | Notes |
|-----|----------|-------|
| InnerLight cannot act as MCP server in a multi-agent chain | High | Claude Code's mcp.ts pattern is the model — enables InnerLight-as-tool in orchestrated workflows |
| No channel permission model (per-MCP-server capability gating) | Medium | Currently all-or-nothing; Claude Code gates per server + channel |
| No formal LRU cache / discovery layer for MCP clients | Low | Relevant if InnerLight adds multi-server MCP consumption |
| No registry integration for MCP discovery | Low | Current manual config is fine at InnerLight's scale |

---

## 3. Skill / Plugin System

### What Claude Code Does
- **SKILL.md format**: YAML frontmatter with fields: `name`, `description`, `when-to-use`, `user-invocable`, `paths`, `allowed-tools`, `arguments`
- **5 load sources** in priority order: user-global → project-local → `.claude/skills/` → symlinked → bundled defaults
- **16 bundled skills** shipped with the binary
- **Dynamic activation**: skills can declare path patterns — only activated when the working directory matches
- `loadSkillsDir.ts` handles parallel loading, deduplication via symlink resolution
- Skills can restrict which tools they expose (`allowed-tools` whitelist)
- Skills are **not injected into context** — they are dispatched as sub-prompts when the agent determines they match

### InnerLight Current State
- Skills exist and use a similar SKILL.md + YAML frontmatter approach — this is **already converged**
- Plugin system (via `.claude/skills/`, `.remote-plugins/`, `.local-plugins/`) closely matches Claude Code's 5-source load order
- `skill-creator` skill exists for authoring new skills
- **Missing**: path-pattern conditional activation (skills always load regardless of working directory)
- **Missing**: `allowed-tools` per-skill whitelist (InnerLight skills don't gate tool access)
- **Missing**: Symlink deduplication in loader (InnerLight likely doesn't encounter this at current scale)

### Gaps / Actionable
| Gap | Priority | Notes |
|-----|----------|-------|
| No path-pattern conditional skill activation | Low | Only matters with large skill sets where context pollution is a risk |
| No `allowed-tools` per-skill gating | Medium | Security-relevant: a skill that should only read files shouldn't be able to write |
| No symlink deduplication in skill loader | Low | Not urgent at current scale |
| Skill dispatch mechanism (sub-prompt vs injected) | Informational | InnerLight uses injection; Claude Code uses dispatch. Both are valid — worth noting the tradeoff |

---

## 4. Permission System

### What Claude Code Does
- **5-step flow** in `PermissionContext.ts`:
  1. Hooks execute first (pre-permission interception)
  2. Bash classifier evaluates the command
  3. User interaction if classifier is uncertain
  4. Decision flows out (allow / deny / ask)
  5. Queue operations track pending decisions

- **4 permission modes**: `default` (ask for writes), `plan` (ask for everything), `bypassPermissions` (dev/test), `auto` (ML-inferred based on prior decisions)
- Wildcard patterns like `Bash(git *)` — operations matching the pattern are auto-allowed
- Permission decisions are **logged for analytics** — the `auto` mode learns from history
- Tool sandboxing: `isConcurrencySafe()` + permission mode combine to determine execution safety

### InnerLight Current State
- Permission model is implicit — tools run when dispatched, no formal allow/deny/ask flow
- No hook layer before tool execution
- No ML auto-mode or pattern learning
- No queued pending decisions
- Closest equivalent: the `TIER_2_INJECTION_CAP` in `memory_access.py` is a bounded-access constraint, not a permission gate

### Gaps / Actionable
| Gap | Priority | Notes |
|-----|----------|-------|
| No formal permission flow (hooks → classify → interact → decide → queue) | Medium | InnerLight's tool surface is currently small enough to not need this, but it should be designed before tool count grows |
| No `auto` / ML permission mode | Low | Premature until base permission model exists |
| No wildcard pattern allowlisting | Low | Follow-on to formal permission model |
| No analytics logging for permission decisions | Low | Follow-on |

---

## 5. Security

### What Claude Code Does
- **OAuth 2.0 flows** for MCP server auth — PKCE-based, stored in system keychain (not env vars)
- Tool-level sandboxing via Zod schema validation on all inputs before execution
- Bash tool has dedicated classifier that runs before permission check — detects risky commands
- `bypassPermissions` mode is gated by environment check — cannot be enabled in production contexts
- Channel allowlists enforce which MCP servers can register which tool types
- **Injection defense** baked into system prompts — content from tool results explicitly marked as untrusted
- No network access from within tool execution by default — tools that need it declare it

### InnerLight Current State
- No OAuth implementation — MCP auth is handled at the Cowork / Claude layer, not InnerLight
- No Bash classifier — InnerLight doesn't execute shell commands from within the runtime
- No Zod-equivalent schema validation on tool inputs (Python, ad-hoc validation)
- Injection defense exists at the Claude system prompt layer (Cowork) — not within InnerLight runtime itself
- No declared "tool needs network" contract

### Gaps / Actionable
| Gap | Priority | Notes |
|-----|----------|-------|
| No Pydantic/schema validation on tool inputs at dispatch time | Medium | `memory_store.append()` does field validation; broader tool input validation is missing |
| No equivalent of Bash classifier (risky-operation pre-check) | Low | InnerLight doesn't execute shell; but a "risky event" classifier for memory writes could be valuable |
| OAuth / keychain for MCP server auth | Informational | Handled upstream by Cowork layer — not InnerLight's responsibility currently |
| No declared tool capability contract (network, filesystem, etc.) | Low | Useful for auditing as tool surface grows |

---

## Summary: Highest-Value Gaps for InnerLight

These are the findings most worth acting on, ranked by impact-to-effort:

1. **InnerLight as MCP server** — enables InnerLight to participate in orchestrated multi-agent workflows as a tool, not just a consumer. Claude Code's `mcp.ts` is the reference. **High value, targeted scope.**

2. **AppState as explicit shared context object** — formalizing what currently flows implicitly through `host_router.py` would reduce coupling and make tool invocation auditable. **Medium value, medium effort.**

3. **`allowed-tools` per-skill gating** — prevents a skill from accessing tools beyond its stated scope. Security-relevant as skill count grows. **Medium value, low effort.**

4. **Formal permission model (even a minimal 3-state: allow/deny/ask)** — currently all tool dispatch is implicit. A lightweight permission layer before the tool surface grows would be significantly easier than retrofitting later. **Medium value, medium effort.**

5. **Pydantic input validation at tool dispatch** — `memory_store.append()` validates its own schema; other dispatch paths don't. Standardizing this is low-cost and improves reliability. **Low-medium value, low effort.**

---

## Not Applicable to InnerLight

- **Ink/React terminal UI components** — InnerLight is headless; rendering is handled by Claude/Cowork
- **Concurrency model** — single-user, single-session; not relevant at current scale
- **ML auto-permission mode** — premature; build base permission model first
- **Context compression (compact service)** — managed by Claude's context window, not InnerLight's responsibility
- **Bun runtime** — InnerLight is Python; TypeScript-specific infra doesn't apply
