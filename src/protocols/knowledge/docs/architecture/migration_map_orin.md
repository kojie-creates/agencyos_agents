# InnerLight → Orin Migration Path Mapping

**Created:** 2026-04-08  
**Source Root:** `/sessions/dazzling-trusting-johnson/mnt/innerlight_v_next/`  
**Target Root:** `Orin/`  
**Structure:** Four-layer architecture (context, skills, tools, knowledge, runtime, ui, team, tests, distributions)

---

## Mapping Overview

### Legend
- **→** direct relocation
- **→ (consolidate)** merged into parent structure
- **✗ DELETE** remove entirely (regenerated on build)
- **? DECISION** needs architect decision before migration

---

## TIER 1: Context Layer

Consolidated identity, preferences, rules, and governance. Single system prompt.

### Files & Directories

| Current Path | Target Path | Notes |
|---|---|---|
| `CLAUDE.md` | `Orin/CLAUDE.md` | Consolidate with innerlight-agents/CLAUDE.md into single unified system prompt |
| `canonical/identity/` | `Orin/context/identity/` | IDENTITY.md, SOUL.md, USER.md — read-only in canonical, preserve structure |
| `canonical/governance/` (56 files) | `Orin/context/governance/` | All governance rules, policies, decision matrices — read-only, preserve full tree |
| `canonical/schemas/` | `Orin/context/schemas/` | Runtime schema definitions — read-only |
| `canonical/router/` | `Orin/context/router/` | Router specifications and decision logic — read-only |
| `canonical/builder/` | `Orin/context/builder/` | Builder patterns and construction rules — read-only |
| `canonical/commands/` | `Orin/context/commands/` | Command definitions and routing — read-only |
| `canonical/adapters/` (4 files) | `Orin/context/adapters/` | Claude/GPT/Grok/Generic adapter specs — runtime config layer, not runtime code |
| `canonical/host/` (1 file) | `Orin/context/host/` | Host wrapper specification — enforces command execution semantics |
| `canonical/themes/` | `Orin/context/themes/` | Theme and presentation rules — read-only |
| `innerlight-agents/CLAUDE.md` | `Orin/context/agents/CLAUDE.md` | Role definitions and execution model — consolidate with root CLAUDE.md |
| `innerlight-agents/.claude/agents/` | `Orin/context/agents/.claude/` | 6 agent role files (architect, distribution-packager, engineering, product-steward, qa-tester, runtime-truth-keeper) |

### Decision Points

**Q: Canonical/adapters vs tools layer?**
- **Decision: Context.** Adapters define runtime identity and host selection logic — this is governance/configuration, not connector code. They're read-only canonical specs that route to different host shims at runtime.

**Q: Canonical/host vs tools layer?**
- **Decision: Context.** Host wrapper spec defines deterministic enforcement semantics — part of the governance model, not implementation. The actual host_shims/ code stays in runtime/ as Python internals.

---

## TIER 2: Skills Layer

Repeatable workflows, patterns, and procedural knowledge.

### Constraints
- `.claude/skills/` remains managed by Cowork. Do NOT move or restructure.
- Plugin skills are session-mounted externals, not migrated.
- Engine skills (runtime/skills/) stay in runtime Python package — internal structure untouched.

### Files & Directories

| Current Path | Target Path | Notes |
|---|---|---|
| `runtime/skills/` | `Orin/runtime/skills/` | Python package internals — moved as unit, no restructuring |
| `.claude/skills/` | `Orin/.claude/skills/` | Cowork-managed, stays as-is |

---

## TIER 3: Tools Layer

Connectors, host shims, MCP server, bootstrap utilities, and build scripts.

### Files & Directories

| Current Path | Target Path | Notes |
|---|---|---|
| `innerlight_mcp.py` | `Orin/tools/mcp/innerlight_mcp.py` | MCP entry point |
| `server/main.py` | `Orin/tools/mcp/server/main.py` | MCP server implementation |
| `server/requirements.txt` | `Orin/tools/mcp/server/requirements.txt` | MCP dependencies |
| `server/.env` | `Orin/tools/mcp/server/.env` | Environment config (keep existing) |
| `innerlight_bootstrap.py` | `Orin/tools/bootstrap/innerlight_bootstrap.py` | Bootstrap initialization |
| `docs/build_onesheet.py` | `Orin/tools/scripts/build_onesheet.py` | Build script for one-sheets |
| `runtime/host_shims/` | `Orin/runtime/host_shims/` | Host abstraction layer — stays in runtime package as Python code |

**Note on Host Shims:** Host wrapper code (Python) is implementation detail of runtime package. Stays in `Orin/runtime/host_shims/` untouched. The spec (`canonical/host/`) moves to `Orin/context/host/`.

