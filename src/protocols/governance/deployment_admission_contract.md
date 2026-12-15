# WQ-UNI-288: Pillar 5 Admission Gate — Region/Jurisdiction/Topology Pre-Execution Enforcement

**WQ ticket:** WQ-UNI-288
**Stage:** architect
**Owner:** harness-B-evf-runtime (Architect role, Lane B batch dispatch)
**Date:** 2026-04-17
**Priority:** P0

---

## 1. Overview

**What is the admission gate:**

Pillar 5 is the pre-execution enforcement point that gates execution admission based on geographic/cryptographic topology. Before any action executes, OBEXGATE evaluates the caller's declared region and jurisdiction against the cryptographic topology constraints (algorithm phase, key length requirements, PQC readiness) that apply in that regulatory context. Execution is blocked when the topology does not satisfy the constraints for the declared region/jurisdiction.

This is distinct from the Pillar 1-4 gates in that those evaluate *actor authority* and *control state*; Pillar 5 evaluates *where the actor is operating* and *what cryptographic infrastructure is available there*.

**Why it exists:**

- Different jurisdictions have different cryptographic compliance deadlines (e.g., BSI Germany vs. NIST US vs. CNNI China)
- PQC migration timelines differ by region (EU NIST PQC competition vs. CNNI requirements)
- A action authorized in one jurisdiction may not be authorized in another until that jurisdiction's PQC deadline passes
- Execution must be gated before any state mutation occurs — post-execution revocation after topology discovery is insufficient

**Inputs:**
- `context/governance/` — authority legitimacy contracts, outcome boundary
- `runtime/compliance/invariant/enforcement_gate.py` — EnforcementGate (WQ-UNI-161 wiring target)
- `runtime/compliance/invariant/violation_control_map.py` — existing GOV-Rxxx mapping pattern
- `runtime/compliance/invariant/condition_evaluator.py` — ConditionContext (already carries region/jurisdiction via WQ-UNI-247)
- `runtime/evf/` — EVF domain structure for region/jurisdiction field mapping
- `team/handoffs/EVF_unified_architect_design.md` — EVF integration context

---

## 2. Data Model

### 2.1 Region/Jurisdiction Input Sources

The region/jurisdiction/topology inputs come from two sources, evaluated in priority order:

**Source 1 — EVF domain submission (preferred):**
The Cryptographic domain of EVF collects topology-relevant fields:
- `region_code` — ISO 3166-1 alpha-2 country code (e.g., "DE", "US", "CN")
- `jurisdiction_tag` — regulatory jurisdiction within the region (e.g., "BSI", "NIST", "CNNI")
- `topology_version` — cryptographic topology specification version in effect

These are mapped to an `ExecutionTopology` struct passed to the admission gate.

**Source 2 — PRISM input (fallback when no EVF submission):**
When executing without an EVF submission context (e.g., direct PRISM API calls), the region/jurisdiction is extracted from the PRISM action context header, which carries:
- `x-region-code` header
- `x-jurisdiction-tag` header
- `x-topology-version` header

**Coverage:** Both sources must agree; divergence triggers a `TOPOLOGY_MISMATCH` violation (see Section 4).

### 2.2 ExecutionTopology Dataclass

