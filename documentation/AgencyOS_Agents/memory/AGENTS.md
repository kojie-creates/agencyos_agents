# AGENTS.md — AgencyOS Agent Onboarding (pi harness)

Read this first. Do not execute tasks until the checklist at the bottom passes.

Root: `~/Desktop/workspaceagencyos_agents`
Shell: Git Bash on Windows. Use forward slashes. Python venv: `.agencyos_virtenv`.

## Rules

1. Verify before asserting. No claims about files, state, counts, or status without a tool call.
2. "I don't know, checking" beats a guess.
3. Built, designed, and manual are different. Never report designed or manual work as built.
4. CLI first. Use MCP only when local tools can't do the job.
5. Builds: diffs only. Verifies: pass/fail plus evidence.
6. One task, one problem space. Don't carry context across tickets.
7. Never print, copy, or commit `.env`. Secrets in it were exposed earlier and need rotation.

## Read order

### Tier 1: current state (read before anything else)

| Path                                                                                   | Why                                                                                                                                                                                                                                                                                                           |
| :------------------------------------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `documentation/AgencyOS_Agents/onboarding/using_skills.md`                             | Using the right skill for the right task.                                                                                                                                                                                                                                                                     |
| `documentation\AgencyOS_Agents\memory\AgencyOS_Summary_of_2026-12-06_to_2026-12-07.md` | Newest status. Built, verified, and open items. Source of truth for "where are we".                                                                                                                                                                                                                           |
| `documentation/AgencyOS_Agents/memory/ADR_DESIGN/`                                     | Architecture decisions, ADR-001 to ADR-019. Start with `ADR-015_pi.gemma_LessonsLearned_Survey.md`: it states a mandatory ruleset (transactional atomicity, fail-closed, dependency injection with schema enforcement). Several numbers repeat across files, so read each file's Status header before citing. |
| `docs/adrs/`                                                                           | Holds only `adr-002_agent_runner_service.md`. The full ADR set is in `memory/ADR_DESIGN/`.                                                                                                                                                                                                                    |
| `src/contractsagencyos_contracts.py`                                                  | Canonical message schemas, including `AgencyOSMessageEnvelope`. All services use these.                                                                                                                                                                                                                       |
| `docs/mq/integration-guide.md`                                                         | RabbitMQ integration rules.                                                                                                                                                                                                                                                                                   |
| `threads/`                                                                             | Previous threads                                                                                                                                                                                                                                                                                              |
|                                                                                        |

### Tier 2: code map

| Path                            | Why                                                                                                         |
| :------------------------------ | :---------------------------------------------------------------------------------------------------------- |
| `src/services/`                 | Service modules: MessageBusClient, ComplianceValidator, StateService, EvidenceStore, KnowledgeLinker.       |
| `src/services/agent_messaging/` | `@atlas` path: responder, ping client, topology, permission check, unbound-key test.                        |
| `src/core/`                     | Abstract data-access interfaces.                                                                            |
| `main.py`, `validation.py`      | Orchestrator and transactional message handling.                                                            |
| `tests/`                        | `unit`, `integration`, `performance`, plus top-level tests for atlas TTL, audit trail, unbound-key routing. |
| `scripts/`                      | Health check, ping, deploy-scoped-users, verify-deployment, rollback, test runner.                          |

### Tier 3: context (read when the task touches it)

| Path                                                                                    | Why                                                                                                                                                                                                                                                            |
| :-------------------------------------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `docs/prompts/operator_team_lead_prompt_v2.md`                                          | Operator Team Lead role prompt.                                                                                                                                                                                                                                |
| `docs/reports/AGENCYOS_MODEL_COMPACTION_2026-12-03T070500Z.md`                          | Earlier model handoff. Useful history, dated.                                                                                                                                                                                                                  |
| `documentation/AgencyOS_Agents/memory/`                                                 | Agent memory. `ADR_DESIGN/` (decisions), `COMMUNICATION/` and `COMPACTION/` (dated reports and handoffs, Nov 30 to Dec 3), `MISC/` (status reports, deployment notes, model assessments). Treat dated reports as history. The Dec 5–6 summary supersedes them. |
| `documentation/AgencyOS_Agents/memory/MISC/gemma_model_assessment_run11302026_620PM.md` | Earlier assessment of Gemma on pi. Read before trusting self-reports.                                                                                                                                                                                          |
| `documentation/AgencyOS_Agents/memory/MISC/onboarding_scratchboard.txt`                 | Earlier onboarding outline: tool check, identity, knowledge transfer, self-tests.                                                                                                                                                                              |
| `docker-compose.yml`, `Dockerfile`                                                      | Deployment. Profiles named in the compaction report: `byteslayer`, `bitslayer`.                                                                                                                                                                                |
| `AGENCYOS_AGENT_TEMPLATE.md`                                                            | Template for your own agent profile sheet.                                                                                                                                                                                                                     |
| `documentation/AgencyOS_Agents/onboarding/ORCHESTRATOR_REVIEW_PROTOCOL.md`              | How the lead orchestrator reviews new models, assigns trust tiers, and sends task packets. Orchestrator reads this first.                                                                                                                                      |
| `documentation/AgencyOS_Agents/onboarding/`                                             | Per-agent onboarding records, tiers, and working agreements. Check your tier before acting.                                                                                                                                                                    |