---

## TIER 4: Knowledge Layer

Wiki, memory, documentation, profiles, and derived state.

### Files & Directories

| Current Path | Target Path | Notes |
|---|---|---|
| `project-wiki/AGENTS.md` | `Orin/knowledge/wiki/AGENTS.md` | Mutability rules — read-only |
| `project-wiki/raw/` | `Orin/knowledge/wiki/raw/` | Source files — read-only, never modify |
| `project-wiki/canonical/` | `Orin/knowledge/wiki/canonical/` | Frozen contracts — read-only, never modify |
| `project-wiki/wiki/` | `Orin/knowledge/wiki/wiki/` | Derived pages — LLM-maintained |
| `project-wiki/query.py` | `Orin/knowledge/wiki/query.py` | Wiki query utilities |
| `project-wiki/serve.py` | `Orin/knowledge/wiki/serve.py` | Wiki server |
| `project-wiki/wiki-viewer.py` | `Orin/knowledge/wiki/wiki-viewer.py` | Wiki visualization |
| `project-wiki/wiki-viewer.html` | `Orin/knowledge/wiki/wiki-viewer.html` | Viewer UI |
| `memory_core/` | `Orin/knowledge/memory/` | Indexing/embedding pipeline (Python code, treated as knowledge infra) |
| `staged/` | `Orin/knowledge/profiles/` | Per-person profile artifacts |
| `derived/` | `Orin/knowledge/derived/` | Projection database and derived state |
| `runtime/data/profile_candidates/` | `Orin/runtime/data/profile_candidates/` | Live profile data — stays in runtime package |

### Docs Classification (43 files total)

**Whitepapers (8 files)**
- `InnerLight_OS_Whitepaper_v3.pdf` → `Orin/knowledge/docs/whitepapers/`
- `InnerLight_OS_Whitepaper_v4.docx` → `Orin/knowledge/docs/whitepapers/`
- `InnerLight_OS_Whitepaper_v4_with_response.docx` → `Orin/knowledge/docs/whitepapers/`
- `InnerLight_OS_Whitepaper_v5.docx` → `Orin/knowledge/docs/whitepapers/`
- `InnerLight_OS_Whitepaper_v5.pdf` → `Orin/knowledge/docs/whitepapers/`
- `InnerLight_OS_Whitepaper_v5_dark.pdf` → `Orin/knowledge/docs/whitepapers/`
- `InnerLight_OS_Whitepaper_v6.pdf` → `Orin/knowledge/docs/whitepapers/`
- `InnerLight_OS_Whitepaper_v6_classic.pdf` → `Orin/knowledge/docs/whitepapers/`
- `InnerLight_OS_Whitepaper_v6_dark.pdf` → `Orin/knowledge/docs/whitepapers/`
- `InnerLight_OS_Whitepaper_v6_fixed.pdf` → `Orin/knowledge/docs/whitepapers/`
- `InnerLight_OS_Whitepaper_v7.md` → `Orin/knowledge/docs/whitepapers/`
- `InnerLight_OS_Whitepaper_v7_classic.pdf` → `Orin/knowledge/docs/whitepapers/`
- `InnerLight_OS_Whitepaper_v8.md` → `Orin/knowledge/docs/whitepapers/`

**Engineering Reports (4 files)**
- `InnerLight_Engineering_Report_2026-04-07.md` → `Orin/knowledge/docs/reports/`
- `InnerLight_Project_Status_2026-04-02.docx` → `Orin/knowledge/docs/reports/`
- `InnerLight_Claude_Handoff.md` → `Orin/knowledge/docs/reports/`
- `InnerLight_Handoff_2026-04-04_EOD.docx` → `Orin/knowledge/docs/reports/`

**One-Sheets & Briefs (8 files)**
- `project_one_sheet.md` → `Orin/knowledge/docs/briefs/`
- `innerlight_one_sheet_shared_reality_and_batch_ingestion.md` → `Orin/knowledge/docs/briefs/`
- `governance_onesheet.pdf` → `Orin/knowledge/docs/briefs/`
- `maturity_map.md` → `Orin/knowledge/docs/briefs/`
- `ownership_lane_validation_executive_summary.md` → `Orin/knowledge/docs/briefs/`
- `ownership_lane_validation_full_results.md` → `Orin/knowledge/docs/briefs/`
- `WorkItemTicket_Template.md` → `Orin/knowledge/docs/briefs/`
- `innerlight_work_queue_tickets.md` → `Orin/knowledge/docs/briefs/`

