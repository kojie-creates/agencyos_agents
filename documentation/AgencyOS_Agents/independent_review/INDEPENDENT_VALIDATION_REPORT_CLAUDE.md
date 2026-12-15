# Independent Validation Report: Scoped Users Migration

**Reviewer:** Claude Sonnet 5.5 (Anthropic), standing in for Omni (Liquid AI)
**Date:** 2026-12-08
**Verdict:** NOT RECOMMENDED

## Method and limits
- Read the packet, service code, setup and deploy scripts, ADR-017, compose file.
- Ran compile/import tests on copies, pika 1.5.0 (version in your venv) and 1.5.1.
- Did not connect to your broker. Users, permissions, queues, bindings are unverified.
- Did not read `.env`.

## Blockers (tested)
1. `MessageBusClient.py`, `intake_gate.py`, `topology_health_check.py` fail on import. They import `AsyncIOConnection`; pika has `AsyncioConnection`. The fallback module does not exist.
2. `trace_consumer.py` fails on import (`pika.adapters.asyncio_channel` does not exist).
3. `message_bus_client_entry.py` imports nonexistent `AsyncConnection`. A broad `except` only prints the error.
4. `AsyncioConnection` has no `connect()` method, so renaming the import will not fix it.
5. `intake_gate.py` passes `username`/`password` to `ConnectionParameters`: TypeError.
6. Routing: intake default key `intake_gateway.default` matches no binding in `setup_rabbitmq.py`. `compliance.audit` (packet) differs from bound `compliance.audits`.
7. `deploy-scoped-users.sh` fails `bash -n` (line 218).

`py_compile` checks syntax only. It cannot catch 1 to 5.

## Blockers (code reading)
8. `runner_service.py` still uses `BlockingConnection`. `connect()` never stores the connection, so `_create_channel()` cannot get one.
9. Runner injects `state_service=None`. Failures are returned, not raised, so messages get ACKed and lost.
10. Trace consumer does not await `_process_trace_event`, then ACKs. Nothing is stored.
11. `check_queue_depth()` calls `queue_purge`, which deletes messages.
12. Health check calls the HTTP API on the AMQP port.

## Security
- Admin password is plaintext in `EXCHANGE_BINDINGS_APPLIED.md`, `docker-compose.yml`, `message_bus_client_entry.py`, `runner_service.py`. Rotate it.
- The packet lists per-user "password hashes"; two pairs are identical. Check for shared or exposed passwords and rotate.
- `deploy-scoped-users.sh` logs the full password.
- ADR-017 records `.* .* .*` permissions for all four users. That is not least privilege.
- None of the services call `get_scoped_credentials()` (only `setup_rabbitmq.py` has it).
- Fallback happens on missing variables, not on auth failure. Compose and entry points default to `isig_admin`. Health check ignores `RABBITMQ_USER`.
- Deploy scripts only change passwords. No user creation, permissions, or deletion, so rollback is not documented there.

## Evidence conflicts
- TTL: report shows empty arguments `[]`. `setup_rabbitmq.py` sets no TTL. Marked complete anyway.
- 3600000 ms is 60 minutes, not 50.
- Vhost: docs say `agencyos`; setup hardcodes `/`; shell script uses `ISIG_AgentGateway_v4`.
- DLQs: intake dead-letters to `<queue>.dlq`, which setup never declares.
- ADR-016 is still "Proposed". ADR-017 says DevOps sign-off pending.
- `APPROVAL_CONSOLIDATION.md` says DevOps both approved and pending.

## Conditions before re-review
1. Rotate exposed credentials; remove literals.
2. Fix connection code; add a live-broker publish/consume test per service.
3. Fix ACK-on-failure and remove the purge.
4. Align routing keys, vhost, TTL, DLQs; capture queue arguments as proof.
5. Narrow user permissions; make each service use its own user.
6. Withdraw "complete" statuses and re-issue DevOps sign-off.

## Governance note
This is not an Omni review. Whether Claude counts as an independent model family is your call. I don't know which models wrote or approved the work.
