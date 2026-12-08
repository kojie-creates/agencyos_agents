#!/usr/bin/env python3
"""
Deprecated compatibility shim.

The context router implementation is host_router.py.
This file re-exports the context router symbols to avoid duplicate-router
ambiguity during migration.
"""

from __future__ import annotations

from .host_router import (
    CommandContext,
    HostRouter,
    HostRouterError,
    RouteResult,
    demo_model_executor,
)

__all__ = [
    "CommandContext",
    "HostRouter",
    "HostRouterError",
    "RouteResult",
    "demo_model_executor",
]


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Deprecated shim. Runs the context InnerLight host router."
    )
    parser.add_argument("input", help="Raw user input")
    parser.add_argument(
        "--runtime-root",
        default="/mnt/data",
        help="Path containing runtime pack files",
    )
    parser.add_argument("--allow-legacy-commands", action="store_true")
    args = parser.parse_args()

    router = HostRouter(
        args.runtime_root,
        model_executor=demo_model_executor,
        allow_legacy_commands=args.allow_legacy_commands,
    )
    result = router.route(args.input)
    print(result.response_text or "")