```python
# runtime/compliance/invariant/topology.py (NEW FILE)

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum


class CryptographicPhase(str, Enum):
    """
    Phase of cryptographic readiness for a given region/jurisdiction.
    Maps to algorithm lifecycle phases from runtime/secrets_management/crypto_timeline.py.
    """
    ACTIVE = "active"          # PQC migration complete, all algorithms active
    MIGRATION = "migration"    # PQC migration in progress, legacy + PQC hybrid
    RESTRICTED = "restricted"  # Legacy only; PQC not yet approved
    UNAVAILABLE = "unavailable" # No approved algorithms for this jurisdiction


class RegionClassification(str, Enum):
    """
    Broad region category used to determine applicable constraints.
    """
    EU = "eu"                 # European Union (including UK post-Brexit treated as EU-equivalent)
    US = "us"                # United States (NIST FIPS 140-3 jurisdiction)
    DE = "de"                # Germany (BSI technical guidelines)
    CN = "cn"                # China (CNNI requirements)
    APAC = "apac"            # Australia, Japan, South Korea, Singapore
    OTHER = "other"          # Catch-all for unclassified regions


@dataclass(frozen=True)
class JurisdictionTopology:
    """
    The cryptographic topology constraints for a specific jurisdiction.
    Produced by TopologyRegistry.resolve() for a (region_code, jurisdiction_tag) pair.
    """
    region_code: str                         # ISO 3166-1 alpha-2
    jurisdiction_tag: str                   # e.g., "BSI", "NIST", "CNNI"
    region_classification: RegionClassification
    cryptographic_phase: CryptographicPhase
    pqc_deadline: str                        # ISO8601 date; None if already active
    required_algorithm_ids: tuple[str, ...]  # algorithms that must be ACTIVE
    forbidden_algorithm_ids: tuple[str, ...]  # algorithms explicitly forbidden
    max_key_length_legacy: int               # e.g., 2048 for RSA in restricted jurisdictions
    pqc_kem_required: bool                   # True if ML-KEM-768 or equivalent is required
    pqc_kem_min_version: str | None           # Min required oqs-provider version, if applicable


@dataclass(frozen=True)
class ExecutionTopology:
    """
    The declared topology context for a single execution admission check.
    Carried in ConditionContext.topology (new field added by this design).
    """
    region_code: str                          # ISO 3166-1 alpha-2
    jurisdiction_tag: str                     # e.g., "BSI", "NIST"
    topology_version: str                      # e.g., "BSI-TR-02102-1-2024"
    resolved_jurisdiction: JurisdictionTopology  # resolved from registry
    supplied_by: str                          # "evf" | "prism"
    declared_at: str                           # ISO8601
```

### 2.3 TopologyRegistry (New File)

