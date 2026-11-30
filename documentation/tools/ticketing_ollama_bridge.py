"""Bridge between a local Ollama model (tool calling) and the InnerLight Supabase ticketing tables.

Replaces tools/notion_ollama_bridge.py as of 2026-04-17. The Notion bridge is kept
as legacy; all live work queue operations should go through this module.

Importable:
    from tools.ticketing_ollama_bridge import run_chat
    reply, history = run_chat("List open P0 tickets", model="llama3.1:8b")

CLI:
    python tools/ticketing_ollama_bridge.py --once "List open P0 tickets"
    python tools/ticketing_ollama_bridge.py --read-only
    python tools/ticketing_ollama_bridge.py --dry-run
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import os
import sys
from typing import Any

from tools.ticketing import TicketingClient, TicketingError, default_client


def _asdict(obj: Any) -> Any:
    """Convert a frozen dataclass (Ticket/Note/etc.) or a list of them to plain dicts."""
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {k: _asdict(v) for k, v in dataclasses.asdict(obj).items()}
    if isinstance(obj, list):
        return [_asdict(x) for x in obj]
    return obj


def build_tools_spec(read_only: bool = False) -> list[dict]:
    read_tools: list[dict] = [
        {
            "type": "function",
            "function": {
                "name": "get_ticket",
                "description": "Fetch one ticket by wq_id. Returns null if not found.",
                "parameters": {
                    "type": "object",
                    "properties": {"wq_id": {"type": "string"}},
                    "required": ["wq_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_ticket_full",
                "description": "Fetch a ticket plus its notes, handoffs, and links (both directions). Errors if wq_id is not found.",
                "parameters": {
                    "type": "object",
                    "properties": {"wq_id": {"type": "string"}},
                    "required": ["wq_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "query_tickets",
                "description": "List tickets matching equality filters. All filters are optional; omitting them returns everything.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "status": {"type": "string", "description": "open | closed | blocked | reopened"},
                        "stage": {"type": "string", "description": "product_steward | architect | engineering | qa | truth_keeper | packager | closed"},
                        "current_owner": {"type": "string"},
                        "priority": {"type": "string", "description": "P0 | P1 | P2"},
                        "limit": {"type": "integer", "minimum": 1, "maximum": 500},
                    },
                    "required": [],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "list_notes",
                "description": "List notes on a ticket, oldest first.",
                "parameters": {
                    "type": "object",
                    "properties": {"wq_id": {"type": "string"}},
                    "required": ["wq_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "list_handoffs",
                "description": "List handoff records for a ticket, oldest first.",
                "parameters": {
                    "type": "object",
                    "properties": {"wq_id": {"type": "string"}},
                    "required": ["wq_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "list_links",
                "description": "List links for a ticket. direction='out' returns outgoing links (this ticket depends on X); direction='in' returns incoming.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "wq_id": {"type": "string"},
                        "direction": {"type": "string", "enum": ["out", "in"]},
                    },
                    "required": ["wq_id"],
                },
            },
        },
    ]
    if read_only:
        return read_tools
    write_tools: list[dict] = [
        {
            "type": "function",
            "function": {
                "name": "create_ticket",
                "description": "Create a new ticket. wq_id must be unique.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "wq_id": {"type": "string"},
                        "title": {"type": "string"},
                        "stage": {"type": "string"},
                        "status": {"type": "string"},
                        "description": {"type": "string"},
                        "priority": {"type": "string"},
                        "current_owner": {"type": "string"},
                        "metadata": {"type": "object"},
                    },
                    "required": ["wq_id", "title", "stage"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "update_ticket",
                "description": "Partial update of a ticket. fields may contain any of: title, description, priority, stage, status, current_owner, closed_at, metadata.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "wq_id": {"type": "string"},
                        "fields": {"type": "object"},
                    },
                    "required": ["wq_id", "fields"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "append_note",
                "description": "Append a note to a ticket.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "wq_id": {"type": "string"},
                        "author": {"type": "string"},
                        "body": {"type": "string"},
                        "kind": {"type": "string"},
                        "attachments": {},
                    },
                    "required": ["wq_id", "author", "body"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "record_handoff",
                "description": "Record a stage handoff on a ticket. packet is the structured handoff payload.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "wq_id": {"type": "string"},
                        "from_stage": {"type": "string"},
                        "to_stage": {"type": "string"},
                        "from_owner": {"type": "string"},
                        "to_owner": {"type": "string"},
                        "packet": {"type": "object"},
                        "created_by": {"type": "string"},
                    },
                    "required": ["wq_id", "to_stage", "packet"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "add_link",
                "description": "Add a directed link between two tickets (idempotent).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "from_id": {"type": "string"},
                        "to_id": {"type": "string"},
                        "kind": {"type": "string", "description": "e.g. depends_on, blocks, relates_to"},
                    },
                    "required": ["from_id", "to_id", "kind"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "delete_link",
                "description": "Delete a ticket link. Idempotent.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "from_id": {"type": "string"},
                        "to_id": {"type": "string"},
                        "kind": {"type": "string"},
                    },
                    "required": ["from_id", "to_id", "kind"],
                },
            },
        },
    ]
    return read_tools + write_tools


_WRITE_TOOLS = {"create_ticket", "update_ticket", "append_note", "record_handoff", "add_link", "delete_link"}


def dispatch_tool(client: TicketingClient, name: str, args: dict, dry_run: bool = False) -> Any:
    if dry_run and name in _WRITE_TOOLS:
        return {"dry_run": True, "tool": name, "args": args}

    if name == "get_ticket":
        return _asdict(client.get_ticket(args["wq_id"]))
    if name == "get_ticket_full":
        return _asdict(client.get_ticket_full(args["wq_id"]))
    if name == "query_tickets":
        return _asdict(client.query_tickets(
            status=args.get("status"),
            stage=args.get("stage"),
            current_owner=args.get("current_owner"),
            priority=args.get("priority"),
            limit=args.get("limit"),
        ))
    if name == "list_notes":
        return _asdict(client.list_notes(args["wq_id"]))
    if name == "list_handoffs":
        return _asdict(client.list_handoffs(args["wq_id"]))
    if name == "list_links":
        return _asdict(client.list_links(args["wq_id"], direction=args.get("direction", "out")))
    if name == "create_ticket":
        return _asdict(client.create_ticket(
            args["wq_id"], args["title"], stage=args["stage"],
            status=args.get("status", "open"),
            description=args.get("description"),
            priority=args.get("priority"),
            current_owner=args.get("current_owner"),
            metadata=args.get("metadata"),
        ))
    if name == "update_ticket":
        return _asdict(client.update_ticket(args["wq_id"], **args.get("fields", {})))
    if name == "append_note":
        return _asdict(client.append_note(
            args["wq_id"],
            author=args["author"], body=args["body"],
            kind=args.get("kind"), attachments=args.get("attachments"),
        ))
    if name == "record_handoff":
        return _asdict(client.record_handoff(
            args["wq_id"],
            from_stage=args.get("from_stage"),
            to_stage=args["to_stage"],
            packet=args["packet"],
            from_owner=args.get("from_owner"),
            to_owner=args.get("to_owner"),
            created_by=args.get("created_by"),
        ))
    if name == "add_link":
        return _asdict(client.add_link(args["from_id"], args["to_id"], args["kind"]))
    if name == "delete_link":
        client.delete_link(args["from_id"], args["to_id"], args["kind"])
        return {"deleted": True}
    raise TicketingError(f"unknown tool: {name}")


SYSTEM_PROMPT = (
    "You are a governance-database assistant bound to the InnerLight Supabase work queue. "
    "Tickets live in the `tickets` table; notes, handoffs, and links have their own tables. "
    "Use the provided tools to read, query, or modify tickets. "
    "Prefer query_tickets for listing; prefer get_ticket_full when a user asks for a ticket's full context. "
    "Return concise summaries; do not dump raw JSON unless asked."
)


def run_chat(
    user_message: str,
    client: TicketingClient | None = None,
    model: str = "llama3.1:8b",
    host: str | None = None,
    read_only: bool = False,
    dry_run: bool = False,
    history: list | None = None,
    max_iters: int = 8,
) -> tuple[str, list]:
    """Run one user turn through Ollama with tool use. Returns (final_text, updated_history)."""
    import ollama  # lazy import

    if client is None:
        client = default_client()
    ollama_client = ollama.Client(host=host) if host else ollama
    tools = build_tools_spec(read_only=read_only)
    messages = history if history is not None else [{"role": "system", "content": SYSTEM_PROMPT}]
    # Strip leading BOS tokens that some callers embed; Ollama adds its own per model config.
    cleaned = user_message.lstrip("﻿").removeprefix("<s>").lstrip()
    messages.append({"role": "user", "content": cleaned})

    for _ in range(max_iters):
        response = ollama_client.chat(model=model, messages=messages, tools=tools)
        msg = response["message"]
        messages.append(msg)
        tool_calls = msg.get("tool_calls") or []
        if not tool_calls:
            return msg.get("content", ""), messages
        for call in tool_calls:
            fn = call["function"]
            name = fn["name"]
            raw_args = fn.get("arguments", {})
            args = raw_args if isinstance(raw_args, dict) else json.loads(raw_args or "{}")
            try:
                result = dispatch_tool(client, name, args, dry_run=dry_run)
                content = json.dumps(result, default=str)[:20000]
            except Exception as exc:
                content = json.dumps({"error": str(exc)})
            messages.append({"role": "tool", "content": content, "name": name})
    return "(max iterations reached without final answer)", messages


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Ollama <-> Supabase ticketing bridge for the InnerLight work queue.")
    p.add_argument("--model", default=os.environ.get("OLLAMA_MODEL", "llama3.1:8b"))
    p.add_argument("--host", default=os.environ.get("OLLAMA_HOST"))
    p.add_argument("--read-only", action="store_true", help="Disable write tools.")
    p.add_argument("--dry-run", action="store_true", help="Log would-be writes instead of executing.")
    p.add_argument("--once", metavar="PROMPT", help="Run a single turn and exit.")
    return p.parse_args()


def main() -> int:
    args = _parse_args()
    try:
        client = default_client()
    except TicketingError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    history: list = [{"role": "system", "content": SYSTEM_PROMPT}]
    if args.once:
        reply, _ = run_chat(
            args.once, client, model=args.model, host=args.host,
            read_only=args.read_only, dry_run=args.dry_run, history=history,
        )
        print(reply)
        return 0
    print(
        f"ticketing_ollama_bridge -> model={args.model} "
        f"read_only={args.read_only} dry_run={args.dry_run}"
    )
    print("Type your query. Ctrl-D or 'exit' to quit.")
    while True:
        try:
            line = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not line or line.lower() in {"exit", "quit"}:
            return 0
        reply, history = run_chat(
            line, client, model=args.model, host=args.host,
            read_only=args.read_only, dry_run=args.dry_run, history=history,
        )
        print(f"bot> {reply}\n")


if __name__ == "__main__":
    sys.exit(main())
