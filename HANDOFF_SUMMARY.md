# HANDOFF SUMMARY: AgencyOS Docker Stack Recovery

Repo: C:\Users\felix\Desktop\workspace\agencyos_agents_new
Date: 2026-12-26
Status source: user reports all containers running. Not independently verified by the author.

## 1. Docker status (paste output before handoff)

Run from repo root and paste here:

```
docker compose ps
```

Status at time of writing (`docker compose ps`, 2026-12-26, user-pasted):

| Service | State | Notes |
|---|---|---|
| rabbitmq | Up, healthy | Ports 5672, 15672 |
| supabase (local) | Up, healthy | Not the cloud project. See section 2. |
| authorization_engine | Up, healthy | Serves /health on host 8087 |
| dual_model_orchestrator_service | Up, healthy | Not in this recovery scope |
| dual_model_orchestrator_consumer | Up, healthy | Not in this recovery scope |
| intake_gateway | Up, no healthcheck | Host 8080 mapped, but no HTTP listener. Connected to RabbitMQ and idle. |
| knowledge_linker | Up, no healthcheck | Flask /health on host 8084 |
| message_bus_client | Up, no healthcheck | No host port |
| runner_service | Up, no healthcheck | Host 8082. Confirm consume loop in logs. |
| state_service_rpc | Up, no healthcheck | Host 8086. /rpc is a placeholder. |
| trace_consumer | Up, no healthcheck | Host 8083. Confirm which entry file is running (section 5, item 8). |
| grafana, prometheus | Up | Ports 3000, 9091 |
| agencyos-ui, message_bus_ui | Up | Ports 8090, 5000, 80 |

"Up" without "(healthy)" means the process is running and no healthcheck is defined. It does not mean the service is verified working. Only the rabbitmq, supabase, authorization_engine, and dual_model services report health.

## 2. What was found

