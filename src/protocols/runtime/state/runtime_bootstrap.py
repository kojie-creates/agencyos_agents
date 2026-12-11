#!/usr/bin/env python3
"""
InnerLight drag-and-drop bootstrap launcher.

What this does:
- guarantees slash commands enter through the real runtime boundary
- creates runtime directories
- resolves and prints host environment
- gives one drop-in entrypoint for new projects
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


# --- DIRECTORY BOOTSTRAP ------------------------------------------------


def ensure_runtime_dirs(runtime_root: str | Path) -> dict[str, Path]:
    root = Path(runtime_root).resolve()

    runtime_state = root / "runtime_state"
    profiles = runtime_state / "profiles"
    staged = root / "staged"
    artifacts = root / "artifacts"
    delivered = artifacts / "delivered"

    for path in [runtime_state, profiles, staged, artifacts, delivered]:
        path.mkdir(parents=True, exist_ok=True)

    return {
        "runtime_root": root,
        "runtime_state": runtime_state,
        "profiles": profiles,
        "staged": staged,
        "artifacts": artifacts,
        "delivered": delivered,
    }


# --- INIT LAYER ---------------------------------------------------------


def _load_runtime_modules():
    from src.protocols.runtime.state.runtime_bootstrap import ensure_runtime_dirs
    from src.protocols.runtime.diagnostics.host_environment import resolve_host_environment

    return ensure_runtime_dirs, resolve_host_environment


def initialize_runtime_environment(runtime_root: Path) -> dict[str, object]:
    ensure_runtime_dirs, resolve_host_environment = _load_runtime_modules()

    paths = ensure_runtime_dirs(
        runtime_root
    )  # ← creates dirs :contentReference[oaicite:0]{index=0}
    host_env = resolve_host_environment(runtime_root)

    # WQ-UNI-3178: Initialize TenantResourcePoolManager for per-tenant isolation
    _init_tenant_resource_pools()

    return {
        "paths": paths,
        "host_env": host_env,
    }


def _init_tenant_resource_pools() -> None:
    """Initialize the TenantResourcePoolManager during bootstrap.

    WQ-UNI-3178: Creates the global tenant resource pool manager and wires
    it into PostgresBackend for per-tenant connection pool isolation.
    Runs silently if PostgresBackend is not yet configured.
    """
    try:
        from src.protocols.runtime.resource_pool import TenantResourcePoolManager

        pool_manager = TenantResourcePoolManager(
            max_workers_per_tenant=4,
            max_connections_per_tenant=2,
        )
        # Make pool_manager available to the runtime
        import runtime.state as runtime_state

        runtime_state._tenant_pool_manager = pool_manager  # type: ignore[attr-defined]
    except Exception:
        # Non-fatal: per-tenant pools are an optimization, not a requirement
        pass


def _render_env_summary(env: dict[str, object]) -> str:
    paths = env["paths"]
    host = env["host_env"]

    return "\n".join(
        [
            "INNERLIGHT BOOTSTRAP — environment initialized",
            "",
            f"runtime_root: {paths['runtime_root']}",
            f"runtime_state: {paths['runtime_state']}",
            f"profiles: {paths['profiles']}",
            f"staged: {paths['staged']}",
            f"artifacts: {paths['artifacts']}",
            f"delivered: {paths['delivered']}",
            "",
            f"staging_root: {host.get('staging_root', 'none')}",
            f"staging_mode: {host.get('staging_mode', 'none')}",
            f"delivery_mode: {host.get('delivery_mode', 'none')}",
            f"delivery_access_confirmed: {host.get('delivery_access_confirmed', False)}",
            f"supports_user_visible_paths: {host.get('supports_user_visible_paths', False)}",
            f"downloadable_artifact_handoff: {host.get('downloadable_artifact_handoff', False)}",
        ]
    )


# --- EXECUTION LAYER ----------------------------------------------------


def _load_runtime_handler():
    try:
        from src.protocols.runtime.host_shims.gpt.gpt_host_wrapper import process_user_turn

        return process_user_turn, "gpt_host_wrapper"
    except Exception:
        pass

    try:
        from src.protocols.runtime.entry.runtime_entrypoint_wired import handle_user_turn

        return handle_user_turn, "wired_entrypoint"
    except Exception as exc:
        raise RuntimeError(
            "Runtime boundary not found. Missing runtime_entrypoint_wired.py or gpt_host_wrapper.py"
        ) from exc


def run_innerlight(user_input: str) -> tuple[str, str]:
    handler, source = _load_runtime_handler()
    result = handler(user_input)
    return (result if isinstance(result, str) else str(result), source)


# --- CLI ---------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Initialize InnerLight and run through the runtime boundary."
    )
    parser.add_argument("user_input", nargs="*")
    parser.add_argument("--init-only", action="store_true")
    parser.add_argument("--show-env", action="store_true")
    args = parser.parse_args()

    try:
        env = initialize_runtime_environment(CURRENT_DIR)
    except Exception as exc:
        print(
            "command: system\n"
            "status: blocked\n"
            "reason: bootstrap_initialization_failed\n"
            f"detail: {exc}"
        )
        return 2

    if args.init_only:
        print(_render_env_summary(env))
        return 0

    raw_input = " ".join(args.user_input).strip()

    if not raw_input:
        print(_render_env_summary(env))
        print("\nUsage:")
        print('  python innerlight_bootstrap.py "/help"')
        return 1

    if args.show_env:
        print(_render_env_summary(env))
        print("\n---\n")

    try:
        output, source = run_innerlight(raw_input)
        print(output.rstrip())
        return 0
    except Exception as exc:
        print(
            "command: system\n"
            "status: blocked\n"
            "reason: execution_failed\n"
            f"detail: {exc}"
        )
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
