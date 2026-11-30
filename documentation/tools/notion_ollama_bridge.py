"""Bridge between a local Ollama model (tool calling) and the InnerLight governance Notion DB.

Importable:
    from tools.notion_ollama_bridge import NotionClient, run_chat
    client = NotionClient(api_key=..., database_id=...)
    rows = client.query_database({"property": "status", "select": {"equals": "open"}})
    reply, history = run_chat("List open P0 tickets", client, model="llama3.1:8b")

CLI:
    export NOTION_API_KEY=secret_xxx
    python tools/notion_ollama_bridge.py --model llama3.1:8b --once "List open P0 tickets"
    python tools/notion_ollama_bridge.py --read-only           # disables writes
    python tools/notion_ollama_bridge.py --dry-run             # logs would-be writes
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass
from typing import Any

import requests

DEFAULT_DATABASE_ID = "3424eebe-a4c1-802c-860a-faefa71e6627"
NOTION_API_BASE = "https://api.notion.com/v1"
NOTION_API_VERSION = "2022-06-28"


class NotionError(RuntimeError):
    pass


@dataclass
class NotionClient:
    api_key: str
    database_id: str = DEFAULT_DATABASE_ID
    timeout: int = 30

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Notion-Version": NOTION_API_VERSION,
            "Content-Type": "application/json",
        }

    def _request(self, method: str, path: str, payload: dict | None = None) -> dict:
        url = f"{NOTION_API_BASE}{path}"
        for attempt in range(4):
            resp = requests.request(
                method,
                url,
                headers=self._headers(),
                json=payload,
                timeout=self.timeout,
            )
            if resp.status_code == 429:
                time.sleep(2 ** attempt)
                continue
            if resp.status_code >= 400:
                raise NotionError(f"{method} {path} -> {resp.status_code}: {resp.text}")
            return resp.json()
        raise NotionError(f"{method} {path} -> exhausted retries (429)")

    def list_database_schema(self) -> dict:
        data = self._request("GET", f"/databases/{self.database_id}")
        props = data.get("properties", {})
        return {
            "title": "".join(t.get("plain_text", "") for t in data.get("title", [])),
            "database_id": self.database_id,
            "properties": {
                name: {
                    "type": meta.get("type"),
                    "options": meta.get(meta.get("type"), {}).get("options")
                    if isinstance(meta.get(meta.get("type")), dict)
                    else None,
                }
                for name, meta in props.items()
            },
        }

    def query_database(
        self,
        filter_: dict | None = None,
        sorts: list | None = None,
        page_size: int = 25,
        start_cursor: str | None = None,
    ) -> dict:
        payload: dict[str, Any] = {"page_size": min(max(page_size, 1), 100)}
        if filter_:
            payload["filter"] = filter_
        if sorts:
            payload["sorts"] = sorts
        if start_cursor:
            payload["start_cursor"] = start_cursor
        return self._request("POST", f"/databases/{self.database_id}/query", payload)

    def get_page(self, page_id: str) -> dict:
        return self._request("GET", f"/pages/{page_id}")

    def get_page_content(self, page_id: str, page_size: int = 100) -> dict:
        return self._request(
            "GET", f"/blocks/{page_id}/children?page_size={min(max(page_size, 1), 100)}"
        )

    def create_page(self, properties: dict, children: list | None = None) -> dict:
        payload: dict[str, Any] = {
            "parent": {"database_id": self.database_id},
            "properties": properties,
        }
        if children:
            payload["children"] = children
        return self._request("POST", "/pages", payload)

    def update_page(self, page_id: str, properties: dict) -> dict:
        return self._request("PATCH", f"/pages/{page_id}", {"properties": properties})


def build_tools_spec(read_only: bool = False) -> list[dict]:
    tools: list[dict] = [
        {
            "type": "function",
            "function": {
                "name": "list_database_schema",
                "description": "Return the schema of the governance Notion database (property names, types, select options).",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "query_database",
                "description": "Query the Notion governance database. Returns pages matching the filter. Supports pagination via start_cursor.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "filter": {"type": "object", "description": "Notion filter object."},
                        "sorts": {"type": "array", "description": "Notion sorts array."},
                        "page_size": {"type": "integer", "minimum": 1, "maximum": 100},
                        "start_cursor": {"type": "string", "description": "Cursor from previous response."},
                    },
                    "required": [],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_page",
                "description": "Fetch a single Notion page by id (returns its properties).",
                "parameters": {
                    "type": "object",
                    "properties": {"page_id": {"type": "string"}},
                    "required": ["page_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_page_content",
                "description": "Fetch the block-level content of a Notion page.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "page_id": {"type": "string"},
                        "page_size": {"type": "integer", "minimum": 1, "maximum": 100},
                    },
                    "required": ["page_id"],
                },
            },
        },
    ]
    if not read_only:
        tools.extend(
            [
                {
                    "type": "function",
                    "function": {
                        "name": "create_page",
                        "description": "Create a new page in the governance database. `properties` must match the database schema.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "properties": {"type": "object"},
                                "children": {"type": "array"},
                            },
                            "required": ["properties"],
                        },
                    },
                },
                {
                    "type": "function",
                    "function": {
                        "name": "update_page",
                        "description": "Update properties on an existing Notion page.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "page_id": {"type": "string"},
                                "properties": {"type": "object"},
                            },
                            "required": ["page_id", "properties"],
                        },
                    },
                },
            ]
        )
    return tools


def dispatch_tool(client: NotionClient, name: str, args: dict, dry_run: bool = False) -> dict:
    if name == "list_database_schema":
        return client.list_database_schema()
    if name == "query_database":
        return client.query_database(
            filter_=args.get("filter"),
            sorts=args.get("sorts"),
            page_size=args.get("page_size", 25),
            start_cursor=args.get("start_cursor"),
        )
    if name == "get_page":
        return client.get_page(args["page_id"])
    if name == "get_page_content":
        return client.get_page_content(args["page_id"], args.get("page_size", 100))
    if name == "create_page":
        if dry_run:
            return {"dry_run": True, "would_create": args}
        return client.create_page(args["properties"], args.get("children"))
    if name == "update_page":
        if dry_run:
            return {"dry_run": True, "would_update": args}
        return client.update_page(args["page_id"], args["properties"])
    raise NotionError(f"unknown tool: {name}")


SYSTEM_PROMPT = (
    "You are a governance-database assistant bound to the InnerLight Notion workspace. "
    "Use the provided tools to query, read, or modify tickets. "
    "Call list_database_schema first if you are unsure of property names before creating or updating pages. "
    "Return concise summaries; do not dump raw JSON unless asked."
)


def run_chat(
    user_message: str,
    client: NotionClient,
    model: str = "llama3.1:8b",
    host: str | None = None,
    read_only: bool = False,
    dry_run: bool = False,
    history: list | None = None,
    max_iters: int = 8,
) -> tuple[str, list]:
    """Run one user turn through Ollama with tool use. Returns (final_text, updated_history)."""
    import ollama  # lazy import

    ollama_client = ollama.Client(host=host) if host else ollama
    tools = build_tools_spec(read_only=read_only)
    messages = history if history is not None else [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.append({"role": "user", "content": user_message})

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
    p = argparse.ArgumentParser(description="Ollama <-> Notion bridge for the InnerLight governance DB.")
    p.add_argument("--model", default=os.environ.get("OLLAMA_MODEL", "llama3.1:8b"))
    p.add_argument("--host", default=os.environ.get("OLLAMA_HOST"))
    p.add_argument("--database-id", default=os.environ.get("NOTION_DATABASE_ID", DEFAULT_DATABASE_ID))
    p.add_argument("--read-only", action="store_true", help="Disable create/update tools.")
    p.add_argument("--dry-run", action="store_true", help="Log would-be writes instead of calling Notion.")
    p.add_argument("--once", metavar="PROMPT", help="Run a single turn and exit.")
    return p.parse_args()


def main() -> int:
    args = _parse_args()
    api_key = os.environ.get("NOTION_API_KEY")
    if not api_key:
        print("ERROR: NOTION_API_KEY not set in environment.", file=sys.stderr)
        return 2
    client = NotionClient(api_key=api_key, database_id=args.database_id)
    history: list = [{"role": "system", "content": SYSTEM_PROMPT}]
    if args.once:
        reply, _ = run_chat(
            args.once, client, model=args.model, host=args.host,
            read_only=args.read_only, dry_run=args.dry_run, history=history,
        )
        print(reply)
        return 0
    print(
        f"notion_ollama_bridge -> model={args.model} db={args.database_id} "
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
