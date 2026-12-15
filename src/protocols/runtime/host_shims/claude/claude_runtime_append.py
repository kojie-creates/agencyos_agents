# claude_runtime_append.py

"""
Claude-local runtime append layer for InnerLight.

Purpose:
- append Claude-local kernel snapshot data to existing /runtime output
- preserve the current runtime contract
- let the new support layer prove itself before promotion
"""

from __future__ import annotations

from typing import Any

from .claude_runtime_snapshot import build_runtime_snapshot


def append_runtime_snapshot(
    base_runtime_output: str,
    router: Any,
) -> str:
    """
    Append Claude-local snapshot data to an existing /runtime payload.

    This is intentionally additive:
    - does not replace current runtime output
    - does not mutate router state
    - does not change command routing
    """
    snapshot = build_runtime_snapshot(router)
    kernel_state = snapshot.get("kernel_state", {}) or {}

    appended = [
        base_runtime_output.rstrip(),
        "",
        "CLAUDE LOCAL SNAPSHOT",
        "- model_host: claude",
        "- adapter: generic+claude",
        "",
        "CLAUDE KERNEL STATE",
        f"- mode: {kernel_state.get('mode', 'none') or 'none'}",
        f"- command: {kernel_state.get('command', 'none') or 'none'}",
        f"- validation_status: {kernel_state.get('validation_status', 'none') or 'none'}",
        f"- execution_status: {kernel_state.get('execution_status', 'none') or 'none'}",
        f"- blocked_stage: {kernel_state.get('blocked_stage', 'none') or 'none'}",
        f"- packaging_readiness: {kernel_state.get('packaging_readiness', 'none') or 'none'}",
        f"- execution_readiness: {kernel_state.get('execution_readiness', 'none') or 'none'}",
        f"- last_stable_event: {kernel_state.get('last_stable_event', 'none') or 'none'}",
    ]

    host_probe_results = kernel_state.get("host_probe_results") or {}
    if isinstance(host_probe_results, dict):
        appended.extend(
            [
                "",
                "CLAUDE HOST PROBE RESULTS",
                *(
                    [f"- {key}: {value}" for key, value in host_probe_results.items()]
                    if host_probe_results
                    else ["- none"]
                ),
            ]
        )

    notes = kernel_state.get("notes") or []
    if isinstance(notes, list):
        appended.extend(
            [
                "",
                "CLAUDE SNAPSHOT NOTES",
                *([f"- {item}" for item in notes] if notes else ["- none"]),
            ]
        )

    return "\n".join(appended).rstrip() + "\n"
