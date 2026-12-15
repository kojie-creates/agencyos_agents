---
authority: derived
source: raw/governance--queue_admissibility_contract.md, raw/governance--source_resolution_contract.md, raw/governance--formation_admissibility_contract.md
last_updated: 2026-04-07
---

# Queue Admissibility, Source Resolution, and Formation Contracts (WQ-114, WQ-115, WQ-116)

## Overview

Three related contracts completing the admissibility coverage established by WQ-111. Together they govern queue admission, source-resolution for governance-critical claims, and unified formation-time admissibility for all influence-bearing state.

**Canonical sources:** `canonical/governance/queue_admissibility_contract.md` (WQ-114), `canonical/governance/source_resolution_contract.md` (WQ-115), `canonical/governance/formation_admissibility_contract.md` (WQ-116)

## Queue Admissibility Contract (WQ-114)

Work queue items are influence-bearing state — they determine which work executes and therefore which direction system evolution takes. Inadmissible queue items must not reach `status: open`.

**Governing rule:** A work queue item may only hold `status: open` and become eligible for execution if its admissibility has been evaluated and the result is `admissible`.

**Admission gates:**
- `owner` field must resolve to a recognized role
- `success_criteria` must be non-empty and grounded to canonical source
- `scope` must be bounded (no unbounded authority grants)
- Prior WQ items referenced as dependencies must be `closed`

Extends `queue_rules.md`. Does not replace it.

## Source Resolution Contract (WQ-115)

Any influence-bearing or governance-critical claim must be directly traceable to authoritative source artifacts. Derived summaries, wiki entries, and memory entries may surface information but cannot act as final authority for any claim that influences execution, validation, queue admission, or governance decisions.

**Governing rule:** Any influence-bearing or governance-critical claim must be resolvable to an authoritative source artifact before it may cross any boundary.

**Resolution requirement:** Each claim carries a `source_reference` field pointing to a `raw/` or `canonical/` file. Claims without resolvable source references are classified `not verified` and cannot cross execution, validation, or queue admission boundaries.

## Formation-Time Admissibility Contract (WQ-116)

Unified formation-time admissibility contract governing all influence-bearing state. Primary mechanism: structural impossibility of illegal state — not downstream rejection.

**Three formation classes:**
1. `candidate_state` — governed by WQ-112 and WQ-117
2. `persistence_layer_object` — governed by WQ-113 and WQ-118
3. `work_queue_item` — governed by WQ-114 and WQ-119

Each class has its own required field set. Common invariant: formation failure = non-existence. No partial object.

## Relations

All three foundational to: WQ-117 (Candidate State Schema), WQ-118 (Persistence Construction Rules), WQ-119 (Work Queue Item Schema)
