# Competitive Brief — OBEXGATE vs SITG Cryptographic Transformation Model

**Date:** 2026-04-18
**Source material:** SITG Consulting "Cryptographic Transformation and Modernisation" v6.0, March 2026, Brian Couzens. Levels 0–5 / 36-month roadmap.
**Related tickets:** WQ-UNI-277 (CBOM generator), WQ-UNI-278 (wave orchestrator), WQ-UNI-279 (vendor crypto attestation).

## The short version

SITG is not a competitor. They sell a **consulting programme methodology** for cryptographic transformation. We sell **runtime infrastructure** that produces the outcome their programme is trying to achieve. On any engagement SITG runs, our system would be one of the technical substrates inside their framework — or a reason their framework closes faster.

That said, their framework is well-constructed and their vocabulary is enterprise-native in a way ours is not yet. There is real alignment on principles ("gated not phased," "evidence as output, not documentation as afterthought") and three concrete capabilities they describe that we have not yet built as first-class surfaces. Those are the actionable takeaways.

## What they're right about

**Gated, not phased.** Every one of their six gates (mandate → CBOM → architecture → vendor → go-live → BAU handover) has a "no progress without sign-off" property. That's exactly our six-stage ticket lifecycle (PS → architect → engineering → QA → RTK → closure) and our enforcement-gate state machine. We agree at the principle level; we just named it differently.

**Evidence as output, not documentation as afterthought.** Their Level 5 (eight evidence categories) is the same instinct as our CI-enforced audit-completeness invariant (WQ-UNI-185). "If you cannot operate it and prove it, you do not control it" is a sentence we could put on our marketing page without modification.

**HNDL as a live imperative, not a 2035 problem.** Our WQ-UNI-020 (HNDL Risk Enforcement, closed) ships the enforcement path. Their deck explains why a board should care. Complementary.

**Partial migration is not migration.** Their "scope failure" framing — algorithm replacement without key generation, entropy, certificate lifecycle, protocol negotiation — maps to our CBOM ticket cluster (WQ-UNI-070 bind token HMAC, 076 crypto compliance binding, 115 deprecation engine, 116–120 CBOM remediation). We've been doing the real work their deck warns programmes not to skip.

## What OBEXGATE brings that SITG's model doesn't

**1. Runtime enforcement vs programme governance.**
SITG's six gates are programme checkpoints — humans sign off, phases begin and end. Our six gates are *runtime invariants* — the system refuses to execute an action that fails them, at the instant the action binds. SITG gate 5 says "no production without sign-off." We say "the production action literally cannot leave the boundary without a cleared dispatch token." Different layer, same principle, enforced mechanically rather than procedurally.

**2. Consequence ownership as a runtime check.**
SITG's model has accountabilities at Level 0 (executive board view). We have a structural invariant (WQ-UNI-176, 177, 183) that refuses to let a blocked or allowed action exit the system without a named human who holds the consequence attached as an artefact. Not an org chart entry — a runtime field. This is governance SITG's programme model would document; ours is live.

**3. Bind-time admissibility + BLOCKED_WITH_PATH.**
Our fourth enforcement state (blocked with a deterministic remediation pathway) is not in their deck. Their programme produces "architecture approved / vendor assessed / interop tested" gates; our runtime produces "allowed / blocked / blocked-with-remediation-path / exception-active / blocked-exception" outcomes per action. Those are operational surfaces they'd need our runtime (or equivalent) to produce.

**4. Temporal re-evaluation and never-exceptionable invariants.**
Their 36-month roadmap acknowledges time as a scheduling dimension. Our invariant model treats authority as having a half-life — WQ-UNI-182 (temporal re-evaluation: expiry, drift) + WQ-UNI-184 (Tier-1 never-exceptionable controls). Programmes can schedule; our runtime can enforce that yesterday's authorization stopped being valid at 09:00 today.

## Where we should be humble (three things SITG has that we don't)

**1. CBOM as a first-class machine-readable surface.**
SITG's L3 leads with "Automated Inventory & CBOM." Our CBOM work (WQ-UNI-070, 076, 115–120) is *remediation-driven* — we fix individual CBOM findings one at a time. We do not have a runtime CBOM **generator** that produces a machine-readable cryptographic inventory on demand. For an enterprise crypto buyer who starts the conversation with "show me your CBOM," we would have to hand-assemble it today. This is a real gap.

**2. Wave-based migration orchestration.**
Their Level 1 is built around wave sequencing — risk-first, atomic per wave, rollback-tested before transition. Our shadow-mode / shadow-graduation (WQ-UNI-167 closed) is the right primitive, but we don't have a wave orchestrator on top of it that sequences controls by risk tier and tracks per-wave closure evidence. This would be a layer above our existing enforcement.

**3. Vendor / supply-chain cryptographic attestation (their Gate 4).**
"Each critical vendor assessed. PQC certifications verified. Contractual assurance confirmed." We have no vendor/supply-chain crypto attestation surface. Our boundary contract (WQ-UNI-235) says "OBEXGATE provides / customer owns" — it does not extend to customer's vendors. This is a real enterprise ask we would currently answer with "that's your procurement process, not our runtime."

## Positioning — how to talk about SITG to a prospect

"SITG's model is a well-built consulting framework for running a cryptographic transformation programme. It tells the board what has to be true at each gate. It does not ship the thing that makes it true.

Our runtime is that thing. We produce the evidence that closes their Gate 2 (CBOM + risk triage), enforce the invariants that make their Gate 5 (go-live) real rather than signed, and continuously produce the evidence their Level 5 requires. On any engagement they run, we would expect to be one of the substrates that makes their programme finish on time and pass its audit.

Where they describe a 36-month programme, we describe the runtime layer that programme cannot build on its own. The honest answer to a procurement team asking 'do I need both?' is: you need a programme and you need a runtime. SITG sells you the first. We sell you the second. Neither replaces the other."

## Three actions

1. **CBOM generator** — a runtime surface that emits a machine-readable cryptographic inventory on demand — pulling from our existing crypto ticket cluster. Closes the enterprise-buyer "show me your CBOM" conversation. Tracked as **WQ-UNI-277**.
2. **Wave orchestrator** — a layer on top of `shadow_mode.py` + `shadow_graduation.py` that sequences controls into risk-prioritized waves, tracks per-wave entry/exit evidence, and verifies rollback readiness before a wave commits. Tracked as **WQ-UNI-278**.
3. **Vendor crypto attestation** — a surface that records a vendor's cryptographic posture (certifications, algorithms in use, contractual obligations) as evidence inside our boundary contract. Tracked as **WQ-UNI-279**.

All three map to enterprise asks we will hear from any crypto-transformation buyer.