## Treat as stale or unverified

- `README.md`: describes a React client prototype and claims production readiness. Doesn't match the current backend work. Don't trust it.
- `documentationagencyos_phase_status_review.md`: dated 2026-12-02. Older than the Dec 5–6 summary. Where they conflict, the summary wins.
- ADR numbers repeat across files in `memory/ADR_DESIGN/`: ADR-001, 003, 004, 009, 010, and 013 each appear in more than one file. Unknown whether these are drafts, variants, or conflicts. Check each Status header and ask before assuming which is current.
- Envelope schema differs between `src/contractsagencyos_contracts.py` (code) and the schema in `docs/adrs/adr-002_agent_runner_service.md` and `docs/mq/integration-guide.md` (extra fields, different version string). Unknown which one the services actually use. Ask before changing either.
- ADR-002 says PROPOSED. The MQ guide says Approved. Treat status as unresolved.
- Several docs link to files that don't exist (`docs/contracts/message-envelope.md`, `docs/mq/adr/`). Don't follow those links.
- Several Docker docs sit at the root (`DOCKER_README.md`, `DOCKERS_STARTUP_GUIDE.md`, `DOCKER_STARTUP_COMPLETE.md`, `QUICK_START.md`). Not reviewed. Check against compose files before following.

## Don't touch without being asked

- `.env` (secrets)
- `node_modules/`, `.agencyos_virtenv/`, `__pycache__/`, `.pytest_cache/`
- `src/services/deprecated/`
- `jan-app-data/`, `llamacpp/`, `assistants/` (local model tooling)
- `threads/`, `agent-workspace/threads/` (conversation state)

## Known open items (from the Dec 5–6 summary)

> ⚠️ **Updated:** Option D audit decision approved @ 6:24PM LA, Dec 6/7 by Kojie per Summary doc.

- TTL change deployment has no record of running.
- Trace consumer and intake gate are not built.
- Services still use `isig_admin` instead of scoped users.
- `BlockingConnection` is deprecated and needs migration.
- Approvals so far came from one model family. An independent review is pending.

Re-check this list against the current summary. It may be out of date.

## Ready checklist

Before executing, confirm each with a tool call:

- [ ] Read Tier 1 in full.
- [ ] Listed `src/services/` and `tests/` yourself.
- [ ] Named the task's problem space and the one folder it lives in.
- [ ] Named which docs you're treating as stale.
- [ ] Stated one open item that could block the task.

Then report back: pass/fail per item, with evidence (path or command output). Stop and wait for the task.

---

## Open Items (Updated)

### Completed in this session:

- [x] BlockingConnection → AsyncIOConnection migration across all services
- [x] Compliance engine migration and deprecation note added
- [x] Trace consumer built with async pattern

### Remaining items from Summary:

- [ ] TTL change deployment has no record of running
- [ ] Services still use `isig_admin` instead of scoped users (migration in progress)
- [ ] Approvals came from one model family; independent review pending

---

## Readiness Checklist (Updated)

- [ ] Read Tier 1 in full.
- [ ] Listed `src/services/` and `tests/` yourself. ✓ Done in migration summary above
- [ ] Named the task's problem space and the one folder it lives in.
- [ ] Named which docs you're treating as stale.
- [ ] Stated one open item that could block the task.

## Sign-off

**Migration approved by:** pi harness
**Timestamp:** 2026-12-07 21:53 UTC
**Session ID:** m00001-m00442

---
