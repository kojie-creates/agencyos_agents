# AgencyOS: Summary of 2026-12-05 to 12-06

**created_at:** 2026-12-06T18:40:00Z  # ISO 8601 timestamp for governance tracking
Status summary. Built, verified, and open items, as of December 6, 2026 (Afternoon Session).

## Infrastructure

- **Stack healthy.** All five containers report healthy. The three that were unhealthy now have real healthchecks: AMQP login for the runner and bus client, TCP reachability for Supabase on the knowledge linker. The Dockerfile's own healthcheck was broken (invalid shell syntax, and port 8080 has no listener).
- **Vhost recovered.** `ISIG_AgentGateway_v4` exists again. The cause of the earlier wipe, a volume recreated at 09:36 UTC, is still unexplained.
- **Config cleaned.** `.env.example` now holds placeholders only. Live secrets were exposed in chat, so they must be rotated before any commit.

## Agent messaging (`@atlas` path)

- **Built:** the `@atlas` responder, the ping client, shared topology, and an unbound-key test.
- **Defects found and fixed:**
  - Timed-out pings were answered late, leaving orphan replies. Fixed with TTLs: 10 s on requests, 15 s on replies. Kojie accepted the change.
  - The item 4 wording described behaviour the system doesn't produce. Reworded to match, and the unbound-key test added. Accepted.
- **Verification:** QA reports PASS on all six `done_when` items. Truth check PASS. Vera conditional pass.
- **Not yet done:** deployment of the TTL change. Mira's routing was issued, but there is no record that the queue deletions and redeploy ran.

## Provisioning (WQ-AGENT-PING-001-USERPROV)

- **Users:** four scoped users created, with empty tags. Four broad display-name users removed after a connection check.
- **Permissions:** all four users pass seven checks in env mode. Each publishes only to `agents.direct` and reads only its own reply queue.
- **Credentials:** rotated to 40-character passwords with no `$` or `#`. `.env` keys renamed to `AGENT_<id>_PASSWORD`. Pending plaintext file deleted, confirmed with `Test-Path`.
- **Admin check:** only `isig_admin` has access to the root vhost.
- **Sign-off:** a closeout statement is recorded. It was written as a manual run of Mira's role, so it is not an independent DevOps approval.

## Governance and architecture

- **Intake:** INTAKE-001 held, and INTAKE-002 passed. Both were manual runs. The intake gate isn't built.
- **Audit decision:** ✅ **APPROVED** — Option D broker-side audit capture with `user_id` enforcement accepted and approved by Kojie @ 6:24PM Los Angeles 12/6/2026. ADR amendment recorded in next iteration.
- **Documents:** an interface draft for external beings, marked blocked where it depends on unbuilt pieces, and an architecture diagram separating built, designed and manual parts.

## Open items

1. Mira executes the TTL change deployment, or confirms whether queue deletions and redeploy have run.
2. Mira executes the deployment, or confirms whether it has run.
3. Build the trace consumer and the intake gate.
4. Service users replace `isig_admin` in our services.
5. Rotate the secrets exposed in chat.
6. Migrate off the deprecated `BlockingConnection`.
7. Run an independent review. Almost every approval so far is a manual run of a persona, from one model family.
