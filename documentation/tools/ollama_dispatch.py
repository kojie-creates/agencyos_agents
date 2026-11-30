"""
Dispatch one or more prompts to a local Ollama model in parallel and collect results.

Usage from Python (e.g. inside a Claude coordinator session via Bash tool):

    from tools.ollama_dispatch import dispatch, dispatch_many

    # Single blocking call
    reply = dispatch("Summarise open P1 tickets", model="llama3.1:latest")

    # Parallel calls — returns list of (prompt, reply) in submission order
    results = dispatch_many([
        ("Route WQ-UNI-201 to qa_tester", {}),
        ("Route WQ-UNI-218 to qa_tester", {}),
    ], model="llama3.1:latest", max_workers=4)

CLI:
    python tools/ollama_dispatch.py "Your prompt here"
    python tools/ollama_dispatch.py --prompts-file prompts.txt
"""
from __future__ import annotations

import argparse
import concurrent.futures
import os
import sys
from typing import Any

from tools.ticketing_ollama_bridge import run_chat
from tools.ticketing import default_client, TicketingError


def dispatch(
    prompt: str,
    model: str | None = None,
    host: str | None = None,
    read_only: bool = False,
    dry_run: bool = False,
    max_iters: int = 20,
    system_prompt: str | None = None,
) -> str:
    """Run a single prompt through Ollama and return the reply text."""
    model = model or os.environ.get("OLLAMA_MODEL", "llama3.1:latest")
    host = host or os.environ.get("OLLAMA_HOST")
    client = default_client()
    history: list[dict] = []
    if system_prompt:
        history = [{"role": "system", "content": system_prompt}]
    reply, _ = run_chat(
        prompt,
        client=client,
        model=model,
        host=host,
        read_only=read_only,
        dry_run=dry_run,
        history=history or None,
        max_iters=max_iters,
    )
    return reply


def dispatch_many(
    prompts: list[tuple[str, dict[str, Any]]],
    model: str | None = None,
    host: str | None = None,
    max_workers: int = 8,
    read_only: bool = False,
    dry_run: bool = False,
    max_iters: int = 20,
    on_start: Any = None,
    on_done: Any = None,
) -> list[tuple[str, str]]:
    """
    Dispatch multiple prompts in parallel to a single Ollama server.

    Args:
        prompts: list of (prompt_text, kwargs) — kwargs override per-call options.
        model: Ollama model name (default: OLLAMA_MODEL env or Qwen2.5-Coder-14B).
        host: Ollama server URL (default: OLLAMA_HOST env or localhost:11434).
        max_workers: concurrent threads (keep <= OLLAMA_NUM_PARALLEL on the server).
        on_start: optional callable(label) called when a worker begins.
        on_done: optional callable(label, reply) called when a worker finishes.

    Returns:
        list of (prompt_text, reply) in submission order.
    """
    import threading
    model = model or os.environ.get("OLLAMA_MODEL", "llama3.1:latest")
    host = host or os.environ.get("OLLAMA_HOST")
    _print_lock = threading.Lock()

    def _run(item: tuple[str, dict]) -> tuple[str, str]:
        prompt, kwargs = item
        label = kwargs.get("label", prompt[:60])
        if on_start:
            with _print_lock:
                on_start(label)
        reply = dispatch(
            prompt,
            model=kwargs.get("model", model),
            host=kwargs.get("host", host),
            read_only=kwargs.get("read_only", read_only),
            dry_run=kwargs.get("dry_run", dry_run),
            max_iters=kwargs.get("max_iters", max_iters),
            system_prompt=kwargs.get("system_prompt"),
        )
        if on_done:
            with _print_lock:
                on_done(label, reply)
        return prompt, reply

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(_run, item): item for item in prompts}
        results = {}
        for f in concurrent.futures.as_completed(futures):
            prompt, reply = f.result()
            results[prompt] = reply
        return [(p, results[p]) for p, _ in prompts]


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Dispatch prompts to Ollama in parallel.")
    p.add_argument("prompt", nargs="?", help="Single prompt to run.")
    p.add_argument("--model", default=os.environ.get("OLLAMA_MODEL", "llama3.1:latest"))
    p.add_argument("--host", default=os.environ.get("OLLAMA_HOST"))
    p.add_argument("--prompts-file", metavar="FILE",
                   help="Text file with one prompt per line for parallel dispatch.")
    p.add_argument("--max-workers", type=int, default=8)
    p.add_argument("--read-only", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    return p.parse_args()


def main() -> int:
    args = _parse_args()
    try:
        default_client()
    except TicketingError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.prompts_file:
        with open(args.prompts_file, encoding="utf-8") as f:
            lines = [l.strip() for l in f if l.strip()]
        prompts = [(line, {}) for line in lines]
        results = dispatch_many(
            prompts,
            model=args.model,
            host=args.host,
            max_workers=args.max_workers,
            read_only=args.read_only,
            dry_run=args.dry_run,
        )
        for prompt, reply in results:
            print(f"--- PROMPT: {prompt[:80]} ---")
            print(reply)
            print()
        return 0

    if args.prompt:
        reply = dispatch(
            args.prompt,
            model=args.model,
            host=args.host,
            read_only=args.read_only,
            dry_run=args.dry_run,
        )
        print(reply)
        return 0

    print("ERROR: provide a prompt or --prompts-file", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
