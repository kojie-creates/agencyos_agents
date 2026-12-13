# Compliance Live

## What this is

A per-tenant live view of compliance posture showing enabled frameworks, aggregated decision history, and per-engine verdicts. Each tenant sees which compliance frameworks are active, the most recent compliance decisions across those frameworks, and the blocked-by precedence chain when a decision is denied.

The page reads from `/api/compliance/live/{tenant_id}` and `/api/compliance/tenants`.

## How to get here

Click **Compliance** in the left navigation menu, then select the **Live** sub-tab. Alternatively, navigate directly to `/compliance/live`.

## Key terms explained

- **Tenant** — A scoped deployment context (e.g. an organisation, department, or environment). Each tenant has its own compliance configuration.
- **Framework** — A compliance framework (e.g. EU AI Act, SOC 2, GDPR) that is enabled for the tenant.
- **Scope tier** — The level at which the framework applies (e.g. "core", "extended").
- **Decision** — The result of evaluating an action against the enabled frameworks. Each decision carries an overall state (allow/block/quarantine) and contributing per-engine verdicts.
- **Blocked by (precedence)** — When multiple frameworks block an action, the precedence chain shows which framework's verdict took effect first (ordered by statutory severity).
- **Engine error (UCL-050)** — A specific control error code indicating that a compliance engine failed during evaluation. The decision still completes but includes the error flag.
- **Quarantined** — Actions that were held for review rather than blocked outright.

## Steps

### Select a tenant

1. Open **Compliance Live**. If no tenant is specified in the URL, the page automatically redirects to the first available tenant.

2. Use the **Tenant Selector** dropdown to switch between tenants. The page reloads with that tenant's compliance data.

### View enabled frameworks

The **Enabled Frameworks** section lists every compliance framework active for the selected tenant:

- **Framework name** — the display name
- **Scope tier and jurisdiction** — shown below the name
- **Last evaluated** — timestamp of the most recent evaluation, or "Never evaluated" if no evaluation has run

### Review recent decisions

The **Recent Decisions** section shows the most recent compliance evaluations:

1. Each decision card shows:
   - **Overall state** — the aggregated verdict (e.g. "allow", "block", "quarantine")
   - **Timestamp** — when the decision was made

2. **Engine error (UCL-050)** — If a compliance engine failed, a red badge appears: "Engine error — control_id=UCL-050".

3. **Blocked by (precedence)** — If the action was blocked, this shows the precedence chain of frameworks that rejected it, ordered by statutory severity: `FrameworkA → FrameworkB`.

4. **Contributing decisions** — A list of per-framework, per-engine verdicts that produced the aggregated result. Each entry shows:
   - Framework ID
   - Engine class
   - Individual verdict

5. **Quarantined** — If any actions were quarantined, the list of quarantined items appears at the bottom of the card.

### Empty state

If a tenant has no enabled frameworks and no recent decisions, the page shows "No enabled frameworks or recent decisions for tenant `{tenantId}`."

## If something goes wrong

**Page shows "Loading live evaluation…" for a long time**
The API may be slow. If it does not resolve, refresh the page.

**Error: "Failed to load compliance live view"**
The backend may be down or the tenant configuration may be invalid. Check that the compliance engines are running. Contact your administrator.

**Tenant selector is empty**
No tenants are configured. Contact your administrator to set up tenant compliance configuration.

**Expected framework not shown**
The framework may not be enabled for this tenant. Check tenant compliance configuration.
