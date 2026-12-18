---
title: Pin RabbitMQ hostname so broker state survives container recreations
author: Felix
date: 2026-12-18
branch: main
id: l-53f70fa0
scope: repo
status: active
src: agent
touches:
  - Dockerfile.ui
  - client/index.html
  - client/src/supabaseClient.js
  - docker-compose.yml
  - scripts/deploy-agencyos-system.sh
  - scripts/deploy-scoped-users.sh
---

## Decided
- Pin the RabbitMQ container hostname (docker-compose.yml: hostname: agent-runner-rabbitmq). The rabbit image names its mnesia node after the hostname; an unpinned compose hostname is the container ID, which changes on every recreation, so each recreate started a fresh empty database and silently dropped the agencyos vhost and agent users. Stable hostname means broker state survives recreations (proved by a deliberate force-recreate: vhosts/users identical).
## Tried and ruled out
- Re-running the deploy script after each wipe: restores users, but the wipe recurs on the next recreation; it does not address the root cause.
- Remounting an older rabbit volume: old volumes hold only orphaned per-container mnesia node dirs; the pre-incident node dir (296K) held no queued audit messages.
## Watch out
- docker compose up recreates any service whose config hash drifted; scripts/deploy-agencyos-system.sh step 5 now uses --no-deps for core services so compose never replaces rabbit/supabase mid-deploy.
- RABBITMQ_VHOST is inert in the rabbit image; the variable it reads is RABBITMQ_DEFAULT_VHOST.
- Orphaned node dirs remain under /var/lib/rabbitmq/mnesia in agencyos_agents_v4_0_0_rabbitmq_data; harmless, cleanup optional.
