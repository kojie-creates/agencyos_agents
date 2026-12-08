# WQ-UNI-3274 — Cross-Layer Evidence Schema and Sync Protocol

Stage: architect (structural_design). Cluster: 5d. Gate: structural_sanity.
Status: design only. No implementation in this packet.

## 1. Problem Statement

OBEXGATE deployment topology spans four layers (Local, LAN, Enterprise,
Regulatory Discovery). Each emits evidence today in layer-specific shapes,
with no shared envelope, no canonical chain-of-custody, and no defined
behavior when two layers disagree or one is offline. Without a shared
evidence envelope and sync protocol the upper Sovereignty Stack nodes
(Liability, Negotiation, Memory) cannot be built on a stable substrate.
This design defines the envelope, the sync topology, and the conflict /
backfill semantics — not the wire transport implementation.

## 2. Receipt Envelope Schema

Canonical envelope every layer MUST emit. Field-level requirements:

| Field | Type | Required | Source Layer | Validation |
|---|---|---|---|---|
| envelope_id | UUIDv7 | yes | emitter | monotonic, unique per tenant |
| envelope_version | semver string | yes | emitter | matches supported registry |
| tenant_id | string | yes | emitter | non-empty, matches sovereignty scope |
| layer | enum(local, lan, enterprise, regulatory_discovery) | yes | emitter | one of the four |
| emitter_id | string | yes | emitter | stable per node; registered |
| emitted_at | RFC3339 UTC | yes | emitter | within ±60s of time_source_authority |
| received_at | RFC3339 UTC | yes | receiver | set by upstream receiver only |
| event_kind | enum | yes | emitter | governance, decision, exception, attestation, remediation, conflict, ack |
| subject_ref | typed_pointer | yes | emitter | see §2.1 |
| evidence_refs | list[evidence_ref] | yes (may be empty) | emitter | each entry validated per §2.2 |
| chain_of_custody | list[custody_hop] | yes | shared | see §3 |
| payload | object (layer-typed) | yes | emitter | discriminated by `layer` per §4 |
| payload_hash | sha256 hex | yes | emitter | hash of canonical-JSON(payload) |
| envelope_hash | sha256 hex | yes | emitter | hash of canonical envelope minus this field |
| signatures | list[signature] | conditional | emitter / hops | required at Enterprise and above |
| regulatory_attention | enum(none, watch, flagged, escalated) | yes | shared | see §7 |
| correlation_id | string | yes | emitter | links related envelopes (workflow scope) |
| supersedes | envelope_id or null | no | emitter | for amendments — never silent overwrite |
| gap_marker | enum(none, missing, late, partial) | yes | shared | see §9 |

### 2.1 subject_ref (typed pointer)

```
{ type: "model_run" | "deed" | "decision" | "data_asset" | "actor",
  id: string,
  uri: string (sovereignty-scoped),
  integrity: { algo: "sha256", hash: hex } }
```

### 2.2 evidence_ref (typed pointer + integrity hash)

```
{ kind: "log" | "trace" | "artifact" | "receipt" | "external",
  uri: string,
  algo: "sha256",
  hash: hex,
  size_bytes: int,
  retrieval_layer: enum(local, lan, enterprise, regulatory_discovery),
  fetch_policy: enum(eager, lazy, sealed) }
```

`sealed` means the bytes never leave the emitting sovereignty; only the
hash and metadata propagate. This is the default for Local-tier evidence.

## 3. Chain-of-Custody Fields

Every hop (emit, relay, store, replay) appends one `custody_hop` row.
Custody is append-only. Hops are never rewritten on backfill — only
appended with a `late=true` marker.

| Field | Type | Required | Source | Validation |
|---|---|---|---|---|
| hop_index | int | yes | hop | monotonically increasing from 0 |
| actor_id | string | yes | hop | matches GovernanceEventContract actor_id rules |
| node_id | string | yes | hop | physical/logical node identifier |
| layer | enum | yes | hop | layer of the hop |
| received_at | RFC3339 UTC | yes | hop | time_source_authority-anchored |
| forwarded_at | RFC3339 UTC | conditional | hop | required if not terminal |
| transport | enum(push, pull, replay, backfill) | yes | hop | see §5 |
| prev_envelope_hash | sha256 hex | yes | hop | hash observed on receipt |
| post_envelope_hash | sha256 hex | yes | hop | hash after this hop's annotations |
| signature | detached signature | conditional | hop | required at Enterprise/Regulatory hops |
| late | bool | yes | hop | true if received after backfill window opened |

Mutation rule: only the `chain_of_custody` array and `regulatory_attention`
field may be appended/promoted in-place. All other fields are immutable
post-emission; corrections use `supersedes`.

## 4. Layer Payload Contracts

`payload` is discriminated by `layer`. Each layer defines a closed schema.

### 4.1 Local

Purpose: capture device-local AI activity with sovereignty-preserving
sealed evidence by default.

