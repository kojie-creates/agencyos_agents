# Quota and Plan Tier Design
**Date:** 2026-04-08
**Status:** Accepted
**Author:** Architect
**Depends on:** Billing Webhook ADR (WQ-218), Multi-Tenant ADR (WQ-219)

---

## Context

InnerLight monitoring subscriptions currently track `plan_tier` and `workflow_quota` on the `Subscription` record. This creates structural problems: the billing webhook fires per-org (not per-subscription), quota enforcement is scattered across call sites, and an org can end up with internally inconsistent state (e.g. free-tier org with paid-tier subscriptions). This ADR fixes the ownership model and defines the full quota lifecycle.

---

## 1. Plan Tier Definitions

| Tier | Workflow slots | Regression webhook alerts | Polling frequency | Notes |
|------|---------------|--------------------------|-------------------|-------|
| STARTER | 1 | No | Standard | Enforced at registration; only one active slot per org |
| PRO | 10 | Yes | Standard | 10-slot ceiling; webhook dispatch enabled on regression |
| ENTERPRISE | 50 | Yes | Standard | 50-slot ceiling; webhook dispatch enabled on regression |

Polling frequency is uniform across tiers in phase 2. Per-tier polling differentiation is out of scope.

---

## 2. Where Plan Tier Lives

**Decision: plan tier moves to `Organization`, not `Subscription`.**

Rationale:

- The billing webhook (WQ-218) fires on a per-org plan change. Keeping plan tier on `Subscription` creates a mismatch between the billing signal (org-level) and the source of truth (subscription-level).
- Per-subscription plan tier produces incoherent state: an org billed as FREE could have PAID subscriptions, or vice versa.
- Enforcement simplifies: one lookup at the org layer determines all quota and feature access. No aggregation across subscriptions needed.
- WQ-219 multi-tenant model treats the org as the billing unit. Plan tier belongs on the same entity.

`Subscription.plan_tier` and `Subscription.workflow_quota` are removed. Both are derived from the org record at enforcement time.

---

## 3. Schema Changes

### `Organization` (monitor/schema.py)

Add three fields:

```
plan_tier:              PlanTier          # defaults to PlanTier.STARTER at org creation
workflow_quota_ceiling: int               # 1 for STARTER, 10 for PRO, 50 for ENTERPRISE
plan_changed_at:        Optional[str]     # UTC ISO 8601; None until first plan transition
```

`workflow_quota_ceiling` derivation rule:
- `STARTER` -> `1`
- `PRO` -> `10`
- `ENTERPRISE` -> `50`

Ceilings are stored as concrete integers per tier in `_TIER_CEILINGS` in `monitor/org.py`.

### `Subscription` (monitor/schema.py)

Remove:
- `plan_tier: PlanTier`
- `workflow_quota: int`

`Subscription` retains `webhook_url: Optional[str]` — this is the regression alert URL, not the billing webhook URL. The two are distinct.

### `Organization` storage (monitor/org.py)

`load_orgs()`, `save_orgs()`, and `create_org()` must serialize and deserialize the three new fields. `create_org()` initializes `plan_tier = PlanTier.STARTER`, `workflow_quota_ceiling = 1`, `plan_changed_at = None`.

### Billing webhook URL on Organization

The billing webhook URL (where InnerLight posts plan-change notifications) is stored on `Organization` as a new field:

```
billing_webhook_url: Optional[str]    # None = billing notifications suppressed
```

This is structurally separate from `Subscription.webhook_url` (regression alerts). The WQ-218 ADR placed billing `webhook_url` on `Subscription` as a phase 2 simplification. Now that `Organization` is the plan-tier owner, the billing webhook URL belongs there. This is a correction to WQ-218's storage placement — the delivery contract (payload, retry, timeout) is unchanged.

---

## 4. Quota Enforcement Points

Quota is checked at two points in the pipeline:

### 4.1 `subscription.register()` (monitor/subscription.py)

Before creating a new subscription slot:

1. Load the org record by `org_id`.
2. If `org.workflow_quota_ceiling != 0` (i.e. not unlimited): count existing subscriptions for this org. If count >= ceiling, raise `ValueError`.
3. Proceed with registration.

The existing per-subscription `free_count` scan is replaced by this org-driven ceiling check. The `plan_tier` argument to `register()` is removed.

### 4.2 `runner.submit()` (monitor/runner.py)

Before dispatching a regression alert webhook:

1. Load the org record by `org_id`.
2. Dispatch only if `org.plan_tier in (PlanTier.PRO, PlanTier.ENTERPRISE) and subscription.webhook_url`.

The `plan_tier` parameter to `submit()` is removed. Plan tier is resolved from the org record.

No other enforcement points are required in phase 2.

---

## 5. Upgrade / Downgrade Semantics

### Upgrade (STARTER -> PRO, PRO -> ENTERPRISE, or STARTER -> ENTERPRISE)

- Effective: **immediately** on `set_plan()` call.
- `org.plan_tier` updated to the new tier, `workflow_quota_ceiling` set to the tier's ceiling (10 for PRO, 50 for ENTERPRISE), `plan_changed_at` set to current UTC.
- New workflow slots become available immediately — no end-of-period deferral.
- Billing webhook fires (see section 6).

### Downgrade (ENTERPRISE -> PRO, PRO -> STARTER, or ENTERPRISE -> STARTER)

