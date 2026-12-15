# WQ-UNI-3279 — Regulatory Discovery Gate: Runtime Implementation Path

Stage: architect (structural_design)
Cluster: 5d
Gate target: structural_sanity
Author: architect role
Status: DESIGN ONLY — no code, no runtime/context/dashboard mutations

---

## 1. Problem statement

The Regulatory Discovery Gate contract defines WHAT the gate must determine
(applicable regulatory regimes for a given workflow/intake) but does not
specify HOW the runtime implements it. This document fixes the implementation
PATH: placement in the runtime topology, classifier shape, distribution of
regulatory packs, intake question contract, multi-jurisdiction precedence,
cache/fallback semantics, override-audit shape, required UI surfaces, and
the per-release CI/CD artifact.

The deliverable is a structural decision document. It does not implement,
does not validate, and does not modify any production module. It tells
Engineering exactly which layer owns the gate and what constraints must be
honoured.

The Regulatory Discovery Gate exists upstream of the OBEXGATE three-layer
sequence (Assess / Enforce / Explain → EVF / InnerLight / PRISM). It feeds
EVF the regime list that the assessment must be scoped against. Mis-scoping
here invalidates everything downstream — therefore the gate must be
deterministic, auditable, and offline-capable.

Existing assets the path must NOT duplicate:
- `runtime/compliance/jurisdiction_compliance.py` (WQ-385 jurisdiction state store)
- `runtime/compliance/framework_applicability_rules.py` (rule engine)
- `runtime/compliance/jurisdiction_conflict_engine.py` (WQ-UNI-057 conflict resolution)
- `runtime/compliance/regulatory_drift.py` (drift detection)
- `runtime/compliance/update_orchestrator.py` (orchestration)
- Per-regime modules: `eu_ai_act/`, `brazil/`, `us_financial/`, `global_standards/`, `iso_42001/`, etc.

The gate composes these — it does not replace them.

---

## 2. Placement decision — microservice vs plugin

### REQ-2 placement criteria

| Criterion | Microservice | In-process plugin (recommended) |
|---|---|---|
| Latency budget (gate runs before every EVF intake) | extra hop, ≥20ms | in-proc, <2ms |
| Offline / air-gapped tenants (Lisa on-prem, IDA topology) | requires sidecar deploy | ships with runtime image |
| Reuse of existing `runtime/compliance/*` modules | RPC wrapper required | direct import |
| Independent scaling vs runtime | yes (pro) | coupled (con) |
| Independent versioning of regulatory packs | yes (pro) | resolved by pack-distribution channel (§4-§5) below |
| Multi-tenant isolation | service-level | per-request scope in handler |
| CI surface | extra repo/pipeline | one repo, one pipeline |
| Failure blast radius | request-degraded if down | bounded by gate timeout |
| Witness/tetrad alignment | author≠verifier already satisfied by handoff to EVF | same |

**Recommendation: in-process plugin** under
`runtime/regulatory_discovery/` (new package), exposed via a single
synchronous entrypoint `classify(intake_signal) -> JurisdictionSet` and a
side-channel async pack-update worker.

Rationale:
1. Air-gapped / on-prem deployment (per `project_obexgate_deployment_topology.md`)
   is a launch-customer constraint. A microservice forces a second deployable
   into Lisa's on-prem footprint with its own auth + TLS + observability.
2. The gate is on the critical path of every intake. Network hop is wasted
   latency for a deterministic-classifier workload.
3. The pack-distribution layer (§4) provides the independent-versioning
   benefit that microservice deployment would otherwise be the only way to get.
4. Existing `runtime/compliance/*` modules are already in-process; an RPC
   wrapper would be a regression.

**Out-of-scope alternative left open:** if the classifier later grows an
ML component (§3) requiring GPU isolation, that single subcomponent may be
extracted to a sidecar without re-platforming the gate.

---

## 3. Classifier strategy

### REQ-3 classifier table