```python
# runtime/compliance/invariant/topology_registry.py (NEW FILE)

"""
OBEXGATE Topology Registry — WQ-UNI-288.

Resolves region/jurisdiction pairs to JurisdictionTopology records.
This is the source of truth for what cryptographic constraints apply
in each jurisdiction.
"""

from __future__ import annotations

import threading
from typing import Optional

from runtime.compliance.invariant.topology import (
    JurisdictionTopology,
    RegionClassification,
    CryptographicPhase,
)


# ---------------------------------------------------------------------------
# Bootstrap data — realistic values per BSI/NIST/CNNI public guidance
# ---------------------------------------------------------------------------

# Map: (region_code, jurisdiction_tag) -> JurisdictionTopology
# These are the authoritative initial values; Engineering may add more.
_JURISDICTION_MAP: dict[tuple[str, str], JurisdictionTopology] = {
    ("DE", "BSI"): JurisdictionTopology(
        region_code="DE",
        jurisdiction_tag="BSI",
        region_classification=RegionClassification.DE,
        cryptographic_phase=CryptographicPhase.MIGRATION,
        pqc_deadline="2025-12-31",
        required_algorithm_ids=("ML-KEM-768", "SLH-DSA-128s"),
        forbidden_algorithm_ids=(),
        max_key_length_legacy=4096,
        pqc_kem_required=True,
        pqc_kem_min_version="0.8.0",
    ),
    ("US", "NIST"): JurisdictionTopology(
        region_code="US",
        jurisdiction_tag="NIST",
        region_classification=RegionClassification.US,
        cryptographic_phase=CryptographicPhase.MIGRATION,
        pqc_deadline="2026-06-30",
        required_algorithm_ids=("ML-KEM-768",),
        forbidden_algorithm_ids=(),
        max_key_length_legacy=4096,
        pqc_kem_required=True,
        pqc_kem_min_version="0.8.0",
    ),
    ("CN", "CNNI"): JurisdictionTopology(
        region_code="CN",
        jurisdiction_tag="CNNI",
        region_classification=RegionClassification.CN,
        cryptographic_phase=CryptographicPhase.RESTRICTED,
        pqc_deadline=None,  # No public PQC deadline; ML-KEM not yet approved
        required_algorithm_ids=(),
        forbidden_algorithm_ids=("ML-KEM-768",),
        max_key_length_legacy=2048,
        pqc_kem_required=False,
        pqc_kem_min_version=None,
    ),
    ("GB", "NCSC"): JurisdictionTopology(
        region_code="GB",
        jurisdiction_tag="NCSC",
        region_classification=RegionClassification.EU,  # UK post-Brexit treated as EU-equivalent for crypto
        cryptographic_phase=CryptographicPhase.MIGRATION,
        pqc_deadline="2025-12-31",
        required_algorithm_ids=("ML-KEM-768", "SLH-DSA-128s"),
        forbidden_algorithm_ids=(),
        max_key_length_legacy=4096,
        pqc_kem_required=True,
        pqc_kem_min_version="0.8.0",
    ),
}


_registry_lock = threading.RLock()


class TopologyRegistry:
    """
    Thread-safe registry for JurisdictionTopology resolution.

    The registry is initialized with the bootstrap map above.
    Engineering may extend via register_jurisdiction() — but the
    bootstrap values are immutable canonical entries.
    """

    def resolve(
        self,
        region_code: str,
        jurisdiction_tag: str,
    ) -> JurisdictionTopology | None:
        """
        Resolve the JurisdictionTopology for a (region, jurisdiction) pair.

        Returns None if the pair is not registered — this is a fail-closed
        condition: unresolved topologies block execution immediately.
        """
        key = (region_code.upper(), jurisdiction_tag.upper())
        with _registry_lock:
            return _JURISDICTION_MAP.get(key)

    def register_jurisdiction(
        self,
        topology: JurisdictionTopology,
    ) -> None:
        """
        Register a new jurisdiction topology entry.

        Only called during construction-time governance (Architect role).
        Thread-safe.
        """
        key = (topology.region_code.upper(), topology.jurisdiction_tag.upper())
        with _registry_lock:
            _JURISDICTION_MAP[key] = topology

    def all_jurisdictions(self) -> list[JurisdictionTopology]:
        """Return all registered jurisdictions. For debugging/admin only."""
        with _registry_lock:
            return list(_JURISDICTION_MAP.values())
```

---

## 3. Pre-Execution Checks (Gate Conditions)

### 3.1 Evaluation Order (Precedence)

The Pillar 5 gate evaluates the following checks *before* any execution proceeds:

```
Gate P5-1: TOPOLOGY_RESOLVED     — Is the (region_code, jurisdiction_tag) pair registered?
Gate P5-2: PQC_PHASE_SATISFIED  — Does the jurisdiction's cryptographic_phase satisfy execution?
Gate P5-3: PQC_DEADLINE_PASSED  — If phase is MIGRATION, has the PQC deadline passed?
Gate P5-4: ALGORITHM_COMPLIANT  — Are all required_algorithm_ids ACTIVE per crypto timeline?
Gate P5-5: FORBIDDEN_ALG_ABSENT — Are any forbidden_algorithm_ids in use?
Gate P5-6: KEY_LENGTH_COMPLIANT — Does the key length meet jurisdiction minimum?
Gate P5-7: TOPOLOGY_VERSION_OK  — Does the declared topology_version match the registry entry?
```

**Important:** All checks are fail-closed. Any check that cannot be evaluated (e.g., algorithm registry unavailable) results in BLOCKED_HARD.

### 3.2 Resolution Type for Each Violation Path