- Effective: **immediately** on `set_plan()` call.
- `org.plan_tier` updated to the new tier, `workflow_quota_ceiling` set to the tier's ceiling, `plan_changed_at` set to current UTC.
- Existing subscriptions beyond the new ceiling are **not deleted**. They become inert: no new regression alert webhooks are dispatched for them (if downgrading to STARTER). They remain readable and may become active again if the org upgrades.
- Billing webhook fires (see section 6).

### Proration / End-of-Period

Not applicable in phase 2. InnerLight does not handle payment timing. The plan change takes effect at call time; billing timing is the responsibility of the org's payment system.

---

## 6. Billing Webhook Integration

A new function `set_plan(org_id, new_plan)` is introduced in `monitor/org.py`.

Sequence:

1. Load org record.
2. If `org.plan_tier == new_plan`: no-op (matches WQ-218 no-op rule).
3. Capture `old_plan = org.plan_tier`.
4. Write updated org: `plan_tier = new_plan`, `workflow_quota_ceiling` derived, `plan_changed_at = datetime.now(timezone.utc).isoformat()`.
5. If `org.billing_webhook_url` is set: call `webhook_module.dispatch_billing_event(payload, org.billing_webhook_url)`.
6. Return updated org.

The billing dispatch is fire-and-forget per WQ-218: 3 attempts, 2 s fixed backoff, 5 s timeout per attempt. Delivery failure does not roll back the plan change.

### Billing payload (matches WQ-218 schema exactly)

```
org_id          string   org.org_id
old_plan_tier   string   "free" | "paid"
new_plan_tier   string   "free" | "paid"
event_type      string   "upgraded" | "downgraded"
occurred_at     string   UTC ISO 8601 (the plan_changed_at value written in step 4)
webhook_url     string   echo of billing_webhook_url
```

### Dispatch function

A new function `dispatch_billing_event(payload, webhook_url)` is added to `monitor/webhook.py`. It follows the same signature and error-handling pattern as the existing `dispatch()` function. It does not reuse the `AlertPayload` dataclass — it takes a dedicated `BillingEventPayload` dataclass (defined in `monitor/schema.py`).

---

## 7. Required Implementation Changes

The following files require changes. No implementation is defined here — this is the Engineering handoff boundary.

### monitor/schema.py
- Add `plan_tier`, `workflow_quota_ceiling`, `plan_changed_at`, `billing_webhook_url` fields to `Organization`.
- Remove `plan_tier` and `workflow_quota` from `Subscription`.
- Add `BillingEventPayload` dataclass.

### monitor/org.py
- Update `load_orgs()` to deserialize new `Organization` fields.
- Update `save_orgs()` to serialize new fields.
- Update `create_org()` to initialize `plan_tier=PlanTier.STARTER`, `workflow_quota_ceiling=1`, `plan_changed_at=None`, `billing_webhook_url=None`.
- Add `set_plan(org_id: str, new_plan: PlanTier) -> Organization` function.

### monitor/subscription.py
- Remove `plan_tier` parameter from `register()`.
- Replace free-slot count logic with org-level ceiling check (load org, compare subscription count to `workflow_quota_ceiling`).
- Remove `plan_tier` and `workflow_quota` from all serialization paths.

### monitor/runner.py
- Remove `plan_tier` parameter from `submit()`.
- Load org record by `org_id` to resolve `plan_tier` before webhook dispatch decision.

### monitor/webhook.py
- Add `dispatch_billing_event(payload: BillingEventPayload, webhook_url: str) -> bool`.
- Retry logic: 3 attempts, 2 s sleep between, 5 s `urlopen` timeout. Match the `except Exception: return False` pattern.

### runtime_state/monitor/orgs.json
- Existing records lack the new fields. Migration is required: backfill `plan_tier = "starter"`, `workflow_quota_ceiling = 1`, `plan_changed_at = null`, `billing_webhook_url = null` for all existing org records on first load, or via a one-time migration script.

### runtime_state/monitor/subscriptions.json
- Existing records carry `plan_tier` and `workflow_quota`. These fields should be stripped on next write. A migration pass is recommended to avoid stale fields causing deserialization errors if `Subscription` is later made strict.

---

## Ambiguities and Constraints for Engineering

1. **Downgrade slot selection:** When an org downgrades to FREE with N > 1 subscriptions, which subscription "counts" as the active slot? This ADR does not define a selection rule — the simplest interpretation is that all existing slots become inert and the next `register()` call will fail until the org deletes all but one. Engineering should confirm this is acceptable or raise for a follow-up decision before implementing.

2. **WQ-218 billing_webhook_url placement correction:** WQ-218 placed `billing_webhook_url` on `Subscription`. This ADR moves it to `Organization`. The WQ-218 delivery contract is unchanged. Engineering must treat `Organization.billing_webhook_url` as the authoritative field and ignore any `webhook_url` on `Subscription` for billing purposes. WQ-218 status should be updated to note this correction.

3. **Migration of existing runtime state:** The migration of `orgs.json` and `subscriptions.json` is a hard prerequisite before the new code can run. Engineering must decide whether this is a startup-time migration (applied on first load) or a separate script run before deployment.

---

## Phase 2 Boundary (Out of Scope)

- Per-tier polling frequency differentiation
- Subscription slot explicit management UI (select which slot survives downgrade)
- Usage metering or seat counting
- Proration or end-of-period deferral
- HMAC signing of billing webhook payloads
- Dead-letter queue or persistent retry store for billing events
