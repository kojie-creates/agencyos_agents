---
authority: derived
source: raw/governance--candidate_formation_admissibility.md
last_updated: 2026-04-07
---

# Candidate Formation Admissibility Contract (WQ-112)

## Overview

Defines admissibility rules for upstream state formation. Candidate states constructed from inadmissible inputs are themselves inadmissible — regardless of whether they satisfy execution boundary checks in isolation.

Governs the formation layer. The execution boundary (commit_bound_contract_v0_2.md) governs the commit layer. Both are required. Neither replaces the other.

**Governing rule:** A candidate_state is admissible at formation time only if all formation inputs are either admissible or explicitly non-authoritative and isolated from influence paths.

**Canonical source:** `canonical/governance/candidate_formation_admissibility.md`

## Provenance Requirement

Every candidate_state must carry a formation provenance record identifying:
- Source artifacts used in formation
- Authority context at formation time
- Formation timestamp
- Admissibility evaluation result for each input

A candidate with unresolved or missing provenance fields is inadmissible at formation.

## Formation Failure

Formation failure is complete — there is no partial candidate, no auto-repair, no fallback construction. A candidate that fails formation admissibility does not exist.

## Relations

- Foundational: WQ-111 (Extended Admissibility Invariant)
- Downstream: WQ-116 (Formation-Time Admissibility Contract), WQ-117 (Candidate State Schema)