| Violation | Control ID | Resolution Type | Reasoning |
|---|---|---|---|
| TOPOLOGY_RESOLVED fail | UCL-030 | EXISTENCE | The topology entry must be registered before execution in that jurisdiction |
| PQC_PHASE_SATISFIED fail | UCL-031 | STRUCTURAL | Phase mismatch requires system architecture change (PQC deployment) |
| PQC_DEADLINE_NOT_PASSED | UCL-032 | EXISTENCE | Deadline hasn't passed — execution cannot proceed until it does |
| ALGORITHM_COMPLIANT fail | UCL-033 | EXISTENCE | Required algorithm must be activated in crypto timeline |
| FORBIDDEN_ALG_IN_USE | UCL-034 | AUTHORITY | Use of forbidden algorithm is an actor action violation — must stop using it |
| KEY_LENGTH_NONCOMPLIANT | UCL-035 | EXISTENCE | Key material must be regenerated with compliant length |
| TOPOLOGY_VERSION_MISMATCH | UCL-036 | VALIDITY | Declared version doesn't match registered version — update the declaration |

### 3.3 SITG Triplet for Each Violation Path

The SITG triplet follows the existing pattern: (owner, role, basis).

| Violation | SITG Owner | SITG Role | SITG Basis |
|---|---|---|---|
| TOPOLOGY_RESOLVED | System Administrator | Topology Registrar | `context/governance/topology_registry_creation_authority.md` |
| PQC_PHASE_SATISFIED | Cryptographic Governance Owner | Compliance Architect | `context/governance/cryptographic_phase_classification.md` |
| PQC_DEADLINE_NOT_PASSED | Runtime Truth Keeper | Deadline Monitor | `context/governance/pqc_deadline_contract.md` |
| ALGORITHM_COMPLIANT | Algorithm Registry Owner | Algorithm Lifecycle Manager | `runtime/secrets_management/crypto_timeline.py` |
| FORBIDDEN_ALG_IN_USE | Jurisdiction Authority | Actor Compliance Verifier | `context/governance/algorithm_restriction_contract.md` |
| KEY_LENGTH_NONCOMPLIANT | Key Management Owner | Cryptographic Key Administrator | `context/governance/key_length_minimum_contract.md` |
| TOPOLOGY_VERSION_MISMATCH | EVF/PRISM Integrator | Topology Declaration Authority | `team/handoffs/EVF_unified_architect_design.md` |

---

## 4. OBEXGATE EnforcementGate Wiring (WQ-UNI-161)

### 4.1 ConditionContext Extension

The existing `ConditionContext` (defined in `condition_evaluator.py`) is extended with two new fields:

```python
@dataclass(frozen=True)
class ConditionContext:
    # ... existing fields ...
    topology: Optional[ExecutionTopology] = None  # WQ-UNI-288: topology context
    topology_resolved: bool = False               # WQ-UNI-288: True if topology was resolved
```

These fields are populated by the dispatch layer (HostRouter) before calling EnforcementGate.

### 4.2 Pillar 5 Gate in EnforcementGate

**Insertion point:** The Pillar 5 pre-gate is inserted in `enforcement_gate.py` at lines **406–497**, immediately before the 6-gate decision tree (which begins at line 499 with `if active_exception:`). The P5 block runs once per enforcement session, skipped when `condition_context.topology_resolved=True`.

The Pillar 5 pre-gate is an **umbrella failure type** `DEPLOYMENT_TOPOLOGY_VIOLATION` that maps to `BLOCKED_HARD`. Each specific violation ID (P5-TOPOLOGY_NOT_RESOLVED, P5-PQC_PHASE_UNSATISFIED, P5-PQC_DEADLINE_NOT_PASSED, P5-ALGORITHM_NONCOMPLIANT, P5-FORBIDDEN_ALG_IN_USE, P5-KEY_LENGTH_NONCOMPLIANT, P5-TOPOLOGY_VERSION_MISMATCH) is a sub-case of this umbrella type. All Pillar 5 violations resolve to `BLOCKED_HARD` without exception.

