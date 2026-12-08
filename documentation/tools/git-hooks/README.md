# AGENCYOS Pre-Lifecycle Commit Gate

Blocks commits touching `runtime/`, `dashboard/`, or `tests/` paths when
the cited `WQ-UNI-NNNN` ticket has not progressed through the lifecycle
to at least the engineering stage with both architect and engineering
handoff rows recorded.

## Install

Windows (PowerShell):

```
powershell -ExecutionPolicy Bypass -File tools/git-hooks/install.ps1
```

POSIX (bash):

```
bash tools/git-hooks/install.sh
```

Both installers are idempotent (sentinel: `# AGENCYOS-LIFECYCLE-HOOK v1`)
and back up any pre-existing `.git/hooks/commit-msg` before writing.

## Behavior

| Situation                                                     | Result                  |
| ------------------------------------------------------------- | ----------------------- |
| Commit touches only non-gated paths (docs/, knowledge/, etc.) | PASS                    |
| Commit message contains no `WQ-UNI-NNNN` id                   | PASS                    |
| Merge commit (`.git/MERGE_MSG` present)                       | PASS (exempt)           |
| Cited ticket has both handoffs and accepted stage             | PASS                    |
| Cited ticket missing architect/engineering handoff            | BLOCK (rc 1)            |
| Cited ticket stage too early (e.g. open / product_steward)    | BLOCK (rc 1)            |
| Supabase unreachable                                          | BLOCK (rc 1, transient) |

## Emergency bypass (audited)

```
$env:OBEXGATE_BYPASS_LIFECYCLE_GATE = "1"; git commit ...
```

Each bypass appends one JSONL row to
`runtime_state/lifecycle_bypass_audit.jsonl`. Bypass without a writable
audit file FAILS CLOSED (exit 1).

## Underlying gate

The hook delegates to:

```
python tools/validate/run_gate.py pre-commit <WQ-UNI-NNNN>
```

Exit codes per design §3.3: `0` pass, `10` not found, `11` stage too
early, `12` architect handoff missing, `13` engineering handoff missing,
`20` Supabase unreachable.

Design: `knowledge/docs/design/WQ-UNI-3430_pre_lifecycle_gate.md`.
