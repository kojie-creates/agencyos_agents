# L1 Substrate Integrity Gate

**WQ ticket:** WQ-UNI-3062 (P1)
**Stage:** architect_design
**Contract Version:** 1.0.0
**Created:** 2026-04-27
**IP Owner:** Kojie / InnerLight OS (not Niti Logic)

---

## Preamble

OBEXGATE enforces at the commit boundary (L4) but assumes state fidelity at intake. If the upstream data substrate is corrupt, incomplete, or misrepresented, EVF clears a bad transition. Governance of a false state is not governance.

This design defines a **substrate integrity gate** at the EVF intake boundary that validates data fidelity, representation completeness, and epistemic access **before** any field-ID mapping or EVF evaluation runs.

The L1 gate is Kojie's IP. It is a pre-condition for Niti Logic's EVF framework, not a modification of it.

---

## Section A — Pipeline Position

### A.1 Where L1 Slots In

```
Upstream Data Source (medical record, system state, agent output)
      |
      v
+------------------+
| L1 SUBSTRATE     |  <-- THIS DESIGN
| INTEGRITY GATE   |
+------------------+
      | PASS / FLAG     BLOCK --> rejection + escalation
      v
+------------------+
| FIELD-ID MAPPING |  (WQ-UNI-3032/3034 — Amelie / Niti)
+------------------+
      |
      v
+------------------+
| EVF INTAKE       |  (Niti Logic — existing runtime/evf/intake/)
+------------------+
      |
      v
+------------------+
| PRISM / OBEXGATE |
+------------------+
```

### A.2 Entry Point Contract

The L1 gate is invoked when a submission request arrives with a `SubstrateManifest`. It runs **before** `EVFIntakeEngine.begin_intake()` is called.

```python
@dataclass(frozen=True)
class SubstrateIntegrityRequest:
    """Input to the L1 substrate integrity gate."""
    manifest: SubstrateManifest         # source_channel, source_id, submitted_at, checksum_sha256
    system_id: str                      # System claiming this substrate
    schema_id: str                      # EVFSchema identifier this targets
    payload: dict[str, Any]             # Raw field_id -> value data (pre-mapping)
    epistemic_context: EpistemicContext # How the data was obtained
```

### A.3 Exit Point Contract

```python
@dataclass(frozen=True)
class SubstrateIntegrityResult:
    """Output from the L1 substrate integrity gate."""
    verdict: GateVerdict                # PASS | FLAG | BLOCK
    stage_results: tuple[StageResult, ...]  # Per-check results
    blocked_at: str | None             # Stage name that caused BLOCK, if any
    evaluated_at: str                  # ISO8601 UTC
    manifest: SubstrateManifest        # Echo back the input manifest
    integrity_token: str | None        # Pass token for downstream (field-ID mapper)
                                       # None if verdict is BLOCK
```

---

## Section B — Validation Checks

Three categories of checks, each producing a `StageResult`:

### B.1 Data Fidelity (DF)

| Check ID | Name | What It Validates | Failure Mode |
|----------|------|-------------------|--------------|
| DF-001 | checksum_verification | payload checksum matches manifest.checksum_sha256 | BLOCK |
| DF-002 | source_provenance | source_channel is known + source_id exists in system registry | BLOCK |
| DF-003 | temporal_currency | submitted_at is within acceptable staleness window | FLAG if stale; BLOCK if expired |
| DF-004 | encoding_integrity | All string values are valid UTF-8; no truncation artifacts | BLOCK |

### B.2 Representation Completeness (RC)

| Check ID | Name | What It Validates | Failure Mode |
|----------|------|-------------------|--------------|
| RC-001 | required_fields_present | All fields required by schema_id are present in payload | BLOCK |
| RC-002 | no_orphan_fields | No unexpected/unrecognized field_ids | FLAG |
| RC-003 | structural_match | Payload nesting depth and types match schema expectations | BLOCK |
| RC-004 | evidence_ref_integrity | All evidence_refs in payload point to resolvable artifacts | BLOCK if missing; FLAG if stale |

### B.3 Epistemic Access (EA)