| Aspect | Decision | Rationale |
|---|---|---|
| Primary mode | Rule-based, deterministic | Auditability + offline operation + reproducibility |
| Secondary mode | Hybrid (rule-based + optional ML hint) | ML produces SUGGESTIONS, not bindings; rules remain authoritative |
| Tertiary mode | Pure ML | REJECTED — non-deterministic, fails audit-grade override logging |
| New-jurisdiction addition | New regulatory pack (§4) registered via `register_pack()`; rules co-located | No core code change to add a regime |
| Rule expression | Declarative predicates over intake fields (jurisdiction, sector, data_class, deployment_model, user_population) | Matches `framework_applicability_rules.py` pattern |
| ML hint surface | Optional confidence score attached to candidate pack; never alone-sufficient to add a regime | Sales/UX assist only |
| Tie-break / overlap | Defer to §7 precedence rules | Single resolution path |

The classifier is a pure function of `(intake_signal, registered_packs)`.
Determinism is a hard contract: re-running with identical inputs MUST
produce identical regime set + ordering.

---

## 4. Regulatory pack model

### 4.1 Pack schema (logical)

```
RegulatoryPack {
  pack_id:           string  # e.g. "eu-ai-act"
  pack_version:      semver  # e.g. "2026.04.23+art52"
  schema_version:    semver  # pack-schema compat marker
  jurisdiction:      string  # "EU" | "UK" | "US-CA" | "BR" | ...
  regime_family:     string  # "ai" | "data_protection" | "financial" | ...
  effective_from:    iso8601 date
  effective_until:   iso8601 date | null
  applicability_rules: [Predicate]   # see §3
  precedence_hints:  PrecedenceBlock # see §7
  controls_ref:      string          # pointer into runtime/compliance/<regime>/
  signature:         detached_sig    # see §5
  provenance:        { source_url, author, published_at }
}
```

Packs are data, not code. The `controls_ref` is a stable identifier that
resolves to existing in-tree compliance modules — packs do not ship
executable rule code in v1.

### 4.2 Distribution channel

Bundled-first, pull-update second, streamed never (v1):
- **Bundled:** each runtime release ships a frozen pack set in
  `runtime/regulatory_discovery/packs/` (read-only). This guarantees offline
  installs work day 1.
- **Pull-update:** the update worker may fetch newer packs from a signed
  pack registry (see §5). Pulled packs land in a cache dir
  (`runtime_state/regulatory_packs/`), never overwriting bundled.
- **Streamed (rejected v1):** per-request fetch is incompatible with offline
  tenants and adds per-request latency variance.

Resolution order at classify time: cache (if fresh) → bundled.

---

## 5. Update channel design

| Field | Decision |
|---|---|
| Cadence | Pull every 24h (configurable), jittered |
| Trigger | Scheduled worker + on-demand admin endpoint |
| Transport | HTTPS to pack registry (Niti or Kojie-hosted) |
| Auth | Mutual TLS + bearer token per tenant |
| Signature | Detached ed25519 signature per pack; public key shipped in runtime image |
| Verification | Signature MUST verify before pack is admitted to cache; failed verify → quarantine + alert |
| Rollback | Cache retains prior 3 versions; admin can pin a version |
| Staleness alarm | If newest cached pack > N days old (default 30) emit `regulatory_pack_stale` event |

Air-gapped tenants run with pull disabled; rely on bundled-only and manual
import via signed pack file. Manual-import path uses identical signature
check.

---

## 6. Intake question contract

The classifier consumes a typed `IntakeSignal`. Fields below are the
MINIMUM set the gate requires; EVF intake may collect more for downstream
use.

