# WQ-UNI-3205 — Config Validation Schema (Architect Design)

**Date:** 2026-05-08
**Author:** architect
**Lane:** §4.5 Lane A (new code module — additive consolidation)
**Coverage target:** 100% per `feedback_coverage_policy.md`

---

## 1. Audit of Existing State (load-bearing)

Two pre-existing config layers were discovered and MUST be reconciled, not duplicated:

### 1a. `runtime/config/` (WQ-354 / WQ-366)
- `runtime/config/schema.py` — `EnvField` dataclass + `FIELD_DEFINITIONS` tuple
- `runtime/config/validator.py` — `validate_config()` / `load_config()`; raises `ConfigurationError`
- `runtime/config/test_data_guard.py` — prod-tier test-data block
- Coverage: **runtime engine only** (`INNERLIGHT_*`, deployment mode, env tier)
- Style: hand-rolled dataclasses, no pydantic dependency

### 1b. `tools/config_schema.py`
- pydantic-settings `BaseSettings` subclass `Settings`
- CLI entrypoint: `python -m tools.config_schema [--example|--env-file PATH]`
- Coverage: Supabase, LLM providers, ORIN secrets, R2, EVF upload, mTLS, Stripe, DATABASE_URL
- `validate(env_path, exit_on_error=True)` — exits with code 1 on failure, prints PASS/FAIL
- Field validators: https URL, host enum, Stripe prefix checks, min_length on secrets

### 1c. Callsite reality
- `runtime/` has 45+ `os.getenv` / `os.environ` reads across 30+ files
- Dashboard reads `import.meta.env` in 2 files (`i18n.ts`, `pages/Docs.tsx`)
- No `dashboard/.env*` exists — Vite vars currently undeclared

**Implication:** WQ-UNI-3205 is **consolidation + dashboard coverage extension**, NOT greenfield.

---

## 2. Target Architecture

### 2a. Module location: `runtime/config/` (extend existing)

Promote `tools/config_schema.py` Settings into the existing `runtime/config/` package as `runtime/config/env_settings.py`. Rationale:
- `runtime/` is engine source-of-truth per CLAUDE.md authority rules
- `runtime/config/` already exposes `__all__` — additive symbol expansion is non-breaking
- `tools/config_schema.py` becomes a thin CLI shim that imports from runtime
- Keeps WQ-354 dataclass schema intact (still used by INNERLIGHT_* runtime startup)

### 2b. Final layout

```
runtime/config/
  __init__.py            # re-exports both legacy + new symbols
  schema.py              # WQ-354 dataclass (unchanged)
  validator.py           # WQ-354 validator (unchanged)
  test_data_guard.py     # WQ-366 (unchanged)
  env_settings.py        # NEW — pydantic Settings (migrated from tools/)
  drift.py               # NEW — drift primitive (stub)
  cli.py                 # NEW — pre-deploy CLI entrypoint
  tests/
    test_env_settings.py
    test_drift.py
    test_cli.py
tools/config_schema.py    # SHRINKS to thin shim: from runtime.config.cli import main
```

### 2c. Schema groups (env_settings.py)

Single `OrinSettings(BaseSettings)` class with sectioned fields, mirroring `.env.example` order:
- Supabase, Notion (legacy optional), LLM providers, Runtime engine secrets,
  Dashboard API bearer, R2 + jurisdiction, PDF backend, EVF upload runtime,
  Service-trust HMAC + mTLS, Stripe, Database URL.

Plus a nested `DashboardSettings(BaseSettings)` class for `VITE_*` vars (declared in Python so the same schema gates CD; dashboard runtime still reads `import.meta.env`). Initial coverage:
- `VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY`, `VITE_API_BASE_URL`
- (engineering audits `dashboard/src` and adds discovered vars)

Field validators preserved verbatim from `tools/config_schema.py` plus:
- New `model_validator(mode="after")` cross-field rule: if `pdf_backend == "pdfshift"` then `pdfshift_api_key` must be set.

### 2d. Sources / load order (pydantic-settings default)
1. Init args (tests)
2. OS env (production CD)
3. `.env` file (dev)
4. Defaults

Secrets-manager hook = future extension via `customise_sources`; **out of scope this ticket** — leave a `# WQ-UNI-XXXX` comment marker only.

### 2e. CLI entrypoint (`runtime/config/cli.py`)

```
python -m runtime.config.cli validate [--env-file PATH] [--strict]
python -m runtime.config.cli validate-example
python -m runtime.config.cli diff --live --against .env.example
```

**Exit code contract (load-bearing for MOCK-JW-001 CD pipeline):**
- `0` — schema valid
- `1` — validation error (missing required, type/format failure)
- `2` — env file not found
- `3` — drift detected (only when `--strict` set on `diff`)

stdout: machine-readable JSON when `--json` flag. stderr: human-readable PASS/FAIL.

