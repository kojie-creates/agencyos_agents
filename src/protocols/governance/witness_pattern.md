# Witness — Architectural Meta-Invariant

**Governance weight:** binding on all project architecture decisions.
**Canonical elaboration:** `knowledge/wiki/witness.md`

---

## Declaration

Witness is the architectural meta-pattern governing this project. All features, tickets, contracts, and architectural decisions MUST preserve the tetrad:

```
DEED  →  WITNESS  →  TESTIMONY  →  ARBITER
```

The author of a claim is structurally prevented from being its final verifier. This is enforced by structure, not by policy or trust.

---

## The tetrad (reference)

| Primitive | Role |
|---|---|
| **Deed** | What is actually done |
| **Witness** | The mechanism requiring verification |
| **Testimony** | The evidence substrate |
| **Arbiter** | The structurally-separate examiner |

See `knowledge/wiki/witness.md` for full explanation, product expressions, and code mappings.

---

## Governance rules

**Rule 1 — Preservation under change.** Any proposed change that would allow the author of a claim to be its final verifier is a Witness violation and requires formal waiver through the architect phase of the lifecycle. The waiver must enumerate why the violation is unavoidable and what compensating structure preserves accountability.

**Rule 2 — Completeness of the tetrad.** Any new feature, module, or product that implements Deed + Witness without Testimony + Arbiter is incomplete. Architect phase must identify the corresponding Testimony substrate and Arbiter role before engineering begins.

**Rule 3 — Structural separation.** The Arbiter role — wherever expressed — MUST be structurally separate from the Deed-doer. Lane model enforces this at the producer/Lane D boundary. Runtime enforcement expresses it at the enforcement-gate/execution boundary. New modules must articulate where their Arbiter lives and how separation is enforced.

**Rule 4 — Naming.** When a module, ticket, or feature references any of the four primitives, use the canonical terms (Deed, Witness, Testimony, Arbiter) rather than ad-hoc synonyms. This preserves conceptual coherence across the codebase.

---

---
## Bounded-Time-Commit Claim (WQ-UNI-3012-D)

**Effective date:** 2026-04-27
**Governance weight:** binding on all Witness implementations.
**Canonical elaboration:** `knowledge/wiki/witness.md` (§ Bounded-Time-Commit)
**Design authority:** `knowledge/wiki/design/operational_reachability.md` (§4)

### Claim

For every governed action, Witness commits within a bounded time T that is specific to the action's velocity class:

| Velocity class | Latency bound |
|---|---|
| **SUB_SECOND** | Witness commits within **100ms** of the action's completion |
| **HUMAN_READABLE** | Witness commits within **5s** of the action's completion |
| **BATCH** | Witness commits within **60s** of the action's completion |

If Witness cannot commit within T for a given action, the action is either queued (QUEUE_WITH_BACKPRESSURE) or blocked (REJECT_SATURATED) per the admission policy determined by the action's reversibility class. Witness does not silently drop actions.

### Self-witnessing

The bounded-time-commit is itself witnessed:

1. Every Witness log entry for a governed action carries `actual_witness_latency_ms` and `admission_policy_applied` in its payload (see `BandwidthWitnessMetadata` in `runtime/state/witness_bandwidth.py`).
2. The Arbiter primitive verifies that actual latency was within the policy-required bound.
3. If Witness was outside T and the admission policy was misapplied, the Arbiter rules the action invalid.
4. Latency bounds per velocity class are configurable per deployment via `DEFAULT_LATENCY_BOUNDS` in `runtime/state/witness_bandwidth.py`.

### Tetrad impact

| Primitive | Current assumption | Amended contract |
|---|---|---|
| **Deed** | Happens, Witness observes | Happens within governance throughput constraints |
| **Witness** | Unbounded observation time | Commits within T per decision class |
| **Testimony** | Evidence substrate is produced | Evidence includes bandwidth metadata + latency claim |
| **Arbiter** | Examines testimony against claim | Verifies latency was within policy. Can rule action invalid if Witness was outside T and admission policy was misapplied. |

### Governance rule impact

All four Witness governance rules were verified architect-pass-through for this claim:

| Rule | Impact | Verdict |
|---|---|---|
| **Rule 1 — Preservation under change** | Author of latency claim (Witness) is not final verifier (Arbiter). No Witness violation. | PASS |
| **Rule 2 — Completeness of tetrad** | All four primitives explicitly amended. Tetrad complete. | PASS |
| **Rule 3 — Structural separation** | Arbiter remains structurally separate from Deed-doer. Witness measures self-latency but Arbiter verifies it. | PASS |
| **Rule 4 — Naming** | All canonical terms used. No ad-hoc synonyms. | PASS |

---

## Cross-references

Related governance invariants that express parts of Witness:

- `context/governance/authority_legitimacy_contract.md` — Witness mechanism at the authority boundary
- `context/governance/admissibility_schema.md` — Testimony admissibility rules
- `context/governance/validation_authority.md` — Arbiter's authority to verify
- `context/governance/non_authoritative_elimination.md` — Witness refusal of unverified claims
- `context/governance/verification_contract.md` — Arbiter examination protocol
- `context/governance/bridge_packet.md` — Testimony format between boundaries
- `context/schemas/commit_attestation_schema_v0_1.md` — Witness attestation schema

Producer and verifier role contracts:

- `team/harness_prompts/lane_A.md` — producer lane (implements Deed + initial Witness)
- `team/harness_prompts/lane_B.md` — producer lane (same)
- `team/harness_prompts/lane_C.md` — producer lane (same)
- `team/harness_prompts/lane_D.md` — Arbiter lane (QA + RTK + Closure)

---

## Amendment procedure

This file is a governance contract. Amendments require:

1. A ticket at architect phase with explicit reference to this file
2. Impact analysis across the four governance rules above
3. Approval gate pass before engineering applies changes
4. Update to `knowledge/wiki/witness.md` in the same change

Minor editorial updates (typo fixes, link corrections) may be applied without a ticket, but MUST be logged in git commit messages with a note of what changed and why.

---

## Origin

Named 2026-04-18 in the session recorded at Claude memory `project_witness_pattern.md`. The pattern predates the name — this document captures the naming and codifies its governance weight going forward.