| Field | Type | Required | Source |
|---|---|---|---|
| `tenant_jurisdiction` | ISO 3166-1/-2 string | yes | tenant config |
| `data_subject_jurisdictions` | list[ISO] | yes | intake question |
| `deployment_jurisdictions` | list[ISO] | yes | intake question |
| `sector` | enum (health/finance/public/edu/other) | yes | intake question |
| `data_classes` | list (personal/special_category/financial/health/biometric/child) | yes | intake question |
| `ai_risk_tier_self_declared` | enum (none/limited/high/unacceptable) | optional | intake question |
| `deployment_model` | enum (on_prem/sovereign_cloud/partner_cloud/federated) | yes | intake question |
| `user_population_includes_eu` | bool | yes | intake question |
| `user_population_includes_uk` | bool | yes | intake question |
| `indigenous_data_in_scope` | bool | yes | intake question — drives Āku/Ōku pre-gate (per `project_aku_oku_scope_indigenous_only.md`) |
| `agentic_capability_present` | bool | yes | intake question |

Engineering may add fields; MUST NOT remove without architect review.

---

## 7. Multi-jurisdiction precedence

When multiple packs match, all apply by default (union semantics). The
precedence rules below resolve conflicts in CONTROL strictness, not in
applicability:

1. **Inclusion is union, not exclusion.** A pack matching never removes
   another matched pack.
2. **Conflict in control strictness:** strictest control wins. (Existing
   `jurisdiction_conflict_engine` already implements this — gate delegates.)
3. **Indigenous data pre-gate** (Āku/Ōku, UNDRIP/OCAP/CARE) runs BEFORE
   admissibility evaluation when `indigenous_data_in_scope=true`. Non-
   Indigenous tenants bypass.
4. **UK/EU overlap:** both apply; satisfaction of one does not satisfy the
   other (per `project_uk_smcr_eu_overlap_pattern.md`). Stacking is a
   feature, not a bug.
5. **Sectoral over horizontal** for tie-breaks within the same
   jurisdiction (e.g. HIPAA over generic US privacy).
6. **Explicit tenant override** (§9) trumps automated precedence and is
   audit-logged.

---

## 8. Cache + fallback semantics

| Condition | Behaviour |
|---|---|
| Cache fresh (<24h) | Use cache |
| Cache stale (24h–30d) | Use cache, emit `pack_stale` warn-level event |
| Cache > staleness threshold (default 30d) | Use cache, emit `pack_stale_critical`, surface dashboard banner |
| Cache empty | Fall back to bundled packs |
| Bundled missing for a required regime | Classifier returns `INSUFFICIENT_PACKS` error; intake BLOCKED, not silently degraded |
| Registry unreachable during pull | Retry with backoff; keep serving cache |
| Signature failure on pulled pack | Quarantine; do NOT promote to cache; alert |
| Air-gapped mode | Pull disabled; only bundled + manually-imported packs considered |

Hard rule: gate NEVER returns an empty regime set silently. Either it
returns a regime set OR it returns `INSUFFICIENT_PACKS`. Empty-by-design
("no regime applies") is itself an explicit `NO_REGIME_APPLICABLE` decision
that requires an applicability rule producing it — never a default.

---

## 9. Override logging schema

When a human overrides classifier output (add regime, remove regime, pin
pack version):

```
RegulatoryOverrideRecord {
  override_id:        uuid
  intake_id:          uuid
  tenant_id:          uuid
  actor_id:           uuid           # human operator
  actor_role:         string
  occurred_at:        iso8601 utc
  classifier_output:  RegimeSet      # full snapshot before override
  override_action:    enum (add_regime | remove_regime | pin_pack | unpin_pack | change_precedence)
  override_payload:   object         # action-specific
  justification:      string         # required, min length enforced
  evidence_refs:      [string]       # links to legal opinion, customer doc, etc.
  classifier_version: semver
  pack_set_hash:      sha256         # hash of pack versions in effect
  resulting_regime_set: RegimeSet    # post-override
  witness_signature:  detached_sig   # author≠verifier per tetrad
}
```

Append-only store. Override records flow into the existing
governance/audit chain (PRISM-visible). An override never modifies past
records.

---

## 10. UI surface inventory

Pages required (names indicative; engineering may align with existing
`dashboard/src/pages/*` conventions):

