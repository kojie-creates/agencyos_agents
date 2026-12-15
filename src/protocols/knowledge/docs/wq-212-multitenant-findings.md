# WQ-212 — Multi-Tenant Subscription Management: Findings Document

**From:** Architect  
**Date:** 2026-04-08  
**Status:** Investigation complete — CONDITIONAL GO

---

## Current State Assessment

`subscription.py` is a single-process, single-tenant registry. The `_registry` dict is a module-level Python dict — process-local and ephemeral. There is no identity layer: subscriptions are keyed by `workflow_name` alone, with no owning tenant, org, or credential attached.

`schema.py` defines `Subscription` as a flat dataclass with four fields: `workflow_name`, `webhook_url`, `plan_tier`, `workflow_quota`. No owner, no org, no timestamps, no ID.

`baseline.py` is the only component with persistence. It writes to a single flat JSON file at a hardcoded absolute path (`runtime_state/monitor/baselines.json`). The key is `workflow_name` — unscoped to any tenant.

`runner.py` calls `register()` on every `submit()` invocation with no authentication check, no tenant resolution, and no durable subscription state written — only the baseline is persisted.

`dashboard/server.py` exposes `GET /api/monitor` returning all baselines from the shared JSON file with no auth, no tenant scoping, no per-org filtering. Any caller sees all workflows from all callers.

The system is designed for a single operator. Multi-tenancy is absent at every layer.

---

## Open Question Answers

**Q1: Identity primitive**

An API key per org is the minimum viable primitive. Email introduces user-level identity before org-level identity is established (premature). OAuth adds a provider dependency and session lifecycle out of scope for phase 2. An opaque API key tied to an org record is the minimum that gates access, scopes baselines, and can be rotated without user-level auth infrastructure.

**Q2: Persistence model**

The `_registry` must be replaced with durable storage. Two structural problems: (a) `register()` is called on every `submit()` — the registry is re-populated opportunistically, not authoritatively; (b) the baseline file is keyed by `workflow_name` with no tenant scope, making it unpartitionable. The minimum change is a persistent subscription store keyed by `(org_id, workflow_name)` and a baseline store rekeyed by the same composite. `register()` must become a true create-or-update against that store.

**Q3: Org entity vs layered quota**

A new Organization entity is required. The current quota enforcement in `register()` counts free-tier entries across the entire global `_registry`. Layering org-level quota onto the existing model without an org entity would require adding `org_id` to `Subscription` and rewriting quota logic anyway — structurally equivalent to introducing the entity. `Organization` owns plan tier and quota ceiling; `Subscription` is a child record referencing the org. Without an org anchor, quota bundling, billing events, dashboard scoping, and API key issuance have no stable attachment point.

**Q4: Plan upgrade/downgrade**

For phase 2, a field mutation on the org (or subscription) record is sufficient, with a `plan_changed_at` timestamp added. A new subscription record per plan change is the correct long-term model but is not required to go. There is currently no plan history, no effective-date tracking, and no event log.

**Q5: Billing integration surface**

A webhook-on-upgrade is sufficient for phase 2. The current system already dispatches webhooks for regression alerts — the same pattern can carry an upgrade event payload to an external billing system without embedding a payment provider. A payment provider (Stripe, etc.) requires customer ID mapping, event reconciliation, idempotency keys, and failure retry logic — none of which exists in the current stack. Constraint: the webhook must be outbound-only, firing on plan state transitions. Inbound payment confirmation is a phase 3 concern.

---

## Architectural Dependencies on WQ-210 / WQ-211

- A stable `org_id` format must be agreed before `subscription.py` or `baseline.py` can be rekeyed. If prior work items define an identity or org model, that definition is upstream of all monitor changes.
- `baseline.py`'s hardcoded `_BASELINE_PATH` must be wired to a configurable abstraction if a storage model is introduced.
- `dashboard/server.py GET /api/monitor` must participate in the auth model to scope responses per org. This is a data isolation requirement, not a deferred enhancement.

---

## Required Changes to Existing Files (if go)

**`monitor/schema.py`**
- `Subscription`: add `org_id`, add `plan_changed_at`
- New `Organization` dataclass: `org_id`, `api_key_hash`, `plan_tier`, `workflow_quota_ceiling`, `created_at`

**`monitor/subscription.py`**
- Replace module-level `_registry` dict with calls to a persistent store
- `register()`: accept `org_id`, enforce quota per-org, write through to persistent store
- `get()`, `list_all()`: accept `org_id`, scope lookup
- New `set_plan()`: explicit plan transition with timestamp write

**`monitor/baseline.py`**
- `_BASELINE_PATH`: replace hardcoded path with configurable/environment-resolved path
- `load_baseline()`, `save_baseline()`: accept `org_id`, rekey from `workflow_name` to `(org_id, workflow_name)`

**`monitor/runner.py`**
- `submit()`: accept `org_id`, thread through to `register()`, `load_baseline()`, `save_baseline()`
- Plan tier resolution: move from call-site argument to org record lookup

**`dashboard/server.py`**
- `_load_workflows()`: add tenant scoping once org/auth model is available
- `do_GET`: add auth header check once API key model is defined

---

## Go/No-Go Recommendation

**CONDITIONAL GO**

The monitor layer is structurally simple enough that multi-tenant extension is additive — no rewrites of core audit logic are required. The gaps are well-bounded: missing org entity, unscoped persistence, no identity primitive, unguarded dashboard endpoint.

**Conditions before Engineering begins:**

1. `org_id` format and API key schema must be defined and stable — upstream of all monitor changes.
2. Storage target for the persistent subscription store must be decided (file-backed JSON is acceptable for phase 2; the interface must be abstracted so it can be swapped).
3. `dashboard/server.py` auth scoping must be in scope for the **same** implementation phase as multi-tenant subscriptions — shipping multi-tenant subscriptions while the dashboard exposes all tenants' baselines is a data isolation failure, not a deferred enhancement.

If conditions 1 and 3 cannot be confirmed in scope, status is NO-GO until resolved.