| Check ID | Name | What It Validates | Failure Mode |
|----------|------|-------------------|--------------|
| EA-001 | source_identity | The system claiming this substrate can actually access the claimed source | BLOCK |
| EA-002 | observation_capacity | The system had observational access to the data it reports at the time claimed | BLOCK |
| EA-003 | no_proxy_misattribution | The data was not gathered by a different system and misattributed | FLAG |
| EA-004 | chain_of_custody | If multi-hop: each hop in the data chain is attested | BLOCK if broken |

### B.4 Verdict Logic

- **PASS**: All DF + RC + EA checks pass. `integrity_token` is issued.
- **FLAG**: All DF checks pass; some RC or EA checks produce FLAG but none produce BLOCK. `integrity_token` is issued with a warning flag. Downstream (field-ID mapper / EVF) may proceed but the flag is logged and visible in the audit trail.
- **BLOCK**: Any DF check fails, or any RC/EA check produces BLOCK. No `integrity_token` issued. `blocked_at` records the failing stage. Escalation path is invoked.

---

## Section C — Integration with Field-ID Mapping (WQ-UNI-3032/3034)

### C.1 Contract

The L1 gate and field-ID mapping have a strict sequential dependency:

```
L1 gate produces integrity_token
  --> field-ID mapper requires integrity_token as input
    --> field-ID mapper produces mapped payload (Niti field_ids)
      --> EVF intake receives mapped payload
```

The `integrity_token` is a signed/opaque string (UUIDv4 + checksum of the verified payload hash) that the field-ID mapper must present to EVF intake to prove the substrate was verified.

### C.2 Lock List

| Item | Owner | Constraint |
|------|-------|------------|
| EVF intake entry point | Niti Logic | Unchanged — L1 is a pre-gate, not a modification |
| Field-ID mapping API | Niti Logic (Amelie) | Must accept `integrity_token` as a required parameter |
| L1 gate module | Kojie (this design) | No dependency on EVF internals; only on `SubstrateManifest` schema |
| Epistemic context schema | Kojie (this design) | New schema in `runtime/substrate/schema.py` |

---

## Section D — Module Boundary

### D.1 New and Modified Files

All changes live in `runtime/substrate/` (Kojie's IP — no changes to Niti Logic's `runtime/evf/`):

| File | Change | Responsibility |
|------|--------|----------------|
| `runtime/substrate/schema.py` | ADD `SubstrateIntegrityRequest`, `SubstrateIntegrityResult`, `EpistemicContext`, `IntegrityToken` | Schema definitions |
| `runtime/substrate/gate.py` | NEW — L1 gate orchestrator | Runs all 11 checks, produces verdict |
| `runtime/substrate/checks/` | NEW package — one file per check category | df.py, rc.py, ea.py |
| `runtime/substrate/gate_integrator.py` | NEW — wires L1 into the intake boot sequence | Calls gate before field-ID mapping |

No changes to `runtime/evf/` (Niti Logic IP boundary).

### D.2 `runtime/substrate/gate.py` — Orchestrator Contract

```python
class SubstrateIntegrityGate:
    """
    L1 Substrate Integrity Gate — validates that substrate data is
    trustworthy before field-ID mapping and EVF intake.
    """

    def __init__(
        self,
        data_fidelity_check: DataFidelityChecker,
        representation_check: RepresentationCompletenessChecker,
        epistemic_check: EpistemicAccessChecker,
        integrity_token_issuer: IntegrityTokenIssuer,
    ) -> None: ...

    def evaluate(
        self,
        request: SubstrateIntegrityRequest,
    ) -> SubstrateIntegrityResult:
        """
        Run all L1 checks in order: DF -> RC -> EA.
        Returns verdict + stage results + integrity token if PASS/FLAG.
        """
        ...
```

### D.3 `runtime/substrate/checks/epistemic.py` — Epistemic Access (Critical)

The epistemic access check is the most architecturally significant. It validates that the system claiming to have observed certain data actually had the capacity to do so. This directly addresses the medical/IDA pilot failure mode (wrong patient record).

