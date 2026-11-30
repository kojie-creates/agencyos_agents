# Deterministic Gates

Pre-AI stage-entry checks. Each script exits 0 (pass) or non-zero (fail + message).

| Gate | Stage | What it checks |
|------|-------|----------------|
| `structural_sanity.py` | Architect | Ticket has wq_id, task_goal, inputs |
| `handoff_complete.py` | Engineering | Packet has all required fields + excluded_scope |
| `pre_qa.py` | QA | Implementation files exist, linter passes |
| `pre_truth.py` | Truth Keeper | QA report present, commit gate satisfied |
| `validate_dispatch_brief.py` | Dispatch | Brief is full-lifecycle, current-ticket-only, and has no unauthorized ticket-sprawl language |
| `report_contradictions.py` | Final report | Report includes `bypass_used` and does not claim "no bypass" while documenting bypass tokens |
| `lifecycle_full.py` | Closure | Ticket has all canonical handoff edges and no unapproved split flag |
| `ticket_final_state.py` | Closure | Ticket is exactly `status=closed`, `stage=closed`, `current_owner=product_steward`, has `closed_at`, and includes Product Steward -> closed evidence |

Add new gates freely. Remove existing gates only via architectural review.