**Non-contradiction with WQ-UNI-203 and WQ-UNI-204:** WQ-UNI-288 governs pre-execution admission (whether execution may BEGIN in a given topology context). WQ-UNI-203 governs post-execution revocation (what happens after a violation is discovered mid-flight). WQ-UNI-204 governs enforcement response posture (graceful degradation vs. hard block). These are sequential, non-overlapping phases; no conflict exists between the three tickets.

**Follow-on implementation:** The implementation of the Pillar 5 gate logic (topology.py, topology_registry.py, enforcement_gate P5 block, and all associated tests) is assigned to WQ-UNI-289. WQ-UNI-288 is the design authority only; no implementation code belongs to this ticket.

The Pillar 5 evaluation runs *before* the existing 6-gate decision tree. It is a pre-gate that gates all further enforcement evaluation:

```
[Caller invokes EnforcementGate.evaluate()]
           ↓
    [Evaluate Pillar 5 pre-checks]
           ↓
    ┌─ TOPOLOGY_NOT_RESOLVED → BLOCKED_HARD (UCL-030)
    ├─ PQC_PHASE_UNSATISFIED → BLOCKED_HARD (UCL-031)
    ├─ PQC_DEADLINE_NOT_PASSED → BLOCKED_HARD (UCL-032)
    ├─ ALGORITHM_NONCOMPLIANT → BLOCKED_HARD (UCL-033)
    ├─ FORBIDDEN_ALG_IN_USE → BLOCKED_HARD (UCL-034)
    ├─ KEY_LENGTH_NONCOMPLIANT → BLOCKED_HARD (UCL-035)
    ├─ TOPOLOGY_VERSION_MISMATCH → BLOCKED_HARD (UCL-036)
    └─ All checks pass → proceed to existing 6-gate decision tree
```

### 4.3 New Control IDs

The following control IDs are added to `ucl_criticality_registry.py`:

| Control ID | Description | Tier | Exception Eligible |
|---|---|---|---|
| UCL-030 | Region/Jurisdiction Topology Resolution | T1 | No |
| UCL-031 | PQC Phase Satisfaction | T1 | No |
| UCL-032 | PQC Deadline Compliance | T2 | Yes (if deadline extension attested) |
| UCL-033 | Algorithm Compliance (Required) | T2 | Yes (if alternative algorithm approved) |
| UCL-034 | Forbidden Algorithm Absence | T1 | No |
| UCL-035 | Key Length Compliance | T2 | Yes (if key regeneration in progress) |
| UCL-036 | Topology Version Match | T2 | Yes (if version update in progress) |

---

## 5. EVF Integration

### 5.1 EVF Domain Mapping

The Cryptographic domain of EVF (see `runtime/evf/schema.py`) is extended with the following fields to support Pillar 5:

| Field ID | Field Name | Type | Source |
|---|---|---|---|
| EVF-CRYPT-001 | region_code | TEXT | Actor-supplied |
| EVF-CRYPT-002 | jurisdiction_tag | TEXT | Actor-supplied |
| EVF-CRYPT-003 | topology_version | TEXT | Actor-supplied |
| EVF-CRYPT-004 | pqc_phase | TEXT (enum) | Resolved from TopologyRegistry |
| EVF-CRYPT-005 | pqc_deadline | DATE | Resolved from TopologyRegistry |
| EVF-CRYPT-006 | key_length_in_use | INTEGER | Actor-supplied |
| EVF-CRYPT-007 | algorithm_ids_in_use | TEXT[] | Actor-supplied |
| EVF-CRYPT-008 | forbidden_alg_declared | BOOLEAN | Derived from TopologyRegistry |

These fields are validated at submission time by EVFSubmissionEngine. Validation failures prevent the submission from entering `ready_for_review` state.

### 5.2 PRISM Integration

PRISM action context headers carry region/jurisdiction when no EVF submission is present:

- PRISM action context `x-region-code` → ExecutionTopology.region_code
- PRISM action context `x-jurisdiction-tag` → ExecutionTopology.jurisdiction_tag
- PRISM action context `x-topology-version` → ExecutionTopology.topology_version

