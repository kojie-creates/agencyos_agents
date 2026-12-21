---
title: "RabbitMQ user 'kojie\\r' from CRLF .env broke broker auth (403/530 loop)"
author: Felix
date: 2026-12-21
branch: dev
id: l-2fbd7b64
scope: repo
status: active
src: agent
touches:
  - client/src/components/MessageBus.jsx
  - client/src/index.js
  - client/src/index.jsx
---

## Decided
- Broker auth failures after stack recreation (403 ACCESS_REFUSED PLAIN, then 530 NOT_ALLOWED
  vhost) came from the mnesia user DB: user stored as `kojie\r` — trailing CR leaked from the
  CRLF .env at volume first-init. Current compose interpolates clean env; the earlier init path
  did not. Proof: `rabbitmqctl list_users | od -c` shows `k o j i e \r \t [ a d m i n ... ]`.
- Fix recipe (broker-side; preserves durable queues/topology in the persisted volume):
  1. rabbitmqctl delete_user "$(printf 'kojie\r')"
  2. rabbitmqctl add_user kojie <pass-from-.env>
  3. rabbitmqctl set_user_tags kojie administrator  (rabbitmq 3.13 rabbitmqctl has NO
     `set_tags` — the command is `set_user_tags`)
  4. rabbitmqctl set_permissions -p agencyos kojie ".*" ".*" ".*"
     (administrator tag alone does NOT grant AMQP vhost access — explicit permissions are
     required; the old dirty user had its own perm records, deleted along with the user)
  5. docker restart message_bus_ui (its main() exits 1 when RabbitMQ is unreachable →
     restart loop until creds work)
- .env converted CRLF→LF (backup .env.bak-crlf, covered by .gitignore `.env.*`).

## Tried and ruled out
- rabbitmqctl change_password kojie → "User does not exist": change_password matches the
  exact username, and the stored one is `kojie\r`.
- Volume wipe (docker compose down -v + up) would also fix it but loses durable queue state.

## Watch out
- Any future broker re-init from a dirty (CRLF) env recreates the `kojie\r` user and the same
  403/530 crash loop. Keep .env LF.
- Volume name is project-prefixed: agencyos_agents_v4_0_0_rabbitmq_data.
- Symptom chain to remember: message_bus_ui "Restarting (1)" + broker log
  "PLAIN login refused: user 'X' - invalid credentials" while `list_users` looks fine =
  invisible char in stored username; verify with od -c, never eyeball it.