| Field | Type | Required | Notes |
|---|---|---|---|
| device_fingerprint | string | yes | stable per device, tenant-scoped |
| capture_mode | enum(passive, instrumented) | yes | |
| local_policy_decision | enum(allow, warn, block, hold) | yes | OBEXGATE local verdict |
| sealed_evidence | bool | yes | true → bytes stay local |
| user_ack | object or null | conditional | required for `hold` |

### 4.2 LAN

Purpose: aggregate Local emissions across a sovereign network segment;
add cross-device correlation.

| Field | Type | Required | Notes |
|---|---|---|---|
| segment_id | string | yes | LAN sovereignty scope |
| device_set | list[device_fingerprint] | yes | devices contributing |
| correlation_window | { start, end } RFC3339 | yes | |
| aggregation_kind | enum(count, sequence, conflict) | yes | |
| upstream_filter | object | yes | redaction applied before Enterprise hop |

### 4.3 Enterprise

Purpose: policy-bearing decisions, signed; the first layer where
signatures are mandatory.

| Field | Type | Required | Notes |
|---|---|---|---|
| policy_ref | typed_pointer | yes | which policy adjudicated |
| decision | enum(allow, warn, block, hold, defer) | yes | |
| invariant_refs | list[string] | yes | OBEXGATE invariants triggered |
| signer_id | string | yes | enterprise signing key id |
| escalation_target | enum(none, regulatory_discovery, human) | yes | |
| attribution | { actor_id, role, authority_chain } | yes | |

### 4.4 Regulatory Discovery

Purpose: project evidence to a regulator-accessible projection. Read-mostly
from below; minimal new fact emission of its own.

| Field | Type | Required | Notes |
|---|---|---|---|
| jurisdiction | ISO 3166 / region code | yes | |
| framework_refs | list[string] | yes | e.g. eu_ai_act_art_26 |
| disclosure_class | enum(public, regulator_only, sealed) | yes | |
| retention_policy_ref | string | yes | links to retention authority |
| projection_of | list[envelope_id] | yes | source envelopes summarised |
| redaction_manifest | object | yes | what was withheld and why |

## 5. Sync Topology

Direction is upward by default (Local → LAN → Enterprise → Regulatory
Discovery). Downward flow is restricted to acknowledgments, supersede
notices, and `regulatory_attention` promotions.

Per-pair matrix (rows = source, cols = destination):

| From \ To | Local | LAN | Enterprise | Reg. Discovery |
|---|---|---|---|---|
| Local | n/a | push (primary), pull (backfill) | (none direct) | (none direct) |
| LAN | ack/pull only | n/a | push (primary), pull (backfill) | (none direct) |
| Enterprise | ack only | ack/supersede only | n/a | push (primary), pull (audit) |
| Reg. Discovery | none | none | ack + reg_attention promote | n/a |

Rules:
- Cross-layer skips (e.g. Local → Enterprise direct) are forbidden in
  steady state; permitted only in backfill mode with explicit
  `transport=backfill` custody hops naming each skipped layer as
  `skipped=true`.
- Hybrid mode = push for live envelopes, pull for backfill; this is the
  default operating mode at every pair.
- Push retries: exponential backoff, capped; after cap, emitter marks
  `gap_marker=late` and switches to pull-pending.

## 6. Conflict Resolution Rules

Trigger: two envelopes with the same `correlation_id` and overlapping
`subject_ref.id` arrive at a layer with semantically incompatible
`payload.decision` or `regulatory_attention`.

Default semantics: **never silently drop**. Always emit a `conflict`
envelope (event_kind=conflict) referencing both sides via `supersedes`-style
back-pointers in payload.

Decision matrix:

| Conflict Class | Resolution | Loser Fate |
|---|---|---|
| Same layer, same emitter, same timestamp | last-writer-wins by envelope_id sort | losing envelope retained, marked `superseded_by` |
| Same layer, different emitters | quarantine both, emit conflict envelope, escalate to next layer up | both retained |
| Cross-layer, upper disagrees with lower | upper wins for decision-of-record; lower retained as evidence | lower retained, not deleted |
| Cross-layer, lower has stronger evidence | quarantine upper, emit conflict, require Enterprise re-adjudication | both retained |
| Signature mismatch | reject and quarantine; emit conflict with cause=signature_invalid | offending envelope retained in quarantine bucket |

Quarantine is a first-class state, not a delete. Quarantined envelopes
remain queryable and counted against gap metrics.

## 7. regulatory_attention Propagation

State machine, monotonic upward only within a `correlation_id`:

```
none → watch → flagged → escalated
```

Rules:
- A lower layer MAY raise the level; it MAY NOT lower it.
- A Regulatory Discovery layer MAY downgrade only via a signed `decision`
  envelope with `event_kind=decision` and explicit reason; the historical
  envelopes retain their higher level (downgrade applies prospectively).
- Promotion triggers a downward ack to every layer that emitted under
  this correlation_id so they can attach the new attention level to
  subsequent emissions.
- Escalation to `escalated` is sticky for the correlation_id lifetime
  and forces Regulatory Discovery projection.

