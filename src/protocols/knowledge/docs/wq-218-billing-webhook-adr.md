# WQ-218 — Billing Webhook ADR
**Date:** 2026-04-08
**Status:** Accepted
**Author:** Architect

> **Correction (WQ-225):** `billing_webhook_url` is stored on `Organization`, not `Subscription`. 
> Delivery contract and payload schema are unchanged.

---

## Context

InnerLight tracks per-org plan tier (`PlanTier.STARTER` / `PlanTier.PRO` / `PlanTier.ENTERPRISE`) on the `Organization` record in `monitor/schema.py`. When that tier changes, downstream billing systems (operated by the org, not by InnerLight) need to be notified. Phase 2 does not include payment processing, invoicing, or inbound payment confirmation. The notification channel must be outbound HTTP only, implementable with stdlib (`urllib.request`), matching the delivery pattern already established in `monitor/webhook.py`.

---

## Decision

InnerLight will fire an outbound billing webhook on plan-tier state transitions. The webhook is fire-and-forget with bounded retry. InnerLight is the notifier; the org's billing endpoint is the receiver. No payment provider is involved.

---

### Trigger Events

The following state transitions fire the webhook. All others do not.

| event_type   | Condition                                      | Fires? |
|--------------|------------------------------------------------|--------|
| `upgraded`   | org plan tier moves to a higher tier (e.g. STARTER -> PRO, PRO -> ENTERPRISE) | Yes    |
| `downgraded` | org plan tier moves to a lower tier (e.g. ENTERPRISE -> PRO, PRO -> STARTER)  | Yes    |
| org creation | new org registered (no prior plan to compare)  | No     |
| no-op update | plan tier written but value unchanged          | No     |

Rationale: org creation always starts at `STARTER` — there is no tier transition, so no billing signal. Only transitions with a distinct old and new value qualify.

---

### Payload Schema

All fields are required. No optional fields in phase 2.

```
Field           Type              Description
─────────────────────────────────────────────────────────────────────
org_id          string (UUIDv4)   Matches uuid.uuid4() format from org.py create_org()
old_plan_tier   string enum       "starter" | "pro" | "enterprise"  — value before the transition
new_plan_tier   string enum       "starter" | "pro" | "enterprise"  — value after the transition
event_type      string enum       "upgraded" | "downgraded"
occurred_at     string (ISO 8601) UTC timestamp, e.g. "2026-04-08T14:00:00+00:00"
webhook_url     string (URL)      Echo of the target URL — aids logging and deduplication
```

`org_id` format is the raw UUID string produced by `str(uuid.uuid4())` as used in `org.py:create_org()`. No prefix, no namespace.

`occurred_at` is set at the moment the plan-tier write is committed, not when delivery occurs.

`event_type` is derived, not stored: if the new tier is higher-ranked than the old tier then `upgraded`; else `downgraded`. Tier order: STARTER < PRO < ENTERPRISE.

---

### Delivery Semantics

**Guarantee:** at-least-once. The plan-tier write is committed before dispatch is attempted. If delivery fails, the plan change is not rolled back.

**Retry policy:**

- Maximum attempts: 3 (initial attempt + 2 retries)
- Backoff: fixed 2 s between attempts (no exponential backoff in phase 2 — stdlib `time.sleep` is sufficient and keeps the implementation dependency-free)
- Per-attempt timeout: 5 s (matches the existing `urlopen(timeout=5)` in `monitor/webhook.py`)
- Success condition: HTTP 2xx response on any attempt

**Failure handling:**

- All 3 attempts exhausted with no 2xx: log the failure (org_id, event_type, occurred_at, final HTTP status or exception) and continue. The plan-tier change is not blocked or reversed.
- Network exception on any attempt: caught, logged, retry proceeds.
- No dead-letter queue in phase 2.

**Failure is non-blocking.** The plan-tier transition is the authoritative record; the webhook is a best-effort notification. If the org's endpoint is down, the org is responsible for reconciling via the InnerLight API (out of scope for phase 2).

---

### Webhook Registration

The billing `webhook_url` lives on the `Organization` record (`monitor/schema.py`) as `billing_webhook_url: Optional[str]`. This is distinct from `Subscription.webhook_url`, which carries regression alert URLs only. No separate config table is introduced in phase 2.

The field is nullable; if null, the billing webhook dispatch step is skipped silently.

Validation at registration time: URL must begin with `https://`. No other validation in phase 2.

---

## Phase 2 Boundary (Out of Scope)

The following are explicitly excluded from this ADR and from phase 2 implementation:

1. Payment processing — InnerLight does not charge, capture, or refund.
2. Invoicing and billing record generation.
3. Usage metering and seat counting.
4. Inbound payment confirmation webhooks (InnerLight does not receive payment events).
5. Payment provider SDK integration (Stripe, Paddle, etc.).
6. HMAC signing of outbound webhook payloads.
7. Dead-letter queue or persistent retry store.
8. Webhook delivery audit log persisted to durable storage.
9. Per-event idempotency keys.
10. Multi-URL fan-out (one webhook_url per org only).

---

## Rejected Alternatives

### 1. Synchronous billing API call

**Description:** At plan-tier change time, call the org's billing system synchronously and block the plan-tier write until a 2xx is received.

**Rejected because:** Creates a hard runtime dependency on an external endpoint controlled by the org. A slow or unavailable billing endpoint would block or fail plan changes, degrading InnerLight reliability for an operation that should be internal. The billing notification is informational; it must not gatekeep the transition.

### 2. Payment provider SDK integration (e.g. Stripe Python SDK)

**Description:** Embed a payment provider SDK directly and call provider APIs (subscription update, customer record sync) at plan-tier change time.

**Rejected because:** Violates the phase 2 constraint that no payment provider integration is in scope. Also introduces an external package dependency (pip), contradicting the stdlib-only delivery constraint. Provider coupling would require provider-specific error handling, authentication secrets management, and provider API versioning — all outside the current build boundary.

### 3. Message queue / async event bus

**Description:** Emit the billing event to an internal queue (e.g. Redis pub/sub, an in-process queue) and have a separate worker drain and deliver it.

**Rejected because:** Adds infrastructure (queue broker) that does not exist in the current stack. The stdlib-only constraint and the scale of phase 2 do not justify the operational overhead. The at-least-once guarantee with bounded retry is achievable inline without a broker.

---

## Engineering Constraints

1. Delivery implementation must use `urllib.request` only — no `requests`, `httpx`, or other third-party HTTP libraries.
2. The `dispatch` function signature in `monitor/webhook.py` is the reference pattern. The billing dispatcher must follow the same shape: accept a payload dataclass and a `webhook_url: str`, return `bool`.
3. `org_id` is always a UUID4 string (`str(uuid.uuid4())`). Do not prefix or transform it.
4. `occurred_at` must be UTC ISO 8601 produced via `datetime.now(timezone.utc).isoformat()` — same pattern as `created_at` in `org.py:create_org()`.
5. `billing_webhook_url` registration lives on `Organization`. `Subscription.webhook_url` is for regression alerts only and must not be used for billing dispatch.
6. Failure to deliver must never raise an unhandled exception to the caller — match the `except Exception: return False` pattern in `monitor/webhook.py`.