**Architecture & System Docs (11 files)**
- `Inner Light System Blueprint.pdf` → `Orin/knowledge/docs/architecture/`
- `SYSTEM_LAYERS.md` → `Orin/knowledge/docs/architecture/`
- `PROOF.pdf` → `Orin/knowledge/docs/architecture/`
- `ai_ecosystem_architecture.md` → `Orin/knowledge/docs/architecture/`
- `ai-ecosystem-blueprint.html` → `Orin/knowledge/docs/architecture/`
- `innerlight-governance-blueprint.html` → `Orin/knowledge/docs/architecture/`
- `ai_ecosystem_system_prompts.md` → `Orin/knowledge/docs/architecture/`
- `orin_system_prompt_openwebui.md` → `Orin/knowledge/docs/architecture/`
- `whitepaper_architecture.png` → `Orin/knowledge/docs/architecture/`
- `whitepaper_v7_update_sections.md` → `Orin/knowledge/docs/architecture/`

**Runpack & Distribution Specs (4 files)**
- `claude_runpack_spec.md` → `Orin/knowledge/docs/distribution/`
- `grok_runpack_manifest.md` → `Orin/knowledge/docs/distribution/`
- `NewRuntimePackager.md` → `Orin/knowledge/docs/distribution/`

**Reference & Installation (2 files)**
- `INSTALL.md` → `Orin/knowledge/docs/reference/`
- `WORKQUE_ITEMS.md` → `Orin/knowledge/docs/reference/`

**Build Scripts → Tools (1 file)**
- `build_onesheet.py` → `Orin/tools/scripts/build_onesheet.py` (executable script, not doc)

---

## TIER 5: Runtime Core

Python package with unchanged internal structure. Moved as a unit.

### Files & Directories

| Current Path | Target Path | Notes |
|---|---|---|
| `runtime/` | `Orin/runtime/` | **Moved as complete unit.** Do not restructure internals. Includes: |
| ├─ `__init__.py` | `Orin/runtime/__init__.py` | |
| ├─ `admissibility/` | `Orin/runtime/admissibility/` | |
| ├─ `agents/` | `Orin/runtime/agents/` | |
| ├─ `build/` | `Orin/tools/build/` | Standalone scripts; relocated 2026-05-01 (WQ-UNI-3146) |
| ├─ `canonical/` | `Orin/runtime/canonical/` | Python code layer for canonical specs (not read-only) |
| ├─ `data/` | `Orin/runtime/data/` | Data storage including profile_candidates/ |
| ├─ `diagnostics/` | `Orin/runtime/diagnostics/` | |
| ├─ `enforcement/` | `Orin/runtime/enforcement/` | |
| ├─ `entry/` | `Orin/runtime/entry/` | |
| ├─ `host_shims/` | `Orin/runtime/host_shims/` | Host abstraction layer (Python) |
| ├─ `identity/` | `Orin/runtime/identity/` | |
| ├─ `memory/` | `Orin/runtime/memory/` | Memory subsystem (Python code) |
| ├─ `providers/` | `Orin/runtime/providers/` | |
| ├─ `remediation/` | `Orin/runtime/remediation/` | |
| ├─ `resolution/` | `Orin/runtime/resolution/` | |
| ├─ `router/` | `Orin/runtime/router/` | |
| ├─ `signal/` | `Orin/runtime/signal/` | |
| ├─ `skills/` | `Orin/runtime/skills/` | Skills subsystem |
| ├─ `state/` | `Orin/runtime/state/` | Runtime state management |

**Constraint:** No renaming, no restructuring. Python package moved atomically.

---

## TIER 6: UI

Frontend application — peer to runtime, not nested.

### Files & Directories

| Current Path | Target Path | Notes |
|---|---|---|
| `ui/` | `Orin/ui/` | Vite/React app, full tree preserved |

---

## TIER 7: Team Operations

Work queue, handoff packets, and work items.

### Files & Directories

| Current Path | Target Path | Notes |
|---|---|---|
| `work_queue.md` | `Orin/team/work_queue.md` | Current work queue — Product Steward owned |
| `work_queue_closed.md` | `Orin/team/work_queue_closed.md` | Closed work history |
| `handoff_packets/` | `Orin/team/handoff_packets/` | All handoff packets preserved |
| `work_items/` | `Orin/team/work_items/` | All work item definitions |

---

## TIER 8: Tests & Distributions

Test suite and distributable packages.

### Files & Directories

| Current Path | Target Path | Notes |
|---|---|---|
| `tests/` | `Orin/tests/` | Complete test suite |
| `distributions/` | `Orin/distributions/` | Distribution manifests and packages |

---

