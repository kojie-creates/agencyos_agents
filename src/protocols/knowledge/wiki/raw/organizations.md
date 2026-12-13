# Organizations

## What this is
The super-administrator screen for managing all organisations in the OBEXGATE deployment — creating organisations, managing their API keys, toggling demo mode, and creating their first user.

## How to get here
This page is only accessible if you are logged in as the system administrator (the account created during Setup). After logging in as system administrator, you are taken here automatically. You can also navigate to it via the left navigation menu.

## Key terms explained

- **Organisation** — A distinct customer or business unit using OBEXGATE. Each organisation has its own users, workflows, and compliance data.
- **Org API key** — A secret key that allows an organisation's systems to call the OBEXGATE API. Rotating this key generates a new one, invalidating the old one.
- **Demo mode** — A toggle that enables demo scenarios for an organisation. Use this only for testing and demonstrations.
- **Enforcement mode** — Whether OBEXGATE actively blocks violations (Enforce) or only observes and logs them (Observer) for this organisation.
- **Plan tier** — The subscription level of the organisation (e.g. starter, pro, enterprise).

## Steps

### Viewing organisations

1. **Organisation list** — Each card represents one organisation. Shows the organisation name, ID, creation date, plan tier, and action buttons.

2. **Refresh button** — Reloads the organisation list.

### Creating a new organisation

3. **+ New Organisation button** — Opens the creation form.

4. **Organisation Name field** — Enter the name of the new organisation.

5. **Create button** — Creates the organisation. It will appear in the list.

6. **Cancel button** — Closes the form without saving.

### Managing an organisation's API key

7. **Rotate Key button** (key icon) on an organisation card — Generates a new API key for this organisation. The old key immediately stops working.

8. **Reveal Key button** — Shows the current API key value after rotation. Copy it before closing or refreshing — it will not be shown again in full.

9. **Copy button** (clipboard icon) — Copies the key to your clipboard. A brief "Copied!" confirmation appears.

### Creating a user for an organisation

10. **+ Add User button** on an organisation card — Opens the user creation form for that specific organisation.

11. **Name, Email, Password fields** — Fill in the new user's details.

12. **Create User button** — Creates the user in that organisation.

### Toggling demo mode

13. **Demo Mode toggle** (lightning bolt icon) on an organisation card — Enables or disables demo mode for the organisation. A confirmation prompt appears.

### Changing enforcement mode

14. **Enforcement Mode toggle** (shield icon) on an organisation card — Switches between OBSERVER (logs only) and ENFORCE (blocks violations). A confirmation prompt appears. Use caution — switching to ENFORCE may block real actions.

## What the statuses mean

| Enforcement mode | Icon | Meaning |
|---|---|---|
| OBSERVER | Eye icon | The system monitors and logs but does not block anything. Safe for initial deployment. |
| ENFORCE | Shield/alert icon | The system actively blocks non-compliant actions. Use once you are confident rules are correct. |

| Plan tier | Meaning |
|---|---|
| starter | Free trial with submission and time limits. |
| pro | Paid plan with higher limits and PDF export. |
| enterprise | Full enterprise plan with all features. |

## If something goes wrong

**Organisation creation fails**
The organisation name field may be empty. Fill it in and try again.

**API key rotation fails**
Try refreshing the page and rotating again. If it still fails, contact your system administrator.

**Demo mode or enforcement mode toggle fails**
A brief error message or toast appears. Try again after a few seconds. If it persists, check the server logs.

**You cannot access this page**
Only the system administrator account (created during Setup) can access this page. Log in with that account, or contact your system administrator.
