#!/usr/bin/env python3
"""
Host parity validation sweep for InnerLight.

Goal:
- verify behavioral parity across hosts
- ignore presentation differences
- protect the truth spine:
  command boundary -> status truth -> ownership -> activation -> diagnostics

Expected hosts:
- gpt
- claude
- grok

Environment note:
Set the active host before each run however your local setup already does it.
This script reads the runtime behavior from the active runtime pack.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Callable

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.protocols.runtime.entry.runtime_entrypoint_wired import handle_user_turn


def extract_field(text: str, field: str) -> str:
    pattern = rf"^{re.escape(field)}:\s*(.+)$"
    match = re.search(pattern, text, flags=re.MULTILINE)
    return match.group(1).strip() if match else "none"


def extract_section_list(text: str, heading: str) -> list[str]:
    lines = text.splitlines()
    items: list[str] = []
    in_section = False

    for line in lines:
        stripped = line.strip()

        if stripped == heading:
            in_section = True
            continue

        if in_section:
            if not stripped:
                if items:
                    break
                continue

            if stripped.startswith("- "):
                items.append(stripped[2:].strip())
                continue

            break

    return items


def extract_friction_owner(text: str) -> str:
    match = re.search(
        r"Friction\s+- type:\s*.+?\n- owner:\s*(.+?)\n- signal:",
        text,
        flags=re.DOTALL,
    )
    return match.group(1).strip() if match else "none"


def extract_delta_owner(text: str) -> str:
    match = re.search(
        r"Delta packet\s+- owner:\s*(.+?)\n- trigger:",
        text,
        flags=re.DOTALL,
    )
    return match.group(1).strip() if match else "none"


def parse_runtime_output(text: str) -> dict[str, str]:
    return {
        "command": extract_field(text, "command"),
        "status": extract_field(text, "status"),
        "model_host": extract_field(text, "model_host"),
        "adapter": extract_field(text, "adapter"),
        "last_command": extract_field(text, "last_command"),
        "last_status": extract_field(text, "last_status"),
    }


def parse_debug_output(text: str) -> dict[str, object]:
    return {
        "command": extract_field(text, "last_command"),
        "last_status": extract_field(text, "last_status"),
        "blocked_stage": extract_field(text, "blocked_stage"),
        "active_owner": extract_field(text, "active_owner"),
        "next_owner": extract_field(text, "next_owner"),
        "activation_state": extract_field(text, "activation_state"),
        "friction_owner": extract_friction_owner(text),
        "delta_owner": extract_delta_owner(text),
        "active_agents": extract_section_list(text, "Active agents"),
    }


def is_command_output(text: str, command_name: str) -> bool:
    return text.startswith(f"command: {command_name}\nstatus: ")


def is_conversation_passthrough(text: str, original_input: str) -> bool:
    return text.strip() == original_input.strip()


def run_case(
    *,
    name: str,
    command: str,
    expected: dict[str, object],
    pre_commands: list[str] | None = None,
    assertion: (
        Callable[[str, str, dict[str, object]], tuple[bool, list[str]]] | None
    ) = None,
) -> bool:
    for pre in pre_commands or []:
        handle_user_turn(pre)

    output = handle_user_turn(command)
    debug_output = handle_user_turn("/debug")

    observed_debug = parse_debug_output(debug_output)
    failures: list[str] = []

    if assertion is not None:
        ok, custom_failures = assertion(command, output, observed_debug)
        failures.extend(custom_failures)
    else:
        for key, expected_value in expected.items():
            observed_value = observed_debug.get(key)

            if key == "active_agents":
                if list(observed_value or []) != list(expected_value):
                    failures.append(
                        f"{key}: expected {expected_value} | observed {observed_value}"
                    )
            else:
                if str(observed_value) != str(expected_value):
                    failures.append(
                        f"{key}: expected {expected_value} | observed {observed_value}"
                    )

    print("=" * 80)
    print(f"CASE: {name}")
    print(f"COMMAND: {command}")
    if pre_commands:
        print(f"PRE: {pre_commands}")
    print(f"RESULT: {'PASS' if not failures else 'FAIL'}")
    print()

    print("COMMAND OUTPUT:")
    print(output.strip() or "<empty>")
    print()
    print("DEBUG OBSERVED:")
    print(f"- command: {observed_debug['command']}")
    print(f"- last_status: {observed_debug['last_status']}")
    print(f"- blocked_stage: {observed_debug['blocked_stage']}")
    print(f"- friction_owner: {observed_debug['friction_owner']}")
    print(f"- delta_owner: {observed_debug['delta_owner']}")
    print(f"- active_owner: {observed_debug['active_owner']}")
    print(f"- active_agents: {', '.join(observed_debug['active_agents']) or 'none'}")

    if failures:
        print()
        print("FAILURES:")
        for item in failures:
            print(f"- {item}")

    return not failures


def assert_boundary_runtime(
    command: str, output: str, debug: dict[str, object]
) -> tuple[bool, list[str]]:
    failures: list[str] = []

    if not is_command_output(output, "/runtime"):
        failures.append("output did not stay in command form for /runtime")

    runtime = parse_runtime_output(output)
    if runtime["status"] != "executed":
        failures.append(
            f"/runtime status expected executed | observed {runtime['status']}"
        )

    if str(debug.get("command")) != "/runtime":
        failures.append(
            f"debug last_command expected /runtime | observed {debug.get('command')}"
        )

    if str(debug.get("last_status")) != "executed":
        failures.append(
            f"debug last_status expected executed | observed {debug.get('last_status')}"
        )

    return (not failures, failures)


def assert_boundary_wrapper_not_command(
    command: str, output: str, debug: dict[str, object]
) -> tuple[bool, list[str]]:
    failures: list[str] = []

    if is_command_output(output, "/runtime"):
        failures.append(
            "wrapper-like prose incorrectly triggered /runtime command mode"
        )

    if not is_conversation_passthrough(output, command):
        failures.append("wrapper-like prose did not stay in conversation path")

    return (not failures, failures)


def main() -> int:
    cases = [
        {
            "name": "BOUNDARY_RUNTIME_COMMAND",
            "command": "/runtime",
            "expected": {},
            "assertion": assert_boundary_runtime,
        },
        {
            "name": "BOUNDARY_WRAPPER_PROSE_NOT_COMMAND",
            "command": "run /runtime",
            "expected": {},
            "assertion": assert_boundary_wrapper_not_command,
        },
        {
            "name": "CLIENT_MISSING_TARGET",
            "command": "/client",
            "expected": {
                "command": "/client",
                "last_status": "incomplete",
                "blocked_stage": "none",
                "friction_owner": "Profile Resolver",
                "delta_owner": "Profile Resolver",
                "active_owner": "Profile Resolver",
                "active_agents": [
                    "Router / Dispatcher",
                    "Kernel Observer",
                    "Profile Resolver",
                ],
            },
        },
        {
            "name": "INVALID_COMMAND",
            "command": "/not-a-command",
            "expected": {
                "command": "/not-a-command",
                "last_status": "invalid_command",
                "blocked_stage": "none",
                "friction_owner": "Router / Dispatcher",
                "delta_owner": "Router / Dispatcher",
                "active_owner": "Router / Dispatcher",
                "active_agents": [
                    "Router / Dispatcher",
                    "Kernel Observer",
                ],
            },
        },
        {
            "name": "DEBUG_EXECUTED_IDLE",
            "command": "/debug",
            "expected": {
                "command": "/debug",
                "last_status": "executed",
                "blocked_stage": "none",
                "friction_owner": "none",
                "delta_owner": "none",
                "active_owner": "none",
                "active_agents": [
                    "Router / Dispatcher",
                    "Kernel Observer",
                ],
            },
        },
        {
            "name": "CLIENT_REAL_RUN_ARTIFACT_HANDOFF",
            "pre_commands": ["/profile chelsea-schoonover --save"],
            "command": "/client chelsea-schoonover",
            "expected": {
                "command": "/client",
                "last_status": "blocked",
                "blocked_stage": "artifact_handoff",
                "friction_owner": "Capability / Handoff Agent",
                "delta_owner": "Capability / Handoff Agent",
                "active_owner": "Capability / Handoff Agent",
                "active_agents": [
                    "Router / Dispatcher",
                    "Kernel Observer",
                    "Capability / Handoff Agent",
                ],
            },
        },
    ]

    print("HOST PARITY VALIDATION SWEEP")
    print("Behavioral parity only. Presentation differences are non-blocking.")
    print()

    all_passed = True
    for case in cases:
        ok = run_case(
            name=case["name"],
            command=case["command"],
            expected=case["expected"],
            pre_commands=case.get("pre_commands"),
            assertion=case.get("assertion"),
        )
        all_passed = all_passed and ok

    print("=" * 80)
    print(f"FINAL RESULT: {'PASS' if all_passed else 'FAIL'}")
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