1. `RegulatoryDiscovery.tsx` — primary intake-question surface + classifier result preview
2. `RegulatoryPacks.tsx` — installed packs, versions, signature status, staleness
3. `RegulatoryPackDetail.tsx` — pack contents, applicability rules, controls reference
4. `RegulatoryOverrideHistory.tsx` — audit-grade override log viewer
5. `RegulatoryUpdateChannel.tsx` — admin settings for pull cadence, registry URL, pin/unpin
6. Dashboard banner component for `pack_stale_critical` and `signature_quarantine`

Existing pages NOT to duplicate: `Compliance.tsx`, `PolicyPacks.tsx`,
`Rules.tsx`, `RuleAuthority.tsx`. Engineering must check overlap with
`PolicyPacks.tsx` before creating `RegulatoryPacks.tsx` (OPEN QUESTION
below).

No designs in this document — page list only.

---

## 11. CI/CD artifact shape

Per release the pipeline MUST produce:

| Artifact | Path / Form | Purpose |
|---|---|---|
| Bundled pack set | `runtime/regulatory_discovery/packs/*.pack.json` + `.sig` | Offline-day-1 |
| Pack manifest | `runtime/regulatory_discovery/packs/MANIFEST.json` | Pack inventory + version pins |
| Pack signature pubkey | `runtime/regulatory_discovery/keys/pack_signing_pubkey.ed25519` | Verification baseline |
| Classifier version | embedded constant `CLASSIFIER_VERSION` | Audit log field |
| SBOM entry per pack | inside existing release SBOM | Provenance |
| Pack-coverage report | `dist/regulatory_pack_coverage.json` | Which jurisdictions are bundled this release |

Release blocked if MANIFEST signatures do not verify or if any bundled
pack fails schema validation.

---

## 12. REQ traceability

| PS bullet | Section |
|---|---|
| microservice vs plugin placement | §2 |
| classifier strategy | §3 |
| regulatory pack distribution | §4 |
| regulatory pack versioning + update channel | §4.1 + §5 |
| intake questions surface | §6 |
| multi-jurisdiction handling | §7 |
| cache + fallback behavior | §8 |
| override logging | §9 |
| UI surfaces | §10 |
| CI/CD output | §11 |

---

## 13. Out of scope

- Implementation (Engineering owns).
- Pack content authorship for new regimes (regulatory analyst owns).
- Visual/UX design of listed pages (design owns).
- Pack registry server itself (separate ticket; gate consumes it).
- ML model training pipeline (deferred until rule-only mode is proven insufficient).
- Replacement of `jurisdiction_conflict_engine` (gate delegates to it).
- Pricing / billing surface for pack subscriptions.
- Witness/PRISM emission format changes (gate emits, format unchanged).

---

## 14. Open questions for engineering

1. **Pack/PolicyPacks overlap:** Does the existing `PolicyPacks.tsx` page
   already cover the "installed packs / versions" surface? If yes, extend
   instead of create `RegulatoryPacks.tsx`.
2. **Pack registry location:** Niti-hosted vs Kojie-hosted vs both. IP
   firewall (per `project_ip_boundaries_confirmed.md`) implies EVF packs
   originate at Niti; non-EVF regime packs at Kojie. Confirm split.
3. **Bundled-pack staleness on long-lived offline installs:** is the
   30-day banner the right threshold for Lisa's on-prem topology, or should
   air-gapped tenants get a longer default?
4. **Override actor authentication:** is existing dashboard auth sufficient
   for audit-grade override records, or is a step-up auth (per-override
   re-auth) required for high-strictness regimes?
5. **`indigenous_data_in_scope` source:** intake question only, or also
   inferable from `data_subject_jurisdictions`? If inferable, who arbitrates
   conflicts between inferred and declared?
6. **ML hint deferral:** confirm v1 ships rule-only and ML-hint slot is
   reserved but unimplemented.
7. **Classifier-version bump policy:** semver rules for when adding a pack
   bumps minor vs patch.
