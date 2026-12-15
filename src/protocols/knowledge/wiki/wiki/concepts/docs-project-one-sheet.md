---
authority: derived
source: raw/docs--project_one_sheet.md
last_updated: 2026-04-05
---

# InnerLight OS — Project One-Sheet

Updated: 2026-03-28

## What It Is

InnerLight OS is a custom Python runtime that owns the ingress boundary for all user input before any model interaction occurs. Every turn is classified and routed deterministically. The model is downstream infrastructure, not the control plane.

The system runs live on two surfaces: a FastAPI UI server and an MCP connector (Claude). Both surfaces feed through the same `handle_user_turn()` boundary.

## System Status

**Runtime: fully wired and verified.**

| Layer | Status |
|---|---|
| Ingress boundary (FastAPI + MCP) | ✅ Live |
| Slash-command routing | ✅ Deterministic |
| Turn classification | ✅ Active |
| Provider registry + selection policy | ✅ Active |
| Identity context injection (SOUL / IDENTITY / USER) | ✅ Active |
| Memory layer (store + recall + /memory command) | ✅ Active |
| Signal engine (Read → Collapse → Archetype → Response) | ✅ Active |
| Execution proof (/verify nonce-write-hash-readback) | ✅ Confirmed live |
| UI surfaces (Home / Chat / Agents / Sessions / Persistence) | ✅ Active |
| GPT runpack (v1_gpt_runpack) | ✅ Manifest authoritative |
| Two-machine sync | ✅ Resolved — git push/pull |

**Open queue: 7 tickets, all documentation / architecture layer. No implementation blocked.**

## Recently Closed (2026-03-28)

- Clarified `packaging_readiness: conditional` — correct idle truth state
- Closed manifest and runpack truth gap — manifest now authoritative
- Rebuilt GPT runpack from current manifest — all three dirs present
- Resolved two-machine sync friction — git workflow confirmed

## What's Open

### Architecture / Documentation (7 tickets)

1. `RuntimeStateUpdate` parameter object — behavior-preserving refactor
2. Define host capability contract — make capabilities explicit
3. Add artifact lifecycle model — formalize state transitions
4. Unify runtime and debug state terminology — reduce drift
5. Formalize memory tier definitions — T1-T4 scoping
6. Add lightweight MCP-facing health endpoint — fast availability check
7. Bounded trace and replay validation surface — structural replay

## Near Frontier

All seven open tickets are about making the system more inspectable, self-describing, and honest — not adding new capabilities.

## Developer Workflow

- PC: primary codebase
- Mac: live MCP server
- Sync: git (push from PC, pull on Mac, restart MCP server)

## Related Pages

- [docs-maturity-map.md](docs-maturity-map.md) — detailed maturity status
- [docs-ownership-validation.md](docs-ownership-validation.md) — ownership lane validation
- [docs-install.md](docs-install.md) — setup and bootstrap
