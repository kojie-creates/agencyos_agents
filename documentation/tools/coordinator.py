"""
Ticket coordinator — pulls open tickets from Supabase and dispatches
prompts to a local Ollama instance in parallel.

Only dispatches tickets at actionable stages (engineering, architect,
product_steward). Tickets waiting at qa_tester, truth_keeper, or packager
are skipped — those require a different role to act first.

Claude runs this as a subprocess to kick off a batch without manual input.

Usage:
    python -m tools.coordinator                        # oldest 4 actionable tickets
    python -m tools.coordinator --limit 8              # oldest 8
    python -m tools.coordinator --stage engineering    # engineering only
    python -m tools.coordinator --dry-run              # print prompts, skip dispatch
"""
from __future__ import annotations

import argparse
import os
import sys

from tools.ticketing import default_client, TicketingError
from tools.ollama_dispatch import dispatch_many

# Stages where Ollama workers can take action.
# qa_tester / truth_keeper / packager are waiting roles — skip them.
ACTIONABLE_STAGES = {"engineering", "architect", "product_steward"}

STAGE_INSTRUCTIONS = {
    "engineering": (
        "You are an engineering agent. Your job:\n"
        "1. Fetch the full ticket with get_ticket_full(\"{wq_id}\").\n"
        "2. Read all notes and handoffs to understand what work remains.\n"
        "3. Implement the required code or tests.\n"
        "4. Verify tests pass and coverage is 100%.\n"
        "5. Append a qa_promotion_attestation note with commit_sha, test_files, "
        "test_command, test_exit_code, coverage_pct, and clean_env_verified.\n"
        "6. Update the ticket stage to qa_tester and record a handoff.\n"
        "7. Reply with a one-paragraph summary of what you did."
    ),
    "architect": (
        "You are an architect agent. Your job:\n"
        "1. Fetch the full ticket with get_ticket_full(\"{wq_id}\").\n"
        "2. Read all notes and handoffs to understand what design work remains.\n"
        "3. Produce or update the architect design document in team/handoffs/.\n"
        "4. Append an engineering_approval_requested note summarising the design.\n"
        "5. Update the ticket stage to engineering and record a handoff.\n"
        "6. Reply with a one-paragraph summary of the design decisions made."
    ),
    "product_steward": (
        "You are a product steward agent. Your job:\n"
        "1. Fetch the full ticket with get_ticket_full(\"{wq_id}\").\n"
        "2. Determine the correct next stage based on the ticket type and description.\n"
        "3. Route the ticket to the right stage (architect or engineering) "
        "and record a handoff with a routing note.\n"
        "4. Reply with a one-paragraph summary of your routing decision and why."
    ),
}

PROMPT_TEMPLATE = """\
You are working on the InnerLight governance system work queue.

TICKET: {wq_id}
STAGE: {stage}
PRIORITY: {priority}
TITLE: {title}

DESCRIPTION:
{description}

{stage_instructions}
"""


def build_prompt(ticket) -> str:
    instructions = STAGE_INSTRUCTIONS.get(
        ticket.stage, STAGE_INSTRUCTIONS["engineering"]
    ).format(wq_id=ticket.wq_id)
    return PROMPT_TEMPLATE.format(
        wq_id=ticket.wq_id,
        stage=ticket.stage,
        priority=ticket.priority or "unset",
        title=ticket.title,
        description=(ticket.description or "").strip()[:800],
        stage_instructions=instructions,
    )


def sort_key(t):
    parts = t.wq_id.replace("WQ-UNI-", "").split("b")
    try:
        return (int(parts[0]), parts[1] if len(parts) > 1 else "")
    except ValueError:
        return (9999, t.wq_id)


def main() -> int:
    p = argparse.ArgumentParser(description="Dispatch open tickets to Ollama workers.")
    p.add_argument("--limit", type=int, default=4, help="Max tickets per batch.")
    p.add_argument("--stage", default=None,
                   help="Filter by stage. Default: all actionable stages.")
    p.add_argument("--model", default=os.environ.get("OLLAMA_MODEL", "hf.co/bartowski/DeepSeek-Coder-V2-Lite-Instruct-GGUF:q4_K_M"))
    p.add_argument("--host", default=os.environ.get("OLLAMA_HOST"))
    p.add_argument("--max-workers", type=int, default=8)
    p.add_argument("--dry-run", action="store_true", help="Print prompts, skip dispatch.")
    args = p.parse_args()

    try:
        client = default_client()
    except TicketingError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.stage:
        tickets = client.query_tickets(status="open", stage=args.stage, limit=args.limit)
    else:
        # Pull all open tickets and filter to actionable stages only
        tickets = client.query_tickets(status="open", limit=args.limit)
        tickets = [t for t in tickets if t.stage in ACTIONABLE_STAGES]

    tickets.sort(key=sort_key)
    batch = tickets[: args.limit]

    if not batch:
        print("No actionable tickets found.")
        return 0

    print(f"Batch: {len(batch)} tickets | model={args.model} | workers={args.max_workers}")
    for t in batch:
        print(f"  {t.wq_id} | {t.stage} | {t.priority} | {t.title[:55]}")
    print()

    if args.dry_run:
        for t in batch:
            print(f"=== PROMPT: {t.wq_id} ===")
            print(build_prompt(t))
            print()
        return 0

    ticket_by_label = {t.wq_id: t for t in batch}
    prompts = [(build_prompt(t), {"label": t.wq_id}) for t in batch]

    def on_start(label):
        print(f"  [{label}] started", flush=True)

    def on_done(label, reply):
        status = "(max iterations reached)" if "max iterations" in reply else "done"
        print(f"  [{label}] {status}", flush=True)

    print("Workers running:")
    results = dispatch_many(
        prompts,
        model=args.model,
        host=args.host,
        max_workers=args.max_workers,
        on_start=on_start,
        on_done=on_done,
    )
    print()

    for (prompt, reply), ticket in zip(results, batch):
        print(f"=== {ticket.wq_id} ===")
        print(reply[:800])
        print()

    return 0


if __name__ == "__main__":
    sys.exit(main())
