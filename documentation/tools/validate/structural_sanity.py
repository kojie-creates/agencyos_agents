#!/usr/bin/env python3
"""Gate: Architect stage entry. Ensures ticket has minimum viable structure."""
import sys
import re

try:  # works as `python tools/validate/structural_sanity.py` and as a package import
    from tools.validate.ticket_id import TICKET_ID_RE
except ImportError:
    from ticket_id import TICKET_ID_RE


def main():
    handoff_path = sys.argv[1] if len(sys.argv) > 1 else None
    if not handoff_path:
        print("FAIL: No handoff file provided")
        sys.exit(1)

    with open(handoff_path, encoding="utf-8", errors="replace") as f:
        content = f.read()

    checks = {
        "wq_id present": bool(TICKET_ID_RE.search(content)),
        "goal present": "task_goal:" in content or "Stop condition" in content or "## Task" in content,
        "scope present": "excluded_scope:" in content or "does NOT do" in content or "explicitly NOT" in content,
        "outputs present": "inputs:" in content or "File:line targets" in content or "Target table" in content,
    }

    all_pass = True
    for name, ok in checks.items():
        status = "PASS" if ok else "FAIL"
        if not ok:
            all_pass = False
        print(f"  {status}: {name}")

    if all_pass:
        print("Gate PASS: structural sanity OK")
        sys.exit(0)
    else:
        print("Gate FAIL: structural sanity — fix above failures before architect stage")
        sys.exit(2)

if __name__ == "__main__":
    main()
