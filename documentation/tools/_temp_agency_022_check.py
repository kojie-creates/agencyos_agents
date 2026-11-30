"""
WQ-AGENCY-022 legacy check — write findings note and re-fetch to confirm.
"""
import sys
sys.stdout.reconfigure(encoding='utf-8')
from tools.ticketing import default_client

client = default_client()

# 1) Write findings note
note_body = (
    "LEGACY CHECK — 2026-05-16\n\n"
    "Evidence of monitoring/analytics work done by other tickets:\n\n"
    "EXISTING INFRASTRUCTURE (satisfied by other tickets):\n"
    "- API latency + error rates: runtime/metrics/collector.py "
    "(RequestMetricsCollector: p50/p95/p99 latency, error rate, throughput per named operation) — WQ-336\n"
    "- Critical event logging: runtime/metrics/event_logger.py "
    "(CriticalEventLogger: startup, shutdown, error, dependency_failure, health_degraded, recovered, rate_limit_breach) — WQ-336\n"
    "- Governance monitoring: runtime/governance_monitor/ (alert engine, monitor loop, snapshot store) — WQ-UNI-148 (closed)\n"
    "- Compliance monitoring: runtime/compliance/compliance_monitor.py — WQ-UNI-006 (closed)\n"
    "- Exception analytics: runtime/compliance/invariant/exception_analytics.py — WQ-UNI-166 (closed)\n"
    "- Usage visibility API: runtime/usage_visibility/metrics.py "
    "(event_counts, period summaries, compliance_rate) — WQ-UNI-219 (closed, but metering framework is STUB not wired)\n"
    "- Outcome/harm monitoring: runtime/outcome_monitor/ — closed\n"
    "- Drift monitoring: runtime/enforcement/drift_monitor.py — closed\n"
    "- Post-market monitoring engines: Art 72 (WQ-UNI-210 closed), Art 49 (WQ-UNI-3185 closed)\n"
    "- Observability dashboard: tools/watch_tickets.py — WQ-PIPE-06 (closed)\n"
    "- Health endpoint: runtime/entry/health.py — exists\n"
    "- Governance Friction and Bypass Telemetry: WQ-UNI-3364 (open, in flight)\n\n"
    "REMAINING GAPS (not satisfied by other work):\n"
    "1. No formal audit document/report of \"what metrics are currently instrumented\" — "
    "ticket asked for a baseline audit, never produced\n"
    "2. Enforcement gate pass/fail rates — not explicitly instrumented as a tracked metric; "
    "compliance monitors exist but aggregated pass/fail rate metric not built\n"
    "3. User activity metering — usage_visibility uses stub _get_metering_data() "
    "with TODO: Integrate with actual WQ-UNI-218 metering framework\n"
    "4. Launch date (May 7) has passed — no evidence that monitoring was audited or validated as launch-ready\n\n"
    "CONCLUSION: Partially satisfied. Core monitoring infrastructure exists, "
    "but the specific audit deliverable + enforcement gate pass/fail rates + user activity metering remain gaps. "
    "Route to Architect for gap scoping."
)

client.append_note(wq_id="WQ-AGENCY-022", author="legacy_check", body=note_body, kind="legacy_check")

# 2) Re-fetch to confirm note was written
ticket = client.get_ticket("WQ-AGENCY-022")
print(f"Re-fetch WQ-AGENCY-022: stage={ticket.stage}, status={ticket.status}, owner={ticket.current_owner}")

# 3) Update ticket: route to Architect, signal=partial
client.update_ticket(
    wq_id="WQ-AGENCY-022",
    stage="architect",
    status="blocked",
    metadata={"legacy_check": "partial_satisfied", "checked_at": "2026-05-16"}
)

# 4) Re-fetch and confirm
ticket2 = client.get_ticket("WQ-AGENCY-022")
print(f"After update: stage={ticket2.stage}, status={ticket2.status}, owner={ticket2.current_owner}")
print(f"metadata={ticket2.metadata}")
