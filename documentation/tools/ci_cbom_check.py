"""CI CBOM Check — WQ-UNI-284.

Detects new untracked crypto primitives introduced by a branch.

Usage:
    python tools/ci_cbom_check.py
    python tools/ci_cbom_check.py --baseline path/to/baseline_cbom.json

Exit codes:
    0 — no untracked new primitives (or no baseline provided)
    1 — new primitives found without ticket_ref or wq_id
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _get_prop(component: dict, name: str) -> str:
    """Return the value of a named property from a CycloneDX component, or ''."""
    for prop in component.get("properties", []):
        if prop.get("name") == name:
            return prop.get("value") or ""
    return ""


def _is_tracked(component: dict) -> bool:
    """Return True if the component has a non-empty ticket_ref or wq_id property."""
    return bool(_get_prop(component, "ticket_ref") or _get_prop(component, "wq_id"))


def load_cbom(path: str) -> dict:
    """Load a CBOM JSON file and return the parsed dict."""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def generate_current_cbom() -> dict:
    """Import and call the CBOM generator, returning the current inventory."""
    # Import here so the function can be patched in tests
    from src.protocols.runtime.compliance.cbom_generator import CBOMGenerator
    return CBOMGenerator().generate()


def compute_new_primitives(current: dict, baseline: dict) -> list[dict]:
    """Return components in current that are not present in baseline (by id)."""
    baseline_ids = {c["id"] for c in baseline.get("components", [])}
    return [c for c in current.get("components", []) if c["id"] not in baseline_ids]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="CI check: detect new untracked crypto primitives on a branch."
    )
    parser.add_argument(
        "--baseline",
        metavar="FILE",
        help="Path to main-branch CBOM JSON file for comparison.",
    )
    args = parser.parse_args(argv)

    current = generate_current_cbom()

    if args.baseline is None:
        print(json.dumps(current, indent=2))
        return 0

    baseline = load_cbom(args.baseline)
    new_primitives = compute_new_primitives(current, baseline)

    if not new_primitives:
        print("CBOM check passed: no new crypto primitives detected.")
        return 0

    untracked = [c for c in new_primitives if not _is_tracked(c)]

    if not untracked:
        print(
            f"CBOM check passed: {len(new_primitives)} new primitive(s) found, "
            "all have ticket_ref or wq_id."
        )
        return 0

    print(
        f"CBOM check FAILED: {len(untracked)} new primitive(s) lack ticket_ref or wq_id:"
    )
    for c in untracked:
        print(f"  id={c['id']}  name={c.get('name', '')}  type={c.get('type', '')}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
