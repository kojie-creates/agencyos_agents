# Dashboard

## What this is
Your compliance home screen — shows a summary of all your AI workflows, their compliance scores, who owns them, and what needs to be fixed.

## How to get here
After logging in, you land on the Dashboard. You can also click **Dashboard** in the left navigation menu.

## Key terms explained

- **Workflow** — A sequence of steps your AI system follows (for example, a loan decision process or a content moderation pipeline). You define these in Submit Workflow.
- **Compliance score** — A percentage showing how well a workflow meets the rules. 100% means no gaps found; lower scores mean issues need attention.
- **Gap** — A specific compliance problem found in a workflow, with a recommendation for how to fix it.
- **Enforcement mode** — A small badge near the page title. "ENFORCE" means the system is actively blocking non-compliant actions. "OBSERVER" means it is monitoring but not blocking.

## Steps

1. **Page header** — Shows your organisation name and a coloured badge with your plan tier (e.g. "starter", "pro", "enterprise").

2. **Download Audit Bundle button** — Downloads a zip file containing your compliance audit records. Useful for sharing with regulators or auditors. The button label changes to "Preparing..." while downloading.

3. **Compliance score pill on each workflow card** — A coloured badge next to the workflow name showing its compliance percentage.

4. **Clicking a workflow card** — Click anywhere on the card header (the row with the workflow name) to expand it and see detailed information.

5. **Gaps & Recommendations section** (inside expanded card) — Lists every compliance gap found. Each gap shows:
   - Gap name and rule code (a short identifier like "TRANSPARENCY-001")
   - A red badge showing how much it reduces the score (e.g. "−15%")
   - A description of the problem
   - Regulation tags showing which laws or standards require this (e.g. "EU-AI-Act")
   - "Where triggered" — which specific workflow steps caused the gap
   - "How to fix" — a plain-language recommendation

6. **Assign / Reassign button** — Opens a form to assign an owner and approvers to the workflow. Click this if you need to record who is responsible.
   - **Owner dropdown** — Select one person from your organisation who is responsible for this workflow.
   - **Default Approvers checkboxes** — Select one or more people who must approve override requests for this workflow. The owner cannot also be an approver.
   - **Save Assignment button** — Saves your selections.
   - **Cancel button** — Closes the form without saving.

7. **Export PDF button** (paid plans only) — Downloads a PDF report for the selected workflow.

8. **Delete button** — Permanently deletes the workflow and all its data. A confirmation prompt appears before anything is deleted.

## What the statuses mean

| Score colour | Meaning |
|---|---|
| Green (80% or above) | Workflow is mostly compliant. Minor issues may still exist. |
| Yellow (50–79%) | Workflow has significant gaps that should be addressed. |
| Red (below 50%) | Workflow has serious compliance problems requiring urgent attention. |

| Enforcement badge | Meaning |
|---|---|
| ENFORCE (dark red) | The system actively blocks non-compliant decisions. |
| OBSERVER (grey) | The system logs issues but does not block anything. |

## Subscription / plan banners

| Banner colour | Meaning | What to do |
|---|---|---|
| Grey | Starter trial — shows remaining submissions and days | Normal; use your quota |
| Red | Starter trial ended or quota exhausted | Click "Upgrade to Pro" to continue |
| Yellow | Your paid plan is expiring soon | Click "Manage" to update billing |
| Red | Payment failed | Click "Update" to fix payment method |

## If something goes wrong

**No workflows appear**
You have not submitted any workflows yet. Go to **Submit Workflow** to create one.

**"Delete failed" message**
The workflow could not be deleted. Try refreshing the page and trying again. If it persists, contact your administrator.

**"Assign failed" message**
The ownership assignment could not be saved. Check your internet connection and try again.

**Export PDF does nothing or shows an error**
PDF export requires a paid plan. If you have a paid plan and still see an error, try refreshing and exporting again.
