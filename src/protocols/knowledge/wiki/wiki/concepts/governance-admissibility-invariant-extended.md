---
authority: derived
source: raw/governance--admissibility_invariant_extended.md
last_updated: 2026-04-07
---

# Extended Admissibility Invariant (WQ-111)

## Overview

Extends the commit-bound admissibility invariant (from `commit_bound_contract_v0_2.md`) to cover all upstream state that can influence whether a candidate is formed, evaluated, or executed.

**Governing invariant:** No state that can influence execution may do so unless it is admissible or explicitly marked non-authoritative.

**Canonical source:** `canonical/governance/admissibility_invariant_extended.md`

## Extension Scope

The prior invariant (commit-bound) governs the execution boundary only. WQ-111 extends coverage to:

- Candidate formation inputs
- Memory events and derived artifacts that shape reasoning
- Work queue items that direct execution
- Source artifacts used in governance-critical claims

Any state in these categories is "influence-bearing state" and must be either admissible (through a defined authority path) or explicitly marked non-authoritative (cannot cross any execution boundary).

## Non-Authoritative State

State may exist in a non-authoritative classification as long as it cannot cross an execution boundary. Non-authoritative state: cannot shape candidate_state fields, cannot influence route resolution, cannot enter the work queue as an open item.

## Relations

- Extends: `canonical/schemas/commit_bound_contract_v0_2.md` (Execution Boundary)
- Related: `canonical/schemas/memory_separation_contract.md`, `canonical/schemas/authority_context_contract.md`, `canonical/schemas/boundary_topology.md`
- Downstream: WQ-112, WQ-113, WQ-114, WQ-115, WQ-116, WQ-117, WQ-118, WQ-119
