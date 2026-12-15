# WQ-UNI Lifecycle Implementation Guide — V2

**Purpose:**  
This document captures the complete process for implementing WQ-UNI tickets through the InnerLight agent lifecycle under a split-agent architecture.

---

## Execution Model (Agent Separation)

### Eanie (Online Agent)
- Only agent with Notion API access
- Fetches, updates, and closes tickets
- Syncs local JSON

### Meenie, Minie, Mo (Local Agents)
- No external API access
- Operate on: team/notion_full_governance.json
- Execute full lifecycle locally

---

## System Flow

1. User retrieves ticket ID
2. Eanie fetches ticket from Notion
3. Eanie writes to local JSON
4. Local agents process ticket
5. Local agents signal completion
6. Eanie closes ticket in Notion

---

## Local Access Pattern

All agents read:

team/notion_full_governance.json

Lookup by wq_id.

Failure = hard stop.

---

## Phase 1: Routing

- User provides wq_id
- Eanie fetches + writes to JSON
- Agents pick up from JSON

---

## Phase 2–5: Local Execution

Architect → Engineering → QA → RTK all run locally using JSON as source of truth.

---

## Phase 6: Closure

- Agent outputs: WQ-UNI-XXX — COMPLETE
- Eanie updates Notion

---

## Parallel Execution

- Multiple agents run in parallel
- JSON is read-only during execution

---

## System Boundary

- Notion = source of truth
- JSON = snapshot

---

## Completion Criteria

- Lifecycle complete
- QA passed
- Truth validated
- Closed in Notion

---

Version: 2.0
Date: 2026-04-16