```python
class EpistemicAccessChecker:
    """
    Validates that the submitting system had observational access
    to the data it claims at the time it claims.
    """

    def check_source_identity(
        self,
        manifest: SubstrateManifest,
        system_id: str,
        registry: SourceRegistry,
    ) -> StageResult:
        """Does system_id have authority over source_channel/source_id?"""
        ...

    def check_observation_capacity(
        self,
        manifest: SubstrateManifest,
        observation_log: ObservationLog,
    ) -> StageResult:
        """Did the system actually observe the data at submitted_at?"""
        ...

    def check_no_proxy_misattribution(
        self,
        payload: dict,
        provenance_chain: ProvenanceChain | None,
    ) -> StageResult:
        """Was this data gathered by a different system and mislabeled?"""
        ...
```

---

## Section E — Failure Escalation

### E.1 BLOCK Escalation Path

When verdict is BLOCK:

1. `SubstrateIntegrityResult` is persisted to a `substrate_rejections` table (Supabase)
2. Intake session is **not created** — no EVF session enters the system
3. A `SubstrateRejectionEvent` is emitted via the existing trace/proof emission infrastructure
4. Escalation notification is sent to the operator surface (dashboard/webhook)
5. The rejection includes: which check(s) failed, the manifest ID, the system_id, and the timestamp

### E.2 FLAG Escalation Path

When verdict is FLAG:

1. Intake proceeds with warning flag attached to the session
2. Warning is visible in the EVF intake UI and audit trail
3. Flagged sessions are surfaced in a "Substrate Warnings" dashboard view
4. No blocking — but downstream consumers (PRISM reports) can surface the flag

### E.3 Supabase Persistence

```sql
create table if not exists substrate_rejections (
  rejection_id    text primary key,
  manifest_hash   text not null,
  system_id       text not null,
  schema_id       text not null,
  verdict         text not null,         -- 'block' | 'flag'
  blocked_at      text,                  -- stage name
  stage_results   jsonb not null,        -- full array of StageResult
  evaluated_at    timestamptz not null,
  created_at      timestamptz default now()
);

create table if not exists substrate_integrity_tokens (
  token_id        text primary key,      -- the integrity_token value (UUIDv4)
  manifest_hash   text not null,
  system_id       text not null,
  verdict         text not null,
  expires_at      timestamptz not null,  -- TTL: 1 hour
  created_at      timestamptz default now()
);
```

---

## Section F — Open Questions for Amelie (Niti Logic)

These must be resolved before Engineering implementation begins:

1. **Field-ID mapper contract**: Will the field-ID mapper (WQ-UNI-3032/3034) accept an `integrity_token` as a required parameter? If yes, what format?

2. **EVF intake API**: Does `EVFIntakeEngine.begin_intake()` need to accept an optional `integrity_token` parameter, or should the token be verified at a separate check point?

3. **Epistemic access registry**: Does Niti's source registry expose the observation-capacity metadata needed for EA-002 and EA-003 checks, or does Kojie need to build that infrastructure in `runtime/substrate/`?

4. **Provenance chain format**: What format does Niti expect for provenance chains (EA-004)? Is there an existing schema we should align with, or is this greenfield?

5. **Staleness windows**: What are acceptable staleness thresholds per source type? (DF-003)

---

## Section G — Ownership and Constraints

| Concern | Owner | Constraint |
|---------|-------|------------|
| L1 gate module | Kojie | `runtime/substrate/gate.py` — no EVF internals access |
| Substrate schema definitions | Kojie | `runtime/substrate/schema.py` — additive only |
| Epistemic check implementation | Kojie | Requires `SourceRegistry` interface; implementation may depend on external systems |
| Field-ID mapper token acceptance | Niti Logic (Amelie) | Must accept `integrity_token` — pending question A |
| EVF intake entry contract | Niti Logic | Unchanged — L1 is a pre-gate wrapper, not an EVF modification |
| Supabase persistence tables | Kojie | New tables in migration |

---

## Attestation

```
wq_id: WQ-UNI-3062
phase: architect_design
contract_version: 1.0.0
attested_by: architect-harness
attested_at: 2026-04-27
design_contract_path: knowledge/wiki/design/l1_substrate_integrity_gate.md
sections_completed: [
  pipeline_position, validation_checks, field_id_integration,
  module_boundary, failure_escalation, open_questions
]
ip_boundary: Kojie — runtime/substrate/ (pre-EVF, pre-Niti)
ready_for_approval_gate: true
```
