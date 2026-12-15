# AgencyOS Review & Remediation Plan — REVISED v2

**Workspace:** `C:\Users\felix\Desktop\workspace\agencyos_agents`
**Basis:** Strata review + peer review (Claude Sonnet 5.5 / GPT6 Luna, 2026-12-11).
**Status:** Revised, awaiting USER ("Kojie") approval before any execution.

---

## Reviewer verdicts

- **Claude:** approved with changes — missing deployment layer and git baseline; sequencing wrong (secrets belong in Phase 0); #5 mock fallback is fail-open (delete try/except); #3 sys.path workaround hides the problem (move modules into the package); #12 "audit every bare except" is unbounded (use lint rule + allowlist); #14 needs delete-and-recreate migration on disposable broker; Phase 5 must come after tests; effort optimistic (missing CI, clean-checkout build, integration tests, real healthchecks).
- **GPT6 Luna:** not approved as written — requires baseline reconciliation (2,917 modified / 18 deleted / 89 untracked paths), secrets treated as an incident (rotate via owner/secret manager, not via the flawed scripts), Phase 2 narrowed, topology changes tested on disposable RabbitMQ, acceptance criteria hardened, contract consolidation mapped before deletion.

Both agree: **no implementation begins until the target tree and credential-handling approach are agreed.**

---

## Merged sequence (per Claude's merged proposal, hardened with Luna's gates)

### Phase 0 — Baseline & Secrets Incident (NEW)

- Record branch, `git status`, target commit; re-verify every finding against the current tree (line references may be stale).
- Fix `.gitignore` so `src/protocols*`, `database`, `db`, `sql`, `logs` are tracked.
- Commit a clean release candidate; prove a fresh clone builds.
- **Secrets incident:** rotate/revoke every exposed credential through the credential owner or secret manager — NOT via `setup_credential_rotation.py` or `update_credentials.py` (both print/write secrets and are themselves buggy). Scrub plaintext secrets from `docker-compose.yml`, `.env`/`.env.override`, and root `.md` reports. Never put secrets in logs.
- **Gate 0:** intended release diff established; all runtime files included.

### Phase 1 — Syntax/Import Blockers + CI

Original blockers (#1-#6) plus verified extras:
- `message_bus_client_entry.py`: `await` inside sync callback.
- `responder_template.py`: literal `Q_<NAME>` placeholder.
- `src/tools/PatternValidator.py` line 1: escaped quotes (`\"\"\"`) syntax error — makes #30/#31 moot until fixed.
- `main.py` #5: delete the try/except entirely (mock fallback = fail-open in production entry point).
- Ticketing client #3: move modules into the package proper, not sys.path workaround — verify actual package layout first.
- Deploy script `bash -n` failure (reported, unverified).
- **CI:** compile sweep, pytest collection, Docker build.
- **Gate 1:** syntax/import/build checks pass; tests collect; relevant unit tests pass.

### Phase 2 — Fail-Closed Governance (NARROWED)

- ComplianceValidator: rule errors → violations (fail-closed); catch ValueError around timestamp parsing.
- Add StateService fix: `validator=None` leaves `validation_report` unbound → explicit fail-closed error (UnboundLocalError currently).
- Add EvidenceStore fix: receipts written through wrong table (`log_violation()`) — TODO to correct.
- Handler fixes scoped to compliance/state/message paths only: define which exceptions may be safely handled; ensure observability without converting every error into a policy violation.
- Enforce with lint rule (flake8 E722/BLE001) + explicit allowlist — replaces unbounded "audit every bare except".
- Fail-closed tests + integration test against ephemeral broker and Postgres.
- Confirm `runner_service.py`/`MessageBusClient.py` paths against current tree before editing (Luna flagged possibly-stale paths).
- **Gate 2:** fail-closed tests cover validator, gateway, state transaction, evidence-store failures.

### Phase 3 — Broker Plumbing + Topology Alignment

- `setup_rabbitmq.py`: fix `os.getenv("isig_admin")` env-name bug; add dead-letter args; bind DLQ queues with matching routing keys.
- **Topology migration:** existing queues reject changed arguments — delete-and-recreate in staging on a **disposable RabbitMQ vhost** first. Do not imply rerunning setup safely updates existing queues.
- **Vhost alignment:** `.env`/`.env.override` use `/agencyos`; compose uses `agencyos` — unify to one canonical vhost.
- `setup_credential_rotation.py` `=`→`+=` fix and `.format` KeyError fix (script still not used for rotation until reviewed).
- `sync_to_vault.py` `parents[2]`; `update_credentials.py` per-service passwords (line-scoped, not global replace).
- db_gateway Mock: add `message_uuid`; stabilize UUID.
- **Gate 4:** topology/migration tests pass in disposable staging; message flow, DLQ, idempotency, recovery demonstrated.

### Phase 4 — Docker/Compose Hardening

- Secret defaults in compose (RabbitMQ, Postgres, Supabase service-role key) → env/secret loader.
- Fake `print()` healthchecks → real healthchecks.
- `RABBITMQ_HOST=localhost` defaults → explicit config.
- Add restart policies + topology gate.
- Dockerfile: include `requirements.txt`, drop root user, fix CMD path mismatch.
- **Gate 3:** no secret values remain in active source/config/logs.

### Phase 5 — Contract Consolidation (BACKED BY TESTS, MAPPED FIRST)

- Map imports/callers before deleting duplicates (potentially breaking API migration).
- Canonical definitions in `src/contracts/`: AgencyOSMessageEnvelope (uuid4/default_factory, `created_at` via `datetime.now(timezone.utc).isoformat()` — not `"NOW()"`); ValidationReport/ProofAttachment/ProofReceipt (frozen); EnvelopeSchemaValidator/V1/ValidationError; ComplianceValidationError (one base: AgencyOSCoreError).
- Confirm the envelope_validator forward-reference failure actually occurs before reordering classes (Luna).
- Remove redundant `DatabaseGateway.fetch_rules` declaration.
- Migrate with compatibility tests, not immediate deletion.

### Phase 6 — Test Rewiring + Soak

- `transaction_tester.py`: wire to real db_gateway; ACID integration against a real disposable database proving commit/rollback (mocked suite passing in 0.17s is not evidence of atomicity).
- `connectivity_tester.py`: move `import json` to top level.
- PatternValidator: `len(...) < 3`; real DFS cycle detection — only if a caller depends on it; keep separate from production-blocking fixes.
- Staging soak + failure injection.

### Last — Documentation Consolidation

- Collapse status docs into one `STATUS.md` backed by command output.
- **Gate 5:** independent review of release candidate; deployment/rollback evidence.

---

## Approval gates summary

| Gate | Condition |
|-------|-----------|
| 0 | Release diff established; runtime files tracked; secrets rotated via owner/secret manager |
| 1 | Compile/import/build pass; tests collect; unit tests pass |
| 2 | Fail-closed tests cover validator, gateway, state, evidence-store |
| 3 | No secrets in active source/config/logs |
| 4 | Disposable-staging topology/migration tests pass; DLQ, idempotency, recovery demonstrated |
| 5 | Independent review + deployment/rollback evidence |

## Known fine code (do not touch)

`src/utils.py`, `src/patterns/__init__.py`, `check_supabase_tables.py`.

---

**Execution status:** HOLDING. No task execution until USER ("Kojie") approves this revised plan and agrees on target tree + credential-handling approach.