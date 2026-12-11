#!/usr/bin/env python3
"""
GPT handoff validation sweep for InnerLight.

Goal:
- run the GPT host wrapper path directly
- prove visible_path handoff can upgrade /client from blocked -> executed
- keep the shared runtime untouched
"""

from __future__ import annotations

import logging
import os
import re
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def extract_field(text: str, field: str) -> str:
    pattern = rf"^{re.escape(field)}:\s*(.+)$"
    match = re.search(pattern, text, flags=re.MULTILINE)
    return match.group(1).strip() if match else "none"


def main() -> int:
    # Visible-path proof for GPT host layer only.
    os.environ["INNERLIGHT_DELIVERY_MODE"] = "visible_path"
    os.environ["INNERLIGHT_VISIBLE_PATH_IS_USER_VISIBLE"] = "1"

    try:
        from src.protocols.runtime.host_shims.gpt.gpt_host_wrapper import process_user_turn
    except Exception as exc:
        logger.warning("gpt_handoff_validation_sweep: import failed: %s", exc)
        print("GPT HANDOFF VALIDATION SWEEP")
        print("RESULT: FAIL")
        print()
        print("IMPORT ERROR:")
        print(str(exc))
        return 1

    print("GPT HANDOFF VALIDATION SWEEP")
    print("Testing GPT wrapper delivery upgrade via visible_path.")
    print()

    cases = [
        "/profile chelsea-schoonover --save",
        "/client chelsea-schoonover",
        "/debug",
    ]

    outputs: dict[str, str] = {}

    for command in cases:
        output = process_user_turn(command)
        outputs[command] = output

        print("=" * 80)
        print(f"COMMAND: {command}")
        print("OUTPUT:")
        print(output.strip() or "<empty>")
        print()

    client_output = outputs["/client chelsea-schoonover"]
    debug_output = outputs["/debug"]

    client_status = extract_field(client_output, "status")
    client_blocked_stage = extract_field(client_output, "blocked_stage")

    debug_last_command = extract_field(debug_output, "last_command")
    debug_last_status = extract_field(debug_output, "last_status")
    debug_blocked_stage = extract_field(debug_output, "blocked_stage")

    failures: list[str] = []

    if client_status != "executed":
        failures.append(f"/client expected status executed | observed {client_status}")

    if client_blocked_stage != "none":
        failures.append(
            f"/client expected no blocked_stage | observed {client_blocked_stage}"
        )

    if debug_last_command != "/client":
        failures.append(
            f"/debug expected last_command /client | observed {debug_last_command}"
        )

    if debug_last_status != "executed":
        failures.append(
            f"/debug expected last_status executed | observed {debug_last_status}"
        )

    if debug_blocked_stage != "none":
        failures.append(
            f"/debug expected blocked_stage none | observed {debug_blocked_stage}"
        )

    print("=" * 80)
    print(f"FINAL RESULT: {'PASS' if not failures else 'FAIL'}")

    if failures:
        print()
        print("FAILURES:")
        for item in failures:
            print(f"- {item}")
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
