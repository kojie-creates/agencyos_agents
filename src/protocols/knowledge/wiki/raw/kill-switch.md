# Kill Switch

## What this is

An emergency execution control panel for super administrators to halt governed workflows across scopes. When a kill switch is active, all governed execution in that scope is blocked. Every activation and deactivation is recorded in an audit event log with actor identity and reason.

This is a high-impact control — only users with super-admin privileges (`is_system_org`) can access this page or perform any action on it.

## How to get here

Click **Kill Switch** in the left navigation menu under the Admin section. Non-super-admin users see an "Access Denied" message.

## Key terms explained

- **Kill switch** — An emergency stop that blocks all governed execution in a scope.
- **Scope** — The target of the kill switch. Currently supports `global` (all execution across all tenants).
- **Global override** — When the global scope is active, all governed execution is halted. A red banner appears at the top of the page.
- **Audit event log** — An immutable record of every activation and deactivation, showing timestamp, action, scope, actor, and reason.

## Steps

### View current status

Open the **Kill Switch** page. The page shows:

- **Global override warning banner** (if global is active) — Red banner: "Global kill switch is ACTIVE. All governed execution is halted."
- **Active Scopes** section — lists each active scope with activation details
- **Audit Event Log** — chronological table of all past activations and deactivations

If no kill switches are active, a dashed box appears with "No active kill switches. All scopes have normal execution."

### Activate a kill switch

1. Click **Activate Kill Switch** (or **Activate Another Scope** if one is already active).

2. An **Activate Kill Switch** modal appears:
   - **Scope** dropdown — currently supports `global`
   - **Reason** field (required) — enter the reason for activation (character count shown)

3. Click **Confirm Activate**. The page refreshes, the scope appears in Active Scopes, and a toast confirms "Kill switch activated for scope: global".

### Deactivate a kill switch

1. In the **Active Scopes** section, click **Deactivate** on the scope you want to deactivate.

2. A **Deactivate Kill Switch** modal appears:
   - **Scope** — displayed (read-only)
   - **Reason** field (required) — enter the reason for deactivation

3. Click **Confirm Deactivate**. The page refreshes, the scope is removed from Active Scopes, and a toast confirms "Kill switch deactivated for scope: {scope}".

### Review audit event log

The **Audit Event Log** table at the bottom of the page shows every past action:

| Column | Description |
|--------|-------------|
| Timestamp | When the action occurred |
| Action | `activate` (red badge) or `deactivate` (green badge) |
| Scope | The target scope (monospace) |
| Actor | The user ID who performed the action |
| Reason | The provided reason (truncated if long) |

If the log is empty, the table is replaced with: "No audit events yet. Kill switch activations and deactivations will appear here."

### Refresh data

Click the **Refresh** button (top right) to reload the current status and audit log. The button shows a spinner while loading.

## If something goes wrong

**Access Denied page**
Only super administrators can manage kill switches. If you see "Access Denied", you do not have the required role. Contact your administrator.

**Activation fails**
An error toast appears. The page refreshes automatically to recover stale UI state. Check your reason text and try again.

**Deactivation fails**
An error toast appears. The page refreshes to show current state. The scope may have been deactivated by another admin — check the Active Scopes list.

**Audit log is empty when there should be events**
The log only shows events from the current kill switch system. If historical events exist from a different system, they are not displayed here.

**"Kill switch is already active" error on activation**
The scope may have been activated by another admin between when you loaded the page and when you clicked Confirm. Refresh and try again.
