# WQ-UNI-3430 — Pre-Lifecycle Commit Gate + Codex Brief Fix

Status: Architect design (no code in this document).
Author: architect
Date: 2026-05-18
Drift case count addressed: 6 (latest: commit bfabcaf0, WQ-UNI-3376, 961 LOC pre-lifecycle)

## 1. Problem

Implementation-first drift: code lands in `runtime/**` / `dashboard/**` / `tests/**` before the lifecycle (PS -> Architect -> Engineering) has produced a design and recorded handoff rows for the cited ticket. Six recurring cases documented in `project_handoff_persistence_drift.md`. The most recent (bfabcaf0) shipped 961 LOC from a Codex builder brief that omitted the PS routing step entirely.

Goal: Make implementation-first drift structurally impossible at commit time, with an explicit, audited bypass for emergencies.

## 2. Requirements Traceability

| ID           | Description                                                                                                | Module : Function                                                                                  | Verification                                                       |
|--------------|------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------|
| REQ-3430-001 | Pre-commit hook blocks commits touching gated paths if cited ticket lacks architect+engineering handoffs   | `tools/git-hooks/pre_commit_lifecycle.py:main`                                                     | Integration test: stage `runtime/x.py`, commit `feat(WQ-UNI-X)`; exit != 0 |
| REQ-3430-002 | Hook parses one or more `WQ-UNI-NNNN` ids from commit message; tolerates `feat(...)`, body, footer        | `tools/git-hooks/pre_commit_lifecycle.py:parse_wq_ids`                                             | Unit tests for 8 message variants                                  |
| REQ-3430-003 | Gate triggers only on gated paths; doc/handoff-only commits pass through                                    | `tools/git-hooks/pre_commit_lifecycle.py:is_gated_path` + `classify_staged_paths`                  | Unit tests for path matrix                                         |
| REQ-3430-004 | `run_gate.py pre_commit <wq_id>` returns 0 iff stage in {engineering,qa,truth-keeper} AND both handoff rows exist | `tools/validate/pre_commit_lifecycle.py:check_ticket` (invoked via `run_gate.py`)            | Unit tests parametrized over stage x handoff matrix                |
| REQ-3430-005 | Bypass via `OBEXGATE_BYPASS_LIFECYCLE_GATE=1` writes JSONL audit row and exits 0 with WARNING               | `tools/git-hooks/pre_commit_lifecycle.py:bypass_with_audit`                                        | Integration test: env set; assert exit 0 + audit row appended      |
| REQ-3430-006 | Codex builder brief template enforces PS-routing step 1 + verbatim anti-fabrication quote                   | `context/agents/codex_builder_brief_template.md` (static template)                                  | Template lint: required section headers present                    |
| REQ-3430-007 | Installer wires hook on Windows (PowerShell) and POSIX (bash) without overwriting existing hooks            | `tools/git-hooks/install.ps1` + `tools/git-hooks/install.sh`                                        | Integration test: install into temp repo; `git commit` invokes hook |

Coverage policy: strict 100%. The only acceptable `pragma: no cover` is the `if __name__ == "__main__":` foot of `pre_commit_lifecycle.py` (CLI entrypoint trivially driven by integration tests). Engineering MUST enumerate this in the impl report.

## 3. Architecture

### 3.1 Component layout

```
tools/
  git-hooks/
    pre_commit_lifecycle.py      # Python core — sole truth for gate logic
    install.ps1                   # Windows installer (PowerShell)
    install.sh                    # POSIX installer (bash)
    README.md                     # one-page operator doc (created by engineering)
  validate/
    pre_commit_lifecycle.py       # `run_gate.py pre_commit <wq_id>` mode core
    run_gate.py                   # MODIFIED: add "pre-commit" stage entry
context/
  agents/
    codex_builder_brief_template.md  # NEW template
runtime_state/
  lifecycle_bypass_audit.jsonl    # append-only audit (created on first bypass)
```

### 3.2 Invocation flow

```
git commit
  -> .git/hooks/pre-commit  (shim installed by install.ps1 / install.sh)
       -> python tools/git-hooks/pre_commit_lifecycle.py
            1. read COMMIT_EDITMSG (path from $1 or .git/COMMIT_EDITMSG)
            2. read staged paths via: git diff --cached --name-only
            3. classify paths (gated vs not)
            4. if no gated paths -> exit 0
            5. parse_wq_ids(msg). if none -> exit 0 (non-ticket maintenance)
            6. if OBEXGATE_BYPASS_LIFECYCLE_GATE=1 -> bypass_with_audit; exit 0
            7. for each wq_id: subprocess `python tools/validate/run_gate.py pre-commit <wq_id>`
            8. if any non-zero -> print structured error block; exit 1
            9. else exit 0
```

`run_gate.py pre-commit <wq_id>` delegates to `tools/validate/pre_commit_lifecycle.py:check_ticket(wq_id)` which uses `tools.ticketing.default_client()`.

### 3.3 Gate decision contract (REQ-3430-004)

`check_ticket(wq_id)` returns exit code:

| Code | Meaning                                                                  |
|------|--------------------------------------------------------------------------|
| 0    | PASS: stage in {engineering, qa, truth-keeper, closed} AND architect handoff row exists AND engineering handoff row exists |
| 10   | Ticket not found in Supabase                                              |
| 11   | Stage too early (e.g., open, product_steward, architect)                  |
| 12   | Architect handoff row missing                                             |
| 13   | Engineering handoff row missing                                           |
| 20   | Supabase unreachable / transient — operator may retry (NOT bypass class)  |

Stage acceptance set explicitly INCLUDES `closed` because re-opens or doc-follow-ups may legitimately commit after closure. The gate does NOT enforce status, only stage progression evidence.

Handoff existence check: `client.list_handoffs(wq_id=...)` filtered by `from_role` (architect for one row, engineering for the other). Race condition handling (see §3.7).

### 3.4 Commit message parsing (REQ-3430-002)

Regex: `WQ-UNI-(\d+)` (case-sensitive, anchored anywhere in the full message including body/footer). All matches deduped. Examples:

| Message                                                                | Parsed       |
|------------------------------------------------------------------------|--------------|
| `feat(WQ-UNI-3430): add gate`                                          | `[3430]`     |
| `fix: regression in evf parse\n\nFollow-up to WQ-UNI-3210.`            | `[3210]`     |
| `chore(WQ-UNI-3430, WQ-UNI-3431): batched fix`                         | `[3430,3431]`|
| `Merge branch 'main' into feature/x`                                   | `[]` -> exempt |
| `Revert "feat(WQ-UNI-3376): ..."`                                       | `[3376]` (gate still applies; revert of pre-lifecycle commit must itself be lifecycle-clean OR bypassed) |
| `docs: typo fix`                                                       | `[]` -> exempt only if no gated paths |

Merge commits (parents > 1, detected via `git rev-parse HEAD^2` would-succeed test deferred to a simpler check: presence of `MERGE_MSG` file) are exempt unconditionally to avoid blocking integration.

### 3.5 Path classification (REQ-3430-003)

Gated path prefixes (any one match makes the commit gated):

```
runtime/
dashboard/
tests/
```

Non-gated prefixes (never trigger gate, even if WQ id present):

```
docs/
knowledge/
team/handoffs/
team/notes/
context/        # governance read-only; structural changes have their own review
distributions/manifests/
.claude/
```

Mixed-commit rule: if a commit contains BOTH gated and non-gated files, the gate fires (the gated portion needs lifecycle evidence). Hook does NOT attempt to split commits — that is a developer-side concern.

Any prefix not listed above is treated as non-gated (additive: future code surfaces must be explicitly added to the gated list by architect change).

### 3.6 Bypass mechanism (REQ-3430-005)

Env var: `OBEXGATE_BYPASS_LIFECYCLE_GATE` — when value is exactly `"1"`, the hook:

1. Skips the Supabase check entirely.
2. Appends one JSONL line to `runtime_state/lifecycle_bypass_audit.jsonl`:
   ```json
   {"ts":"2026-05-18T22:14:03Z","user":"<git config user.email>","host":"<hostname>","wq_ids":["3430"],"staged_paths_count":7,"reason_env":"OBEXGATE_BYPASS_LIFECYCLE_GATE=1","commit_msg_subject":"feat(WQ-UNI-3430): add gate"}
   ```
3. Prints a yellow WARNING to stderr citing the audit path.
4. Exits 0.

Audit file is append-only. If write fails (disk full, perms), bypass FAILS CLOSED (exit 1 with explicit message). This is intentional — bypass without audit is unacceptable.

`runtime_state/` is git-ignored; audit is local per developer machine. Centralized aggregation is out of scope for this ticket (future ticket if needed).

### 3.7 Race condition: handoff row insert not yet visible (carried from `feedback_verify_subagent_supabase_writes.md`)

The hook may run within seconds of an architect dispatch that just inserted the engineering handoff row. To avoid false negatives:

- `check_ticket` performs a single re-fetch on the first miss with a 250ms sleep, then accepts the second result as authoritative.
- No retry loop beyond that single re-fetch — operators get a deterministic answer in <1s worst case.
- This matches the existing PS-side pattern and is well-understood.

Failure-class 20 (Supabase unreachable) does NOT auto-bypass. Operator must explicitly set the env var if network is the blocker.

### 3.8 Error output format (REQ-3430-001 + REQ-3430-004)

When the hook blocks, stderr emits a single block with consistent shape:

```
================ OBEXGATE LIFECYCLE GATE — BLOCKED ================
ticket    : WQ-UNI-3376
stage     : architect              (need: engineering | qa | truth-keeper)
handoffs  : architect=missing, engineering=missing
gated_files (3 of 7 staged):
  runtime/continuity/store.py
  runtime/continuity/__init__.py
  tests/runtime/continuity/test_store.py

Required before commit:
  1. record_handoff(from=product_steward, to=architect, ...) for WQ-UNI-3376
  2. Produce architect design doc + record_handoff(from=architect, to=engineering, ...)
  3. Update ticket stage -> engineering

Emergency bypass (audited):
  $env:OBEXGATE_BYPASS_LIFECYCLE_GATE = "1"; git commit ...
  -> writes runtime_state/lifecycle_bypass_audit.jsonl

Doc:  knowledge/docs/design/WQ-UNI-3430_pre_lifecycle_gate.md
====================================================================
```