## Special Cases: Runtime State

**Runtime state** (live execution artifacts) needs a decision before migration.

### Option A: Stay at Root Level
| Current Path | Target Path | Notes |
|---|---|---|
| `runtime_state/` | `Orin/runtime_state/` | Keep separate from versioned code; treat as runtime artifacts |

### Option B: Move to Context
| Current Path | Target Path | Notes |
|---|---|---|
| `runtime_state/` | `Orin/context/runtime_state/` | Group with other live configuration |

**Recommendation: Option A (stays at root)**
- `runtime_state/` contains live execution proof, hooks, memory indices, and profiles
- These are volatile and shouldn't be versioned with code
- Keeping at root (sibling to code layers) maintains clear separation
- Contents: `execution_proof/`, `hooks/`, `memory/`, `persistence/`, `profiles/`

---

## Git & Configuration (Root Level)

Stay at root of new structure.

| Current Path | Target Path | Notes |
|---|---|---|
| `.git/` | `Orin/.git/` | Repository history |
| `.gitignore` | `Orin/.gitignore` | Version control rules |
| `.remember` | `Orin/.remember` | Session memory |
| `.claude/` | `Orin/.claude/` | Cowork agent workspaces (george, innerlight_team, lisa_pizzoni) + worktrees |

---

## Archive / Remove

Items to archive or delete before migration.

| Current Path | Status | Action |
|---|---|---|
| `artifacts/` | Old workspace audit | Archive to `Orin/archive/artifacts/` or delete |
| `workspace/` | Scratch directory | Archive to `Orin/archive/workspace/` or delete |
| `AI_Workflow_Trust_Audit_Offer.docx` | Root doc | Move to `Orin/knowledge/docs/archive/` or delete |
| `__pycache__/` | ✗ DELETE | Regenerated on build |
| `.pytest_cache/` | ✗ DELETE | Regenerated on test run |
| `.tmp.driveupload` | ✗ DELETE | Temporary upload artifact |

---

## Directory Tree: Target Structure (Orin/)

```
Orin/
├── .git/                          # Git repository
├── .gitignore                     # Version control
├── .remember                      # Session memory
├── .claude/                       # Cowork workspace
│   ├── agents/
│   │   ├── george.md
│   │   ├── innerlight_team.md
│   │   └── lisa_pizzoni.md
│   └── worktrees/
│
├── CLAUDE.md                      # Consolidated system prompt (unified)
│
├── context/                       # TIER 1: Identity, governance, rules
│   ├── identity/
│   │   ├── IDENTITY.md
│   │   ├── SOUL.md
│   │   └── USER.md
│   ├── governance/                # 56 governance files
│   ├── schemas/
│   ├── router/
│   ├── builder/
│   ├── commands/
│   ├── adapters/                  # Runtime identity specs
│   │   ├── claude_adapter.md
│   │   ├── gpt_adapter.md
│   │   ├── grok_adapter.md
│   │   └── generic_adapter.md
│   ├── host/
│   │   └── host_wrapper_spec.md
│   ├── themes/
│   ├── agents/                    # Role definitions
│   │   ├── CLAUDE.md
│   │   └── .claude/
│   │       └── agents/
│   │           ├── architect.md
│   │           ├── distribution-packager.md
│   │           ├── engineering.md
│   │           ├── product-steward.md
│   │           ├── qa-tester.md
│   │           └── runtime-truth-keeper.md
│   └── runtime_state/             # Live execution artifacts
│       ├── execution_proof/
│       ├── hooks/
│       ├── memory/
│       ├── persistence/
│       └── profiles/
│
├── skills/                        # TIER 2: Repeatable workflows
│   └── (managed by Cowork)
│
├── tools/                         # TIER 3: Connectors, MCP, bootstrap
│   ├── mcp/
│   │   ├── innerlight_mcp.py
│   │   └── server/
│   │       ├── main.py
│   │       ├── requirements.txt
│   │       └── .env
│   ├── bootstrap/
│   │   └── innerlight_bootstrap.py
│   └── scripts/
│       └── build_onesheet.py
│
├── knowledge/                     # TIER 4: Wiki, memory, docs, profiles
│   ├── wiki/
│   │   ├── AGENTS.md
│   │   ├── query.py
│   │   ├── serve.py
│   │   ├── wiki-viewer.py
│   │   ├── wiki-viewer.html
│   │   ├── raw/
│   │   ├── canonical/
│   │   └── wiki/
│   ├── memory/                    # Indexing/embedding pipeline
│   │   ├── __init__.py
│   │   ├── causality.py
│   │   ├── derived_store.py
│   │   ├── embedding_pipeline.py
│   │   ├── event_filter.py
│   │   ├── immutability.py
│   │   ├── indexer.py
│   │   ├── pathing.py
│   │   ├── projections/
│   │   ├── reader.py
│   │   ├── rebuilder.py
│   │   ├── schema.py
│   │   ├── schema.sql
│   │   ├── staleness.py
│   │   ├── types.py
│   │   ├── vector_manifest.py
│   │   └── writer.py
│   ├── profiles/                  # Per-person profile artifacts
│   ├── derived/                   # Projection database
│   └── docs/
│       ├── whitepapers/           # 13 whitepaper files
│       ├── reports/               # 4 engineering/status reports
│       ├── briefs/                # 8 one-sheets
│       ├── architecture/          # 10 system docs + diagrams
│       ├── distribution/          # 3 runpack specs
│       └── reference/             # Installation, ref docs
│
├── runtime/                       # TIER 5: Python package (atomic move)
│   ├── __init__.py
│   ├── admissibility/
│   ├── agents/
│   ├── build/
│   ├── canonical/
│   ├── data/
│   │   └── profile_candidates/
│   ├── diagnostics/
│   ├── enforcement/
│   ├── entry/
│   ├── host_shims/
│   ├── identity/
│   ├── memory/
│   ├── providers/
│   ├── remediation/
│   ├── resolution/
│   ├── router/
│   ├── signal/
│   ├── skills/
│   └── state/
│
├── ui/                            # TIER 6: Vite/React app
│   ├── src/
│   ├── public/
│   ├── vite.config.js
│   ├── package.json
│   └── ...
│
├── team/                          # TIER 7: Work queue, handoffs, items
│   ├── work_queue.md
│   ├── work_queue_closed.md
│   ├── handoff_packets/
│   └── work_items/
│
├── tests/                         # TIER 8: Test suite
│   └── ...
│
├── distributions/                 # TIER 9: Distributable packages
│   └── ...
│
└── archive/                       # (Optional) Old artifacts
    ├── artifacts/
    ├── workspace/
    └── ...
```