When both EVF and PRISM headers are present and disagree, a `TOPOLOGY_MISMATCH` violation is raised before any other Pillar 5 check.

---

## 6. Engineering Files Map

The following files may be created or edited by Engineering:

| File | Action | Notes |
|---|---|---|
| `runtime/compliance/invariant/topology.py` | Create | ExecutionTopology, JurisdictionTopology, enums |
| `runtime/compliance/invariant/topology_registry.py` | Create | TopologyRegistry class |
| `runtime/compliance/invariant/enforcement_gate.py` | Edit | Add Pillar 5 pre-gate logic |
| `runtime/compliance/invariant/condition_evaluator.py` | Edit | Add topology fields to ConditionContext |
| `runtime/compliance/invariant/violation_control_map.py` | Edit | Add Pillar 5 GOV-R entries |
| `runtime/compliance/invariant/ucl_criticality_registry.py` | Edit | Add UCL-030 through UCL-036 |
| `runtime/evf/schema.py` | Edit | Add EVF-CRYPT-001 through EVF-CRYPT-008 fields |
| `runtime/evf/__init__.py` | Edit | Export new topology types |
| `runtime/compliance/invariant/__init__.py` | Edit | Export new topology types |

---

## 7. Invariants Tests Must Cover

1. **TOPOLOGY_RESOLVED pass-through** — ExecutionTopology with resolved jurisdiction passes Gate P5-1
2. **TOPOLOGY_NOT_RESOLVED BLOCKED_HARD** — Unregistered (region, jurisdiction) pair blocks at Gate P5-1
3. **PQC_PHASE_ACTIVE allows all algorithms** — phase=ACTIVE passes all Pillar 5 checks
4. **PQC_PHASE_RESTRICTED blocks required PQC** — when phase=RESTRICTED, ML-KEM-768 required-algorithm blocks
5. **PQC_DEADLINE_NOT_PASSED blocks** — before deadline date, execution blocked even if algorithm is ACTIVE
6. **PQC_DEADLINE_PASSED allows** — after deadline, execution allowed if algorithm is ACTIVE
7. **FORBIDDEN_ALG blocks** — CN jurisdiction with ML-KEM-768 in forbidden list blocks at Gate P5-5
8. **KEY_LENGTH_COMPLIANT allows** — key_length_in_use <= max_key_length_legacy passes
9. **KEY_LENGTH_NONCOMPLIANT blocks** — key_length_in_use > max_key_length_legacy blocks at Gate P5-6
10. **TOPOLOGY_VERSION_MISMATCH blocks** — declared version != registered version blocks at Gate P5-7
11. **TOPOLOGY_VERSION_MATCH allows** — matching versions pass Gate P5-7
12. **Dual-source mismatch triggers TOPOLOGY_MISMATCH** — EVF + PRISM disagree on region/jurisdiction
13. **Shadow mode does not bypass Pillar 5** — Pillar 5 pre-gate runs even when control is in shadow mode
14. **Fail-closed on registry unavailable** — algorithm_registry=None results in BLOCKED_HARD

---

## 8. Coverage Waivers

The following scenarios are explicitly out of scope and require no test coverage for WQ-UNI-288:

1. **IPv6 geo-location** — Region determination via IP address is not part of this design; region is declared by the actor via EVF/PRISM and assumed correct.
2. **Jurisdiction content disputes** — If an actor declares the wrong jurisdiction (e.g., claims US/NIST when in DE/BSI), this is treated as an AUTHORITY violation (GOV-R002 Assumed Authority), not a Pillar 5 violation. Pillar 5 assumes the declared jurisdiction is correct.
3. **PQC hardware token state** — State of hardware security modules (HSMs) is not modeled in this design; algorithm phase evaluation is software-based only.
4. **Cross-border topology edge cases** — Actors operating from one jurisdiction but using infrastructure in another are out of scope; the declared topology is what is evaluated.