### 3.9 Codex builder brief template (REQ-3430-006)

File: `context/agents/codex_builder_brief_template.md`. Required sections (in order):

1. **Ticket binding** — placeholder `WQ-UNI-NNNN` + cited stage = `engineering` (briefs never start at implementation without architect handoff).
2. **Lifecycle pre-step (MANDATORY FIRST NUMBERED STEP)** — verbatim:
   > Before any Write/Edit, run `python tools/validate/run_gate.py pre-commit <WQ-UNI-NNNN>`. If it returns non-zero, STOP and report blocked. Do not call Write, Edit, or any code-modifying tool until the gate passes.
3. **Inputs** — list of files to read.
4. **Anti-fabrication quote (verbatim from CLAUDE.md)** — must include:
   > After every Agent return that claims file writes, run `ls` or `Read` against >= 1 claimed file BEFORE trusting the rest of the report.
   And:
   > Every Write/Edit step in a dispatch brief MUST be paired with an immediate Read-back verification step.
5. **Deliverables** — each numbered, each with paired Read-back verification line.
6. **Reporting contract** — first 3 lines + line count of each written file MUST appear in final report.
7. **Stop condition** — explicit, machine-verifiable.

A template-lint script (out of scope here; Engineering may stub it) can later verify required headers.

### 3.10 Installation (REQ-3430-007)

Strategy: write a shim into `.git/hooks/pre-commit` that execs the Python core. Use `core.hooksPath` ONLY if a project-wide installer is later wanted; for this ticket we install per-clone.

**`install.ps1` contract:**
- If `.git/hooks/pre-commit` exists and is not our shim (detected by sentinel comment `# OBEXGATE-LIFECYCLE-HOOK v1`), back up to `pre-commit.bak.<timestamp>` and warn.
- Write shim that calls: `python tools/git-hooks/pre_commit_lifecycle.py "$@"`. Use absolute repo-root resolution via `git rev-parse --show-toplevel`.
- chmod equivalent not needed on Windows; on POSIX (`install.sh`) `chmod +x` is required.
- Idempotent: re-running is a no-op when sentinel matches.

**`install.sh` contract:** mirror behavior with bash-isms; same sentinel.

Both scripts print a final confirmation line: `OBEXGATE lifecycle hook installed at .git/hooks/pre-commit`.

### 3.11 Memory append pattern

After this ticket lands, `project_handoff_persistence_drift.md` MUST be appended with a "Mitigation" section recording: ticket id (WQ-UNI-3430), gate name, bypass env var, audit path, and date. Append is performed by Product Steward at closure, not by the hook itself.

## 4. Test Strategy

### 4.1 Unit tests (target: 100% line + branch on parsing/classification/gate logic)

- `tests/tools/git_hooks/test_parse_wq_ids.py` — 8+ message variants from §3.4 table.
- `tests/tools/git_hooks/test_path_classify.py` — gated/non-gated/mixed matrix.
- `tests/tools/git_hooks/test_bypass.py` — env set/unset, audit write success + failure.
- `tests/tools/validate/test_pre_commit_lifecycle.py` — stage x handoff matrix (5 stages x 4 handoff combos = 20 cases) using a fake `TicketingClient` injected via DI.

### 4.2 Integration tests

- `tests/tools/git_hooks/test_install_and_commit.py` — creates a tmp git repo, runs installer, stages files, attempts commits across scenarios: clean lifecycle PASS, missing handoff BLOCK, bypass with audit PASS, no-ticket commit PASS, mixed paths BLOCK, merge commit EXEMPT.

### 4.3 Coverage waiver enumeration

Single `pragma: no cover` permitted: the `if __name__ == "__main__":` block at the foot of `tools/git-hooks/pre_commit_lifecycle.py`. All other branches MUST be exercised.

## 5. Constraints honored from routing packet

- Windows-first (PowerShell installer first-class).
- Bypass env var name exact: `OBEXGATE_BYPASS_LIFECYCLE_GATE`.
- No-WQ-id commits unaffected (REQ-3430-002 + §3.4).
- Mixed-path commits fire the gate (§3.5).
- Race window handled with single re-fetch (§3.7).
- 100% coverage with explicit waiver call-out (§4.3).
- Architect output is design only — no code, no tests, no installer scripts authored here.

## 6. Excluded scope (carried)

- Implementation of any file listed in §3.1 (Engineering).
- Test authoring (QA, with engineering producing first-pass per coverage policy).
- Modifying lifecycle stages, signal taxonomy, or worktree convention.
- Retroactive backfill of past drift commits.
- Centralized aggregation of bypass audit JSONL across machines.

## 7. Open follow-ups (NOT in this ticket)

- Tooling to lint Codex briefs against the template structure (post-template usage data).
- Optional CI job that scans recent commits for bypass-without-followup-ticket pattern.
- Cross-machine bypass audit aggregator if bypass rate becomes non-trivial.
