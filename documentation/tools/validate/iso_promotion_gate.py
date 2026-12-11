#!/usr/bin/env python3
"""ISO 42001 Promotion Gate CLI -- WQ-UNI-3535.

Usage: python tools/validate/iso_promotion_gate.py

Runs the full promotion gate check suite and exits with 0 (pass) or 1 (fail).
Use --json for machine-readable output.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.protocols.runtime.compliance.iso_42001.promotion_gate import PromotionGate


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    json_output = "--json" in argv

    gate = PromotionGate()
    result = gate.run()

    if json_output:
        print(json.dumps(result.to_dict(), indent=2))
    else:
        print(gate.run_and_report())

    return 0 if result.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
