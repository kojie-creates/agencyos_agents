# Approvals

## What this is
The screen where authorised reviewers can approve or reject requests to override a compliance block — that is, requests from users who want to proceed with an action that the system blocked.

## How to get here
Click **Approvals** in the left navigation menu.

## Key terms explained

- **Override request** — A formal request made by a user asking to proceed with an action that was blocked by the compliance engine. The user provides a reason, and the request waits here for a reviewer to decide.
- **Approve** — Allowing the blocked action to proceed. The requesting user is notified.
- **Reject** — Denying the request. The blocked action does not proceed.
- **Pending** — An override request that has not yet been approved or rejected.

## Steps

### Viewing pending requests

1. **Override request list** — Each card represents one override request. The list refreshes automatically every 5 seconds.

2. **Request card details** — Each card shows:
   - Override ID (a short code identifying this specific request)
   - Workflow name — which workflow triggered the block
   - Gap label — the name of the compliance rule that was violated
   - Reason provided — the reason the requesting user gave for wanting the override
   - Requester — who made the request (name and email)
   - Requested at — when the request was made
   - Status badge — current state of the request

3. **Refresh button** — Manually refreshes the list. The icon spins while loading.

### Taking action on a request

4. **Approve button** (green) — Approves the override. A spinner appears on the button while the action is processing. Once complete, the status badge changes to "Approved".

5. **Reject button** (red) — Rejects the override. A spinner appears while processing. Once complete, the status badge changes to "Rejected".

6. **Result message** — After approving or rejecting, a small message appears on the card confirming the action was successful, or showing an error if it failed.

### Deep-linked override

If you arrive at the Approvals page from a link in a notification (e.g. an email), the specific override request you were linked to is automatically scrolled into view and highlighted.

## What the statuses mean

| Status badge | Colour | Meaning |
|---|---|---|
| Pending | Yellow | Waiting for a reviewer to approve or reject. |
| Approved | Green | The override was approved. The blocked action may proceed. |
| Rejected | Red | The override was rejected. The action remains blocked. |

## If something goes wrong

**Approve or Reject button shows an error**
The action could not be saved. This can happen if the request was already acted on by another reviewer. Refresh the page to see the current state.

**No override requests appear**
There are currently no pending requests. This is normal when no users have requested overrides. The page will show a message indicating the list is empty.

**You do not see an Approve or Reject button**
You may not have the role required to review overrides. Contact your administrator to confirm your permissions.

**Page keeps showing "Loading..."**
Your internet connection may be interrupted. Try refreshing the browser tab.
