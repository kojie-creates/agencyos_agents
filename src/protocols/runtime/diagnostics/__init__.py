"""
runtime.diagnostics — Governance trend and diagnostic analytics.

Public API:
  compute_violation_trends   — week-over-week violation deltas
  rank_top_failing_controls   — controls ranked by FAIL frequency
  rank_risky_workflows        — workflows ranked by severity-weighted violation density
  aggregate_violations_by_control       — aggregate FAIL/block events per governance control across all workflows
  identify_systemic_weaknesses          — controls failing across 3+ workflows (systemic weaknesses)
  highlight_repeated_failure_patterns   — violation event types repeated 3+ times in a time window
  generate_predictive_alerts            — early-warning signals of governance drift (WQ-260)
"""

from src.protocols.runtime.diagnostics.governance_trends import (
    compute_violation_trends,
    rank_top_failing_controls,
    rank_risky_workflows,
)

from src.protocols.runtime.diagnostics.cross_workflow_risk import (
    aggregate_violations_by_control,
    identify_systemic_weaknesses,
    highlight_repeated_failure_patterns,
)

from src.protocols.runtime.diagnostics.predictive_alerts import (
    generate_predictive_alerts,
)


from src.protocols.runtime.diagnostics.governance_integrity_monitor import (
    check_rule_engine_health,
    detect_silent_failures,
    emit_health_attestation,
)
__all__ = [
    "compute_violation_trends",
    "rank_top_failing_controls",
    "rank_risky_workflows",
    "aggregate_violations_by_control",
    "identify_systemic_weaknesses",
    "highlight_repeated_failure_patterns",
    "generate_predictive_alerts",
    "check_rule_engine_health",
    "detect_silent_failures",
    "emit_health_attestation",
]