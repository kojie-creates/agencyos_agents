# HANDOFF: Repo Hygiene and Docker Fix Review

Target reviewer: gemma4-12b (local)
Repo root: C:\Users\felix\Desktop\workspace\agencyos_agents_new
Scope: docker-compose.yml, src\services\, root-level Docker files
Mode: review and fix. Diffs only. No refactors beyond scope.

## Rules

- Do not delete any file until its importers are checked with grep.
- Do not change behavior of working services.
- Keep one canonical location per service. Do not add new duplicates.
- Never write secrets into any file. Read .env keys by name only.
- Report each change as: file, line, before, after, reason.

## Confirmed findings (verified by reading files)

### A. Duplicate and stub files in src\services

Stub files. Each prints a JSON "healthy" line and exits. No real logic:

1. src\services\message_bus_client.py (171 B). Real code is in src\services\message_bus_client\ (MessageBusClient.py, message_bus_client_entry.py).
2. src\services\compliance_validator.py (171 B). Same pattern. Check for a compliance_validator\ directory before removing.
3. src\services\evidence_store.py (160 B). Same pattern. Check for an evidence_store\ directory before removing.

Duplicate entry points:

4. src\services\trace_consumer_entry.py (3.2 KB) and src\services\trace_consumer\trace_consumer_entry.py both exist. Dockerfile.trace_consumer copies src/services/trace_consumer_entry.py to the image root. Decide one canonical copy. Update the COPY line to match.
5. src\services\message_bus_client\message_bus_client_entry.py and the root-copy COPY in src\services\Dockerfile both exist. Confirm which one runs.

Root-level clutter to flag only, do not delete without user approval:

6. nul (0 B). Windows artifact. Likely a bad redirect. Flag for removal.
7. docker_build.log (0 B). Empty log. Flag.
8. .env.bak-crlf, .env.override, .env.staging, .env.cloud. Multiple env variants. Flag. Do not read values.
9. AppData\ folder inside repo root. Flag as suspicious. Do not delete.
10. docker-compose.dev.yml and docker-compose.yml both exist. Confirm which is used by the user.

### B. Docker Compose defects

11. trace_consumer environment sets RABBITMQ_HOST: agencyos-rabbitmq. This is a hostname value, not a DNS name on the compose network. Compose service name is "rabbitmq". Fix: RABBITMQ_HOST: rabbitmq.

12. rabbitmq sets hostname: agencyos-rabbitmq. This does not create a DNS alias. Container DNS resolves service names and container_name. Fix the trace_consumer reference (item 11) only. Keep hostname pin.

13. supabase healthcheck uses ${POSTGRES_DB}. POSTGRES_DB is not set in the supabase environment block. Verify it exists in .env by key name. If missing, add POSTGRES_DB with a default, for example ${POSTGRES_DB:-postgres}.

14. supabase environment sets SUPABASE_URL: http://localhost:5432. Inside a container, localhost is the container itself. Services that need the DB should use host "supabase". Verify which service reads SUPABASE_URL before changing.

15. supabase depends_on rabbitmq. This is not required for Postgres. Optional cleanup. Low risk.

16. intake_gateway_entry.py imports src.auth.authorization_engine_auth.AuthorizationEngineAuth and calls .run() and .close(). Entry name suggests intake gateway, but the class name suggests authorization engine. Verify the class exists and has run and close methods before any change. Do not guess.

17. src\services\Dockerfile sets CMD to runner_service_entry.py. Compose overrides with command on each service. Safe. Comment at top points to C:/Users/felix/Desktop/workspace/agencyos_agents/src/services/Dockerfile. Path is stale. Update comment only.

18. Dockerfile COPY line: COPY . ./src/services/ copies the full src\services context. Then separate COPY lines copy entry files to root. Results in duplicated files inside the image. Not a crash. Note for cleanup.

19. Port map check: intake_gateway 8080:8080, message_bus_ui 80:8080 and 5000:5000, agencyos-ui 8090:80, runner_service 8082:8080, trace_consumer 8083:8080, knowledge_linker 8084:8080, state_service_rpc 8086:8080, authorization_engine 8087:8080, prometheus 9091:9091, grafana 3000:3000. No host-port collision found in the compose file. Verify against running host ports before deploy.

20. dual_model_orchestrator_service and dual_model_orchestrator_consumer use dockerfile paths under src/services with context ".". Confirm those Dockerfiles exist at the stated paths. Dockerfile.dual_model_orchestrator_entry and Dockerfile.dual_model_orchestrator_consumer were confirmed in src\services.

### C. Unknown, must verify with a tool call before stating

- Whether message_bus_ui, agencyos-ui (client\Dockerfile), and prometheus.yml paths exist. Check with list_directory.
- Whether sql\scripts\ exists (supabase mounts ./sql/scripts/). Check with list_directory.
- Whether grafana\datasources and grafana\dashboards exist.
- Container logs. Ask the user to paste `docker compose logs <service>` for each failing service. Do not guess the error text.

## Task order for reviewer

1. Confirm all paths in section C with list_directory. Report exists or missing.
2. Grep for imports of each stub file in section A. Report importers or none.
3. Apply fixes for B items 11, 13 (after .env key check), 17. Show diffs.
4. Ask user for container logs. Do not propose fixes for log errors before reading them.
5. Output: pass or fail per item, with evidence. No summary prose.

## Out of scope

- Rewriting services.
- Changing model config.
- Touching .env values.
- Deleting any file without user approval.
