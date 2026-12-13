# Runtime Rules

## What this is
A read-only list of all the compliance rules that the OBEXGATE engine uses when checking your workflows — showing each rule's ID, description, and current lifecycle state.

## How to get here
Click **Runtime Rules** in the left navigation menu.

## Key terms explained

- **Runtime rule** — A specific compliance check that OBEXGATE runs against your workflows (e.g. "TRANSPARENCY-001 — Require human-readable output description").
- **Rule ID** — A short unique code identifying the rule (e.g. `TRANSPARENCY-001`).
- **Lifecycle state** — Whether the rule is currently active, approved for future activation, deprecated, or in another state.
- **Weight** — A number indicating how much this rule affects the overall compliance score when violated.
- **Module** — Which part of the compliance engine this rule belongs to.

## Steps

1. **Rules table** — Each row is one runtime rule. Columns include:
   - Rule ID — the unique code
   - Name / description — what the rule checks
   - Module — which engine module owns this rule
   - Lifecycle state badge — current state
   - Weight — the compliance score impact if violated

2. **Lifecycle state badge** — A coloured badge showing the rule's current state (see status table below).

3. **Scrolling** — If there are many rules, scroll down to see all of them.

4. **Refresh button** — Reloads the rules list from the server.

## What the statuses mean

| Lifecycle badge | Colour | Meaning |
|---|---|---|
| ACTIVE | Green | The rule is currently running and checking workflows. |
| APPROVED | Blue/teal | The rule has been approved and will become active soon. |
| DEPRECATED | Red/muted | The rule has been retired and is no longer enforced. |
| (other) | Grey | The rule is in an intermediate or draft state. |

## If something goes wrong

**Rules list is empty**
The compliance engine may not be running, or rules have not been loaded. Contact your administrator.

**Error message instead of rules**
Click the Refresh button. If the error persists, the compliance engine backend may be unavailable. Contact your administrator.

**A rule you expected to see is not listed**
Check whether it may be listed under a different rule ID or module. Rules can also be added or removed by your administrator. Contact them if a specific rule is missing.
