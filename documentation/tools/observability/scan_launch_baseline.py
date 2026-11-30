"""WQ-AGENCY-022 launch-day monitoring baseline scanner.

Walks a fixed set of in-repo evidence sources and produces an honest
classification of monitoring signals as:

    "instrumented"  — evidence file(s) present and the signal is exposed
                      via an in-process surface or API endpoint.
    "partial"       — behavior exists (tests / code paths) but no
                      aggregate metric / dashboard / external sink.
    "missing"       — no evidence in-repo.

The scanner derives status from on-disk existence checks against a
declared evidence list per category. It does NOT report metric values,
fake traffic, or SLOs.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]

# (category_key, declared_status_when_all_present, evidence_paths, notes)
CATEGORIES: list[dict[str, Any]] = [
    {
        "key": "api_latency",
        "status_when_present": "instrumented",
        "evidence_paths": [
            "runtime/metrics/collector.py",
            "tools/mcp/server/main.py",
        ],
        "symbols": ["RequestMetricsCollector", "get_metrics_summary"],
        "endpoint": "GET /api/metrics",
        "limitation": "process-local; no multi-instance aggregation; no external exporter.",
    },
    {
        "key": "error_rate",
        "status_when_present": "instrumented",
        "evidence_paths": [
            "runtime/metrics/collector.py",
            "runtime/metrics/event_logger.py",
        ],
        "symbols": ["error_count", "error_rate", "CriticalEventKind"],
        "endpoint": "GET /api/metrics, GET /api/metrics/events",
        "limitation": "process-local counter + local JSONL event log; no alert routing.",
    },
    {
        "key": "user_activity",
        "status_when_present": "partial",
        "evidence_paths": [
            "monitor/usage.py",
            "runtime/usage_visibility",
        ],
        "symbols": [],
        "endpoint": None,
        "limitation": "metering store exists; not proven as launch-day dashboard metric.",
    },
    {
        "key": "enforcement_gate_pass_fail",
        "status_when_present": "partial",
        "evidence_paths": [
            "runtime/compliance/invariant",
            "tests/integration/test_agencyos_full_enforcement_pipeline.py",
            "tests/test_wq_uni_161_enforcement_gate_wiring.py",
            "tests/test_wq_uni_181_enforcement_gate_wiring.py",
        ],
        "symbols": [],
        "endpoint": None,
        "limitation": "behavior tested (allow/block/exception); no aggregate pass/fail metric exposed via /api/metrics.",
    },
    {
        "key": "critical_events",
        "status_when_present": "instrumented",
        "evidence_paths": [
            "runtime/metrics/event_logger.py",
        ],
        "symbols": [
            "STARTUP",
            "SHUTDOWN",
            "ERROR",
            "DEPENDENCY_FAILURE",
            "HEALTH_DEGRADED",
            "HEALTH_RECOVERED",
            "RATE_LIMIT_BREACH",
            "CONFIG_RELOAD",
        ],
        "endpoint": "GET /api/metrics/events",
        "limitation": "append-only JSONL; no external sink, no paging.",
    },
]

# Signals explicitly NOT covered by in-repo evidence — flagged honestly as
# launch-day gaps rather than silently omitted.
EXPLICIT_MISSING: list[dict[str, str]] = [
    {
        "signal": "external_metrics_exporter",
        "detail": "no Prometheus / OpenTelemetry / push-gateway integration in-repo.",
    },
    {
        "signal": "multi_instance_aggregation",
        "detail": "RequestMetricsCollector is process-local; no shared store.",
    },
    {
        "signal": "launch_day_dashboard",
        "detail": "no dashboard wiring for /api/metrics or /api/metrics/events.",
    },
    {
        "signal": "sli_slo_definitions",
        "detail": "no SLI/SLO document for latency, error rate, or gate pass/fail.",
    },
    {
        "signal": "alert_thresholds_and_paging",
        "detail": "no alert routing for metrics or critical-event log.",
    },
    {
        "signal": "aggregate_enforcement_gate_pass_fail_metric",
        "detail": "no aggregate counter exposed at /api/metrics for gate verdicts.",
    },
]


def _classify(category: dict[str, Any], root: Path) -> dict[str, Any]:
    evidence = []
    all_present = True
    any_present = False
    for rel in category["evidence_paths"]:
        p = root / rel
        present = p.exists()
        evidence.append({"path": rel, "present": present})
        if present:
            any_present = True
        else:
            all_present = False

    if all_present:
        status = category["status_when_present"]
    elif any_present:
        status = "partial"
    else:
        status = "missing"

    return {
        "category": category["key"],
        "status": status,
        "evidence_paths": evidence,
        "symbols": category["symbols"],
        "endpoint": category["endpoint"],
        "limitation": category["limitation"],
    }


def build_baseline(
    root: Path | None = None, *, fixed_timestamp: str | None = None
) -> dict[str, Any]:
    """Build the baseline dict. ``fixed_timestamp`` is used by sync tests."""
    root = root or REPO_ROOT
    categories = [_classify(c, root) for c in CATEGORIES]
    ts = fixed_timestamp or datetime.now(timezone.utc).isoformat()
    return {
        "wq_id": "WQ-AGENCY-022",
        "title": "Launch-Day Monitoring Baseline",
        "generated_at": ts,
        "scanner": "tools/observability/scan_launch_baseline.py",
        "categories": categories,
        "missing": EXPLICIT_MISSING,
        "notes": [
            "Baseline reports observability of signals, not signal values.",
            "No synthetic traffic, fake SLOs, or fake telemetry.",
            "Historical learning -> analytics handoff (row 1019) is context only.",
        ],
        "bypass_used": False,
        "bypass_detail": "none",
    }


def write_baseline(
    out_path: Path, *, root: Path | None = None, fixed_timestamp: str | None = None
) -> dict[str, Any]:
    data = build_baseline(root, fixed_timestamp=fixed_timestamp)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        default=str(
            REPO_ROOT / "docs" / "observability" / "launch_day_monitoring_baseline.json"
        ),
    )
    parser.add_argument(
        "--fixed-timestamp",
        default=None,
        help="Override generated_at (used by sync test).",
    )
    args = parser.parse_args()
    data = write_baseline(Path(args.out), fixed_timestamp=args.fixed_timestamp)
    summary = {c["category"]: c["status"] for c in data["categories"]}
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
