AgencyOS_Agents audit

Verdict: NO-GO for production. Core pieces exist, but the repo doesn't back its "fully operational" claims.

What I did. I read the repo files over the filesystem tools and compiled six key source files in my sandbox. I could not run git, docker or pytest on your machine. Anything about container state, git status or live tests is marked as reported, not verified.

Verified by me
Finding Evidence
message*bus_client_entry.py does not compile await inside the sync callback_handler (~line 191). Fails with SyntaxError: 'await' outside async function.
responder_template.py does not compile Literal Q*<NAME> placeholder in basic_consume.
StateService is not explicitly fail-closed validator defaults to None. If it is unset, validation_report is never assigned. The code raises UnboundLocalError instead of a clean fail-closed error.
Evidence persistence is a placeholder \_persist_evidence_receipt has a TODO. It writes receipts through log_violation(), which is the violations path, not an evidence ledger.
StateService passes an empty attachment list The variable is named placeholder_attachments.
Credential fallbacks remain trace_consumer.py falls back to isig_admin. setup_rabbitmq.py falls back to a hardcoded testing123.
Real secrets sit in docker-compose.yml defaults RabbitMQ admin password, Postgres password and a Supabase service-role key. Same RabbitMQ/scoped passwords are also in root .md reports. Only two rotation docs are gitignored.
Healthchecks are fake Runner, trace consumer and intake gateway healthchecks just print('... health OK'). They always pass.
Compose has host and ordering bugs rabbitmq, intake_gateway and the topology job default RABBITMQ_HOST to localhost, which is wrong inside a container. Nothing waits for topology setup to finish. There are no restart policies.
The Dockerfile is not production-grade It never runs pip install -r requirements.txt. It installs a hand-picked subset (no pydantic, no pyyaml). It runs as root. It uses Python 3.11 while local tests ran on 3.14.
CMD path mismatch Dockerfile CMD uses src/services/runner_service_entry.py, Compose uses runner_service/runner_service_entry.py. Both files exist.
.gitignore hides real code It ignores src/protocols\*, database, db, sql, logs and agencyos. That removes the state-protocol code, migrations and WQ191 tests from version control.
Duplicate and stale modules IntakeGateService.py and IntakeGatewayService.py both exist. There are two runner entry files. services/health/ is empty. docker-compose.new.yml, .backup.20261208 and Dockerfile_bak.md are left over.
README is stale It lists service files at paths that no longer exist.
Unit tests pass only against mocks test_output.txt shows 23 passed in 0.17s. It has no timestamp, and I did not see a test that touches a real broker or database.
WQ191 is failing The repo's own report (12-08) shows 4 failed, 1 passed, 1 xfail. This covers clock rollback and chain verification.
Reported by others, not verified by me
A prior independent review in docs/reports/GPT6LUNA_INDEPENDENT_REVIEW_12102026_1250PM.md reports:
3 syntax errors during pytest collection.
4 intake-gateway tests failing on a wrong patch path.
A syntax error in scripts/deploy-agencyos-system.sh.
No running containers.
A git working tree with thousands of modified paths.
Re-run these yourself before relying on them.
INDEPENDENT_VALIDATION_REPORT_20261210T013500Z.md scores the system 4.45/5 and says "proceed with confidence." It contradicts the evidence above. It also cites an invented RetryConnectParameters pika API. Discard it.
DEPLOYMENT_REPORT_20261210T005018Z.md and AGENCYOS_SYSTEM_DEPLOYMENT_REPORT.md claim "FULLY OPERATIONAL". They rest on the fake healthchecks.
Core risks
No proven transactional path. Validation, evidence write, state write and audit trail are not shown to share one ACID boundary.
Trace consumer durability is unproven. It may not persist before it acks.
Topology drift. Queue and routing-key naming differs across setup_rabbitmq.py, routing_config.py and the services.
Vhost inconsistency. .env and .env.override use /agencyos. Compose uses agencyos. Those are different RabbitMQ vhosts.
Secret exposure. Treat every password in the compose defaults and the root reports as compromised. That includes the "rotated" ones.
Path to production

Phase 0: baseline (do first)

Rotate everything again: RabbitMQ, Postgres and the Supabase service-role key.
Remove all secret defaults from compose and code.
Scrub the passwords from the root .md files.
Fix .gitignore so protocols and migrations are tracked.
Commit a clean release candidate and prove a fresh clone builds.

Phase 1: make it compile and test

Fix both syntax errors and the deploy script.
Fix the intake-gateway test patch paths.
Pick one intake module and delete the duplicate.
Quarantine or fix tests/pre-exist/.
Add CI for compile, pytest and a Docker build.
Fix the Dockerfile: install requirements, pin versions, run as non-root, use one Python version.

Phase 2: prove the core path

Require the validator and evidence store at construction. Fail closed explicitly.
Build a real evidence ledger write.
Add integration tests against a real broker and Postgres (ephemeral containers).
The target is one message in, one durable state change, one evidence row and one trace.
Add tests for rollback, retry, DLQ and duplicate delivery.
Generate topology from one source and assert it matches what the services declare.

Phase 3: harden ops

Replace the fake healthchecks with real ones.
Add restart:, startup ordering and a topology-done gate.
Use per-service RabbitMQ permissions instead of full .\* on the vhost.
Close port 15672 and the other broker ports.
Add structured logs, queue-depth metrics and a runbook.
Run a staging soak, a failure-injection pass and a backup/restore test.

Housekeeping

Archive the roughly 25 root status reports into docs/archive/.
Keep one STATUS.md backed by command output, not narrative.