## 8. Backfill Protocol

State machine for an offline layer rejoining:

```
offline → reconnecting → reconciling → acking → live
```

Steps:
1. **offline** — emitter buffers envelopes locally with `gap_marker=missing`
   on any expected but unreceived upstream acks.
2. **reconnecting** — emitter handshakes with upstream, exchanges
   `last_known_envelope_id` per `correlation_id` set.
3. **reconciling** — emitter pushes buffered envelopes with
   `transport=backfill` custody hop and `late=true`. Upstream applies
   conflict rules in §6 against any envelopes already present.
4. **acking** — upstream returns per-envelope acks (accepted, conflict,
   quarantined). Emitter records acks in custody chain.
5. **live** — only after all buffered envelopes are acked. Transition
   emits a `gap_marker=none` synthetic envelope (event_kind=ack)
   closing the gap window.

Backfill window: bounded by retention policy of receiving layer. Beyond
the window, envelopes are accepted but marked `gap_marker=late` and
`out_of_window=true` and excluded from primary projection (still retained
for audit).

## 9. Failure Modes + Observability Hooks

| Failure Mode | Detection | Hook |
|---|---|---|
| Envelope hash mismatch on hop receipt | hop validation | metric `envelope.hash_mismatch{layer,emitter}`; quarantine |
| Signature missing at Enterprise+ | hop validation | metric `envelope.signature_missing`; reject |
| Clock skew >60s vs time_source_authority | emit-time validation | metric `envelope.clock_skew`; warn, accept with marker |
| Missing expected envelope (correlation gap) | receiver gap scan | metric `envelope.gap{layer}`; raise `gap_marker=missing` |
| regulatory_attention downgrade attempted by non-RD | state-machine check | reject, emit conflict |
| Conflict envelope rate spike | aggregator | metric `envelope.conflict_rate`; PRISM signal |
| Backfill window exceeded | reconciliation step | metric `envelope.late_out_of_window`; audit-only retention |
| Sealed evidence requested across sovereignty | fetch_policy=sealed enforcement | reject, emit conflict with cause=sovereignty_violation |

Every hook MUST be addressable by `(tenant_id, layer, correlation_id)`
for slicing.

## 10. REQ Traceability

| PS Scope Bullet | Design Section |
|---|---|
| receipt envelope fields (canonical schema) | §2 |
| evidence refs (typed pointers + integrity hashes) | §2.2 |
| layer-specific payloads (Local) | §4.1 |
| layer-specific payloads (LAN) | §4.2 |
| layer-specific payloads (Enterprise) | §4.3 |
| layer-specific payloads (Regulatory Discovery) | §4.4 |
| chain-of-custody fields | §3 |
| conflict reports | §6 |
| regulatory_attention propagation | §7 |
| gap handling (missing/late evidence) | §2 (gap_marker), §8, §9 |
| sync topology (push, pull, hybrid; per layer) | §5 |
| conflict resolution semantics | §6 |
| backfill protocol | §8 |

## 11. Out of Scope (Explicit)

- Wire-format/transport implementation (gRPC vs HTTP vs message bus).
- Storage backend selection (Supabase vs Postgres vs object store) per
  layer.
- Key management and rotation for signatures (defer to existing
  credential_resolver in runtime/compliance/invariant/transports/).
- UI surface for conflict review (separate dashboard ticket).
- Cross-jurisdiction roaming (Sovereignty Stack node above Enterprise →
  Regulatory Discovery — out of scope until topology layer 4 exists).
- Schema migration tooling for envelope_version bumps.
- Retention policy authoring (only retention_policy_ref is in scope).
- Continuity Layer naming/packaging (referenced in MEMORY but separate
  product surface).

## 12. Open Questions for Engineering

1. Should `envelope_id` be UUIDv7 (time-sortable, our preference) or
   ULID? Confirm before implementation; affects index strategy.
2. Canonical-JSON algorithm: RFC 8785 JCS, or a project-local
   determinstic serializer? Affects hash compatibility with any external
   verifier.
3. Where does `time_source_authority` live for Local-tier nodes that
   may be offline at emission time? Fallback policy needed.
4. Does Regulatory Discovery's `redaction_manifest` need cryptographic
   proof of redaction (zero-knowledge or commitment scheme), or is a
   signed manifest sufficient for MVP?
5. Quarantine bucket: per-layer or central? Affects sovereignty story.
6. Should LAN-tier `upstream_filter` redactions be expressed as a
   declarative policy ref (linked to framework_library) or inlined per
   envelope?
7. Backfill window default: 24h, 7d, or per-tenant configurable?
8. Signature scheme at Enterprise+: Ed25519 detached, COSE_Sign1, or
   JWS? Affects regulator-side verifier requirements.
9. Does `supersedes` need to be a list (multi-source amendments) or
   strictly single-parent? Currently modeled as single.
10. Conflict envelopes themselves: can they conflict? Define recursion
    cap or forbid.