**Duplicate and divergent files under src\services\**
- Root-level stubs (`compliance_validator.py`, `evidence_store.py`, `message_bus_client.py`) printed a "healthy" JSON line and nothing else. Real code lives in the matching folders.
- Entry points existed twice: root-level (used by the images) and in service folders (fuller or aspirational, not used by the images).
- Subfolder `trace_consumer\trace_consumer_entry.py` likely overwrites the root copy during the Dockerfile.trace_consumer build. Not confirmed in a built image.
- Subfolder `runner_service\` orchestrator and `RunnerEntry.py` call methods that did not exist in `RunnerService`. Never wired into any image.

**Compose and Dockerfile defects**
- `trace_consumer` used `RABBITMQ_HOST: agencyos-rabbitmq`, which does not resolve on the compose network.
- `src\services\Dockerfile` built only `src\services\`, so `src.auth` and `src.core` were missing from images.
- `intake_gateway` had no `RABBITMQ_HOST`, so it fell back to `localhost`.

**Local supabase container init failure**
- `sql\scripts\010_rls_tenant_policies.sql` used `id::tenant_id`, a type that does not exist. Init aborted, the container exited, and dependent services never started.

**Cloud vs local databases**
- Two separate Postgres instances exist: the local `agencyos-supabase_v2` container and the Supabase cloud project.
- The cloud project is the real database. The init scripts in `sql\scripts\` and `supabase-*.sql` must not be run against cloud.
- Cloud tables match the migration folders under `database\`, not the Docker init scripts.

**Service-level failures**
- `runner_service_entry.py`: empty `finally:` block (IndentationError), then `consume_messages` missing on `RunnerService`.
- `src\auth\authorization_engine_auth.py` imported a class that did not exist in `authorization_engine_entry.py`.
- `authorization_engine_entry.py` had no `__main__` guard, so the container exited after loading the file.
- `authorization_engine_entry.py` used `PolicyEngine` without importing it.
- `intake_gateway\IntakeGatewayService.py` passed an undefined `token_engine`.
- `intake_gateway\intake_gateway_entry.py` referenced `gateway` in `finally` before assignment.
- `src\auth\emergency_revoke_service.py` imported modules that do not exist (`src.db`, `src.data.models`, `src.core.audit_events`).
- `src\services\__init__.py` imported stub modules and `authorization_engine_entry`, breaking any import from `src.services`.

## 3. What was changed

| File | Change |
|---|---|
| `sql\scripts\010_rls_tenant_policies.sql` | Replaced `id::tenant_id` casts with `tenant_id = ...::INTEGER` in two policies. |
| `src\services\runner_service_entry.py` | Empty `finally:` now contains `pass`. |
| `src\services\compliance_engine\runner_service.py` | `__init__` no longer creates a mock connection. Added real pika `consume_messages()`, `_open_rabbit()`, `_on_message()` (ack or nack without requeue), and `inject_validator/evidence/state/knowledge_linker`. Mock classes kept in file. |
| `src\services\Dockerfile` | Build context is repo root. Copies `src\services\`, `src\auth\`, `src\core\` explicitly. Intake entry now copied from `intake_gateway\`. |
| `src\services\Dockerfile.trace_consumer` | Added `src\auth\` and `src\core\` copies. |
| `docker-compose.yml` | Five services (`message_bus_client`, `runner_service`, `knowledge_linker`, `intake_gateway`, `state_service_rpc`) use `context: .` and `dockerfile: src/services/Dockerfile`. `intake_gateway` sets `RABBITMQ_HOST: rabbitmq`, `RABBITMQ_PORT: 5672`. |
| `src\auth\emergency_revoke_service.py` | Moved from `src\services\auth\`. Rewritten to use `SupabaseDatabaseGateway` and write to `token_logs`. Does NOT change token state (no tokens table exists). |
| `src\services\authorization_engine_entry.py` | Demo wrapped in `run_stack()` (errors logged, not fatal). Added `serve_health()` on 8080 and a `__main__` guard. Imports `PolicyEngine`. Rule codes changed to valid format (`AUTH-POLICY-0001`, `AUTH-CUSTOMER-0002`). |
| `src\services\intake_gateway\IntakeGatewayService.py` | `TwoLedgerEvidenceStore()` with no argument (was undefined `token_engine`). |
| `src\services\intake_gateway\intake_gateway_entry.py` | `gateway = None` before `try`; `finally` guards disconnect. Idle loop reconnects only when connection is down (was leaking a connection every second). |
| `src\services\__init__.py` | User-edited: removed imports of stub modules and `authorization_engine`. Intake import kept in try/except. |
| `HANDOFF_gemma4_review.md` | Earlier handoff for review (not updated by these changes). |

**Removed or moved**
- `src\services\auth\emergency_revoke_service.py` moved to `src\auth\`.
- `src\services\auth\` folder still exists and must be removed manually: `rmdir "...\src\services\auth"`.

## 4. Verified vs not verified

**Verified by reading files:** the defects listed above, the current contents of changed files, and the Dockerfile COPY order.

**Verified by user running Docker:**
- Supabase local container starts after the RLS fix.
- Authorization engine starts, serves `/health` on 8080, and the auth demo completes (token, read allow, write require_approval).
- Intake gateway connects to `rabbitmq:5672`, vhost `agencyos`.
- Runner stops at consume (before the real consumer change) in the last run the user reported. Confirm after rebuild.
- User reports all containers running.

**Not verified:**
- Test suite (`pytest`) has not been run since the runner, policy, and intake changes.
- Real `ComplianceValidator`, `StateService`, and `KnowledgeLinker` APIs. The runner's `validate()` and `process()` calls are guarded by `hasattr` and default to a mock.
- Whether the subfolder `trace_consumer_entry.py` overwrites the root copy (hardcoded `192.168.68.106` default if it does).
- `TwoLedgerEvidenceStore()` with no argument; the constructor was not fully read.
- `.env` values (not read).

## 5. Open items (priority order)

1. **Run tests.** `pytest` from repo root. Expect failures in `tests\test_pdp.py` and possibly runner tests (constructor no longer creates a mock connection).
2. **Real validator.** The root `runner_service_entry.py` never injects a validator. Every message passes the mock. Wire in a real `ComplianceValidator` and check its API.
3. **Two policy engines.** `src\policy_engine\pdp.py` (used only by `tests\test_pdp.py`) and `src\auth\policy_decision_point.py` (used by the authorization engine). Retire one. `legacy_pdp_stub.py` has no importers. `src\auth\` `PolicyEngine._persist` calls `db_gateway.execute`, which `SupabaseDatabaseGateway` does not have. Rule persistence is silently broken.
4. **Merge root and folder entry points.** Root entries still used by runner, trace, knowledge_linker, state_service_rpc, message_bus_client. Folder versions are canonical per instruction, but not yet merged. Health endpoints exist only in root files.
5. **Intake gateway has no HTTP endpoint.** Compose maps 8080, but the service only reads stdin. It is connected to RabbitMQ and idle.
6. **Tokens table.** No tokens table exists. Emergency revoke only logs. Decide on schema before real revocation.
7. **Security items (not fixed):**
   - `sql\scripts\000_setup_tenant_isolation.sql` creates `tenant_isolation_admin` as `LOGIN SUPERUSER` with no password. Init uses `trust` auth.
   - `000` contains a bcrypt hash for seeded users in git. Rotate.
   - `000` grants public `SELECT` on all tables, and `evidence_items` has `USING (true)`. This exposes data.
   - `000` runs `DROP TABLE IF EXISTS public.users CASCADE`. Destructive on a populated database.
   - `000` casts `CURRENT_SETTING('agencyos.tenant_id')` (set to `'1'`) to UUID in `system_actors` policies. Will fail at query time.
   - `010` calls `CURRENT_SETTING` without `missing_ok`. Sessions that never set those values will error.
8. **Trace consumer.** Confirm the overwrite (`docker compose run --rm --entrypoint sh trace_consumer -c "grep -c Flask trace_consumer_entry.py"`). Remove the hardcoded LAN IP default.
9. **Cleanup.** Remove empty `src\services\auth\`. Remove root stubs after the merge. Delete `nul`, empty logs, and `AppData\` in repo root after review.
10. **Cloud database.** Confirm which Supabase project the services use (`SUPABASE_URL` in `.env`). Do not run init SQL against it.

## 6. Commands for the next agent

```
docker compose build
docker compose up -d
docker compose ps
docker compose logs <service> --tail 30
pytest
```
