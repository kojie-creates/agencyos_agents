"""CBOM Report — WQ-UNI-3235 (reduced 2-framework scope).

CLI + library functions producing a Control Bill of Materials projection
over context/governance/control_inventory/inventory_v1.yaml.

In scope: EU AI Act (field: EU_AI_Act_article), NIST AI RMF (field: NIST_AI_RMF_function).
Deferred to WQ-UNI-3241: SOC 2 (TSC), GDPR (UK-GDPR), LGPD.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import yaml

TICKET = "WQ-UNI-3235"
DEFERRED_TICKET = "WQ-UNI-3241"

# Logical framework name -> source field on ControlEntry.
IN_SCOPE_FRAMEWORKS: dict[str, str] = {
    "EU AI Act": "EU_AI_Act_article",
    "NIST AI RMF": "NIST_AI_RMF_function",
}

DEFERRED_FRAMEWORKS: list[str] = [
    "SOC 2 (TSC)",
    "GDPR (UK-GDPR)",
    "LGPD",
]

DEFAULT_INVENTORY_PATH = (
    Path(__file__).resolve().parents[2]
    / "context"
    / "governance"
    / "control_inventory"
    / "inventory_v1.yaml"
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_inventory(path: Path) -> list[dict]:
    """Load controls list from inventory YAML.

    Raises FileNotFoundError if path missing, ValueError on parse error.
    """
    if not path.exists():
        raise FileNotFoundError(f"Inventory not found: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ValueError(f"Inventory parse error: {exc}") from exc
    if not isinstance(data, dict) or "controls" not in data:
        raise ValueError("Inventory missing 'controls' key")
    controls = data["controls"]
    if not isinstance(controls, list):
        raise ValueError("Inventory 'controls' must be a list")
    return controls


def build_report(
    controls: list[dict],
    framework_filter: Optional[str] = None,
) -> dict:
    """Build the CBOM report dict.

    framework_filter (optional): restrict the controls list and frameworks
    block to a single in-scope framework. Coverage_pct is still emitted
    for all in-scope frameworks (gap visibility).
    """
    if framework_filter is not None and framework_filter not in IN_SCOPE_FRAMEWORKS:
        raise ValueError(
            f"Unknown framework: {framework_filter!r}. "
            f"Valid options: {sorted(IN_SCOPE_FRAMEWORKS)}"
        )

    frameworks_block: dict[str, dict] = {
        name: {"in_scope": True, "source_field": field}
        for name, field in IN_SCOPE_FRAMEWORKS.items()
        if framework_filter is None or name == framework_filter
    }

    controls_out: list[dict] = []
    coverage_counts: dict[str, int] = {name: 0 for name in IN_SCOPE_FRAMEWORKS}
    no_in_scope: list[str] = []

    active_frameworks = (
        {framework_filter: IN_SCOPE_FRAMEWORKS[framework_filter]}
        if framework_filter is not None
        else IN_SCOPE_FRAMEWORKS
    )

    for entry in controls:
        covered: list[str] = []
        uncovered: list[str] = []
        # Coverage_pct is computed across ALL in-scope frameworks regardless of filter.
        for name, field in IN_SCOPE_FRAMEWORKS.items():
            if entry.get(field):
                coverage_counts[name] += 1

        for name, field in active_frameworks.items():
            if entry.get(field):
                covered.append(name)
            else:
                uncovered.append(name)

        if framework_filter is not None and framework_filter not in covered:
            # Filter out entries that don't satisfy the requested framework.
            continue

        controls_out.append(
            {
                "control_id": entry["control_id"],
                "title": entry["title"],
                "frameworks_covered": covered,
                "frameworks_uncovered_in_scope": uncovered,
            }
        )

        # No-in-scope is computed across full in-scope set (independent of filter).
        if not any(entry.get(f) for f in IN_SCOPE_FRAMEWORKS.values()):
            no_in_scope.append(entry["control_id"])

    total = len(controls)
    coverage_pct = {
        name: round((count / total) * 100.0, 2) if total else 0.0
        for name, count in coverage_counts.items()
    }
    if framework_filter is not None:
        coverage_pct = {framework_filter: coverage_pct[framework_filter]}

    # Deduplicate no_in_scope (loop above iterates once per control already, but defensive).
    no_in_scope = sorted(set(no_in_scope))

    deferred = [
        {"framework": name, "tracking_ticket": DEFERRED_TICKET}
        for name in DEFERRED_FRAMEWORKS
    ]

    scope_label = (
        f"2-framework (EU AI Act + NIST AI RMF) [filter={framework_filter}]"
        if framework_filter is not None
        else "2-framework (EU AI Act + NIST AI RMF)"
    )

    return {
        "generated_at": _utc_now_iso(),
        "ticket": TICKET,
        "scope": scope_label,
        "controls": controls_out,
        "frameworks": frameworks_block,
        "coverage_pct": coverage_pct,
        "gaps": {
            "controls_with_no_in_scope_framework": no_in_scope,
            "deferred_frameworks": deferred,
        },
    }


def _parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="cbom_report",
        description="Generate a CBOM (Control Bill of Materials) report (WQ-UNI-3235).",
    )
    parser.add_argument("--output", required=True, help="Output JSON path")
    parser.add_argument(
        "--framework",
        required=False,
        default=None,
        choices=sorted(IN_SCOPE_FRAMEWORKS),
        help="Optional framework filter (EU AI Act or NIST AI RMF)",
    )
    parser.add_argument(
        "--inventory",
        required=False,
        default=str(DEFAULT_INVENTORY_PATH),
        help="Inventory YAML path (default: context/governance/control_inventory/inventory_v1.yaml)",
    )
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = _parse_args(argv)
    inventory_path = Path(args.inventory)
    try:
        controls = load_inventory(inventory_path)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    try:
        report = build_report(controls, framework_filter=args.framework)
    except ValueError as exc:  # pragma: no cover -- argparse choices guards this path
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