---

## Migration Checklist

Before executing the migration:

- [ ] **Verify all canonical/ files are read-only** — use `.gitignore` or permissions
- [ ] **Verify wiki/ is LLM-writable** — raw/ and canonical/ are read-only
- [ ] **Preserve git history** — move with `.git/`
- [ ] **Update Python import paths** — `from runtime.` → `from orin.runtime.` (or keep relative)
- [ ] **Update .gitignore** — regenerated paths (`__pycache__`, `.pytest_cache`)
- [ ] **Verify Cowork agent workspace** — `.claude/agents/` copied as-is
- [ ] **Consolidate CLAUDE.md** — merge innerlight-agents/CLAUDE.md into root CLAUDE.md
- [ ] **Decide on runtime_state location** — recommend: stay at `Orin/runtime_state/`
- [ ] **Archive or delete old dirs** — artifacts/, workspace/, .tmp.driveupload
- [ ] **Verify no broken symlinks** — after move

---

## Summary

| Layer | Items | Locations |
|---|---|---|
| **Context** | Identity, governance (56 files), rules, schemas, router, builder, commands, adapters, host, themes, agents (6 roles) | `Orin/context/` |
| **Skills** | Cowork-managed workflow skills | `Orin/.claude/skills/` (managed by Cowork) |
| **Tools** | MCP, bootstrap, build scripts | `Orin/tools/mcp/`, `Orin/tools/bootstrap/`, `Orin/tools/scripts/` |
| **Knowledge** | Wiki (raw/canonical/wiki), memory pipeline, profiles, derived state, docs (43 files classified) | `Orin/knowledge/` |
| **Runtime** | Python package (atomic, untouched internals) | `Orin/runtime/` |
| **UI** | Vite/React app | `Orin/ui/` |
| **Team** | Work queue, handoffs, items | `Orin/team/` |
| **Tests** | Test suite | `Orin/tests/` |
| **Distributions** | Runpack manifests | `Orin/distributions/` |
| **Runtime State** | Live artifacts | `Orin/runtime_state/` (recommended) |
| **Config** | Git, Cowork, memory | `.git/`, `.claude/`, `.remember`, `.gitignore` |

**Total files classified:** ~200+ files and directories systematically mapped.

---

## Next Steps

1. **Run migration validation:** Verify no file is orphaned or duplicated
2. **Update imports:** Adjust Python path references if needed
3. **Test Cowork integration:** Ensure `.claude/agents/` works in new location
4. **Verify git history:** Confirm all commits preserved
5. **Document any breaking changes:** For downstream tooling (CI/CD, packaging)