`tools/config_schema.py` is rewritten to a 3-line shim:
```python
from runtime.config.cli import main
if __name__ == "__main__": main()
```

### 2f. Drift primitive (`runtime/config/drift.py`)

**Stub-only this ticket** — no scheduler, no agent loop.

Public surface:
```
@dataclass(frozen=True)
class DriftReport:
    missing_in_live: tuple[str, ...]      # declared in schema, absent at runtime
    extra_in_live: tuple[str, ...]        # set at runtime, not declared
    value_changed: tuple[str, ...]        # changed since last snapshot (names only — never values)
    snapshot_at: str                      # ISO8601 UTC

def compute_drift(
    declared: type[BaseSettings],
    live_env: Mapping[str, str],
    prior_snapshot: Mapping[str, str] | None = None,
) -> DriftReport: ...

def emit_drift_event(report: DriftReport, *, sink) -> None:
    """Emit DriftReport to ImmutableEventLog via sink callable.
    Sink is injected — drift.py does NOT import the event log directly
    (preserves test isolation; matches `feedback_verify_coupled_systems_together`)."""
```

Constraint: **never log values, only key names.** Secret hygiene.

### 2g. Migration plan (phased)

This ticket lands the schema + CLI + drift stub. **Callsite migration of the 45 `os.getenv` sites is OUT OF SCOPE** — would balloon to a Lane B ticket. Architect will open follow-up `WQ-UNI-3206` for staged callsite migration. This ticket ships:
1. New module + CLI
2. `tools/config_schema.py` shim (back-compat for any caller using old path)
3. README note in `runtime/config/__init__.py` docstring documenting the new pattern

---

## 3. Test Strategy

### 3a. Unit (`runtime/config/tests/`)
- `test_env_settings.py`: each required field rejects missing; each validator rejects malformed input; cross-field PDF backend rule fires; defaults applied; alias mapping works
- `test_drift.py`: missing/extra/changed detection; snapshot-equality short-circuit; sink invocation; **value-leak negative test** (assert no values appear in `DriftReport.__repr__`)
- `test_cli.py`: each exit code; `--json` shape; `--env-file` override; `validate-example` against checked-in `.env.example`

### 3b. Integration
- `tests/integration/test_config_validation_cd_hook.py` — invoke CLI as subprocess against fixture .env files (valid + 4 invalid variants); assert exit codes verbatim

### 3c. CI gate
- New job `config-schema-gate` in `.github/workflows/`: runs `python -m runtime.config.cli validate-example` on every PR. Failure blocks merge. (Engineering wires this.)

### 3d. Coverage target
- 100% line + branch on `runtime/config/env_settings.py`, `drift.py`, `cli.py`
- Quote `coverage report` line verbatim in implementation evidence block

---

## 4. Constraints for Engineering

1. **Do not modify** `runtime/config/schema.py`, `validator.py`, `test_data_guard.py` — those are WQ-354/366 surface and out of scope.
2. **Do not migrate** existing `os.getenv` callsites — open WQ-UNI-3206 instead.
3. `tools/config_schema.py` MUST become a shim (≤5 lines body) — no logic duplication.
4. Drift module MUST NOT import `runtime/audit/` or `runtime/witness/` — sink is injected.
5. Drift module MUST NOT log env values — only key names.
6. CLI exit codes are a contract — changing them breaks MOCK-JW-001 CD pipeline.
7. Dashboard `VITE_*` schema is Python-side only this ticket — no TypeScript codegen.
8. Coverage 100% strict per `feedback_coverage_policy.md`. No waivers expected.
9. Evidence block MUST include: pytest summary line, coverage report line, CLI exit-code demo (4 codes × 1 line each).

---

## 5. Acceptance Criteria

- [ ] `runtime/config/env_settings.py` exists; `OrinSettings` and `DashboardSettings` classes load `.env.example` without error
- [ ] `runtime/config/drift.py` exposes `DriftReport`, `compute_drift`, `emit_drift_event`; never logs values
- [ ] `runtime/config/cli.py` exposes `main()` and supports `validate`, `validate-example`, `diff` subcommands with documented exit codes
- [ ] `tools/config_schema.py` is a 3-5 line shim re-exporting `runtime.config.cli.main`
- [ ] Tests under `runtime/config/tests/` reach 100% coverage on the three new modules
- [ ] CI workflow `config-schema-gate` added and green
- [ ] `runtime/config/__init__.py` `__all__` extended with the new public symbols
- [ ] Implementation report includes verbatim pytest + coverage summary lines

---

## 6. Out of Scope (explicit)

- Migrating 45 `os.getenv` callsites (→ WQ-UNI-3206)
- Secrets-manager source hook (→ future)
- TypeScript dashboard schema codegen (→ future)
- ImmutableEventLog wiring beyond the injected sink (→ MOCK-JW-010)
- Drift scheduler / cron (→ MOCK-JW-010)
