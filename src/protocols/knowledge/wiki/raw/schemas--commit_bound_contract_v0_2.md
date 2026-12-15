# InnerLight Commit-Bound Contract
**Draft v0.2 — Canonical source for WQ-067, WQ-068, WQ-069**

---

## Governing Invariant

Only states that satisfy admissibility at time `t` are members of the realizable commit set.

If a state is inadmissible at time `t`, it must be:
1. **Non-executable** — it cannot run, dispatch, or mutate canonical state
2. **Non-influential** — it cannot shape routing, scoring, ranking, or optimization
3. **Non-realizable** — it cannot exist as a member of the reachable commit set

All three are first-class requirements. A system that blocks execution but permits influence has not enforced the invariant.

---

## State Classes

The system distinguishes four state classes. Each has strict boundaries on what it may do.

**`signal_state`** — observed or inferred from input, scoring, or interpretation. Informational only. May be observed, scored, and compared. May not mutate canonical state, imply authority, or imply commit eligibility.

**`candidate_state`** — has entered admissibility evaluation. Provisional. May be checked for validity and rejected. May not participate in execution or persist as a valid path if ruled inadmissible.

Candidate lifecycle rule: a candidate must either promote to `committed_state` or be rejected within a bounded evaluation window. A candidate that exceeds the window must be re-resolved against the current canonical state or expelled. Candidates are not a holding zone.

**`canonical_state`** — the currently authoritative system state at time `t`. The only state against which admissibility may be resolved. Must be current, authoritative, revocation-aware, and mutation-protected. Canonical state is not inferred from signal activity. It is the present truth surface the system acts from.

**`committed_state`** — a transition that has passed admissibility and become realizable at commit. The only class that may execute, dispatch, mutate system truth, or produce durable downstream effects.

---

## Canonical State vs Signal State

The system must preserve strict separation between what is sensed and what is true.

Signal state may indicate pressure, preference, detected structure, or possible movement. None of these create commit eligibility. Only canonical state may anchor admissibility.

---

## Resolution-Time Binding

Admissibility is resolved against what is true now, not what was true when the state first formed.

A state that appeared admissible earlier may become inadmissible at commit if canonical state changed, authority changed, revocation occurred, causal validity degraded, or required conditions are no longer true.

Formation does not grant realizability. Only resolution at time `t` can do that.

---

## Admissibility Conditions

For a candidate state to become realizable at commit, all of the following must hold at time `t`.

**1. Authority Validity** — The state must be authorized under the currently active authority model. If authority is absent, stale, ambiguous, or revoked, the state is inadmissible.

**2. Causal Provenance** — The transition must have a traceable origin through known system states. The system must be able to say where this state came from through a chain of identifiable prior states.

**3. Causal Integrity** — No step in the causal chain has been invalidated by subsequent canonical changes, revocations, or authority shifts. A traceable origin is not sufficient if the path has been broken.

**4. Mutation Legality** — The proposed transition must be allowed to mutate canonical state. If it would create a state change outside the allowed mutation surface — directly, indirectly, through delegation, or through shadow influence — it is inadmissible.

**5. Revocation Clearance** — No active revocation applies to the authority, causal path, or conditions supporting this transition. See Revocation Invariant below.

**6. Time-of-Resolution Consistency** — All admissibility checks must resolve against the same effective time `t`. No state may pass admissibility by combining old authority with new signal, stale routing with current canonical views, or any partial time binding.

---

## Revocation Invariant

Revocation is not a condition nested inside admissibility. It is a system invariant with its own enforcement requirements.

**Propagation rule:** Revocation must propagate to all active evaluation pipelines within the same resolution window. A candidate under evaluation must see revocation events that occur during its evaluation.

**Atomicity rule:** A commit cannot finalize if a revocation event occurred between the start of admissibility checking and the commit point. The resolution window must be revocation-consistent.

**Visibility rule:** Revocation is not eventually consistent. It must be visible at `t` or the commit surface is unsound. If the system cannot confirm revocation visibility at resolution time, the commit is inadmissible by default.

---

## Enforcement Levels

The contract distinguishes three enforcement levels. Each is necessary. Each is distinct.

**Rejection** is a decision. A candidate was evaluated and found inadmissible. It is an event in the evaluation pipeline.

**Blocking** is an enforcement action. A state is prevented from executing. It is a gate behavior.

**Unrealizability** is a state-space property. The state is removed from the set of reachable commit paths. It is not a blocked member of the realizable set — it is a non-member.

The contract requires that inadmissible states reach unrealizability, not merely blocking. Anything that stops at blocking without reaching unrealizability is a contract violation, because the shadow path problem remains: a blocked state that still exists as a reachable path can still influence the system.

Inadmissible states are not members of the reachable commit set and must not be representable as latent commit candidates.

---

## Non-Bypassability

The execution boundary must be structurally non-bypassable.

**Boundary placement:** The gate must sit before execution, dispatch, canonical mutation, and durable downstream effect. A gate that fires after any of these is not a real execution boundary.

**Gate monopoly:** No alternate execution path may exist outside the admissibility gate. No component may self-authorize, infer commit permission, mutate around the gate, or create a valid parallel path. All realizable commit transitions pass through the same authority surface.

**Full mutation encapsulation:** All canonical mutation must be enclosed by the commit boundary. If any subsystem can mutate truth outside the gate, non-bypassability fails.

---

## Non-Participation

Inadmissible states must not continue shaping the system after inadmissibility is determined.

They must not influence routing, ranking, scoring, or optimization. They must not create pressure toward eventual realization. They must not re-enter as latent valid candidates.

This closes the shadow path problem. A blocked state that still influences the system is still present as a hidden path. Non-executable is not enough. Inadmissible states must also be non-influential.

---

## Commit Semantics

A state is commit-realizable iff it satisfies all admissibility conditions at time `t` under a single consistent canonical state, with no active revocation, no invalidated causal chain, no illegal mutation, no alternate execution path, and no residual influence path.

If any condition fails, the state is not a committed candidate. It may be observed, logged, or analyzed, but it may not exist as a realizable commit state.

---

## Failure Modes

**Late Blocking** — Execution path exists, system blocks at the end. Failure: inadmissible state already participated.

**Shadow Influence** — State cannot execute but still biases routing or scoring. Failure: non-participation not enforced.

**Stale Authority** — State passes using outdated authority or outdated canonical assumptions. Failure: no resolution-time binding.

**Signal-State Collapse** — Detected or inferred state treated as canonical truth. Failure: `signal_state` and `canonical_state` not separated.

**Mutation Escape** — Canonical mutation occurs outside the gated authority surface. Failure: no gate monopoly, no full mutation encapsulation.

**Revocation Blindness** — Commit finalizes without seeing a revocation that occurred during evaluation. Failure: revocation invariant not enforced.

---

## Contract Sentence

Only states that are causally valid, currently authorized, revocation-clear, and mutation-legal at time `t` are members of the realizable commit set. All others must be non-executable, non-influential, and non-realizable.
