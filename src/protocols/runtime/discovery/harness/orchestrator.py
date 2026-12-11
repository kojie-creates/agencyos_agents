"""Governance-Harness Orchestrator (WQ-HARNESS-05).

The Glasswing-pattern loop for OBEXGATE:

    1. MAP      injected scan() -> ScanResult                [deterministic]
    2. PROFILE  injected profiler -> ActionProfile[]         [deterministic]
    3. DISPATCH injected agent runners -> Finding[]          [AI, bounded]
    4. VERIFY   every Finding -> verify_finding (D0.3)       [independent]
    5. TRIAGE   CONFIRMED kept / REFUTED dropped / CNC labelled unconfirmed
    6. CONTROL  Control-Design over CONFIRMED only -> gates; also verified
    7. REPORT   ShadowAgentDiscoveryReport v2 (additive)

Control flow is deterministic code. AI lives only inside the injected
steps, and every AI output passes contract validation (D0.4) plus the
finding-verification gate (D0.3) before it influences later steps.
Verification runs per-agent batch as findings are produced — no global
barrier across agents.

Capability honesty: a missing agent runner is logged in the run log
(``agents_unavailable``), never silently skipped. No silent caps.

A ContractViolation from any agent is fail-loud: the run aborts rather
than shipping output from an agent that broke its contract.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Mapping

from src.protocols.runtime.discovery.action_profile import ActionProfile
from src.protocols.runtime.discovery.agent_contracts import (
    HarnessAgentKind,
    validate_agent_output,
)
from src.protocols.runtime.discovery.report_generator import build_harness_report_rows
from src.protocols.runtime.discovery.schema import ScanResult, ShadowAgentDiscoveryReport
from src.protocols.runtime.discovery.verification import (
    Finding,
    Resolver,
    TriageResult,
    VerificationResult,
    triage_findings,
    verify_finding,
)


@dataclass(frozen=True)
class HarnessRunLog:
    """Capability-honest record of what a harness run did and did not do.

    Fields:
        scanners_run        -- providers the scan step reported using.
        agents_run          -- agent kinds dispatched.
        agents_unavailable  -- agent kinds with no runner (logged, not silent).
        findings_total      -- findings produced across reasoning agents.
        confirmed_count     -- findings the D0.3 gate confirmed.
        refuted_count       -- findings refuted and dropped.
        unconfirmed_count   -- COULD_NOT_CHECK findings (labelled only).
        notes               -- anything bounded/skipped, stated explicitly.
    """
    scanners_run: tuple[str, ...]
    agents_run: tuple[str, ...]
    agents_unavailable: tuple[str, ...]
    findings_total: int
    confirmed_count: int
    refuted_count: int
    unconfirmed_count: int
    notes: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "scanners_run": list(self.scanners_run),
            "agents_run": list(self.agents_run),
            "agents_unavailable": list(self.agents_unavailable),
            "findings_total": self.findings_total,
            "confirmed_count": self.confirmed_count,
            "refuted_count": self.refuted_count,
            "unconfirmed_count": self.unconfirmed_count,
            "notes": list(self.notes),
        }


@dataclass(frozen=True)
class HarnessResult:
    """Complete output of one harness run."""
    scan_result: ScanResult
    action_profiles: tuple[ActionProfile, ...]
    triage: TriageResult
    verification_results: tuple[VerificationResult, ...]
    control_findings: tuple[Finding, ...]
    run_log: HarnessRunLog
    report: ShadowAgentDiscoveryReport


_REASONING_KINDS = (
    HarnessAgentKind.privacy_data_exposure,
    HarnessAgentKind.jurisdiction,
    HarnessAgentKind.evidence_gap,
)


def _dispatch_and_verify(
    kind: HarnessAgentKind,
    raw_findings: tuple[Finding, ...],
    resolvers: Mapping[str, Resolver],
) -> tuple[tuple[Finding, ...], tuple[VerificationResult, ...]]:
    """Contract-validate one agent's output, then verify each finding
    immediately (per-batch — no cross-agent barrier)."""
    findings = validate_agent_output(kind, raw_findings)
    results = tuple(
        verify_finding(f, resolvers=resolvers) for f in findings
    )
    return findings, results


def run_harness(
    *,
    scan: Callable[[], ScanResult],
    profiler: Callable[[ScanResult], tuple[ActionProfile, ...]],
    agent_runners: Mapping[HarnessAgentKind, Callable],
    resolvers: Mapping[str, Resolver],
    environment_name: str = "internal",
) -> HarnessResult:
    """Run the full map->profile->dispatch->verify->triage->control->report
    loop. See module docstring for the contract."""
    # 1. MAP
    scan_result = scan()

    # 2. PROFILE
    action_profiles = profiler(scan_result)

    # 3+4. DISPATCH reasoning agents; verify per batch
    agents_run: list[str] = []
    agents_unavailable: list[str] = []
    all_findings: list[Finding] = []
    all_results: list[VerificationResult] = []
    for kind in _REASONING_KINDS:
        runner = agent_runners.get(kind)
        if runner is None:
            agents_unavailable.append(kind.value)
            continue
        agents_run.append(kind.value)
        findings, results = _dispatch_and_verify(
            kind, tuple(runner({
                "scan_result": scan_result,
                "action_profiles": action_profiles,
            })), resolvers,
        )
        all_findings.extend(findings)
        all_results.extend(results)

    # 5. TRIAGE
    triage = triage_findings(
        findings=tuple(all_findings), results=tuple(all_results)
    )

    # 6. CONTROL — consumes CONFIRMED only; its output is verified too
    control_findings: tuple[Finding, ...] = ()
    control_runner = agent_runners.get(HarnessAgentKind.control_design)
    if control_runner is None:
        agents_unavailable.append(HarnessAgentKind.control_design.value)
    else:
        agents_run.append(HarnessAgentKind.control_design.value)
        raw = tuple(control_runner(triage.confirmed) or ())
        findings, results = _dispatch_and_verify(
            HarnessAgentKind.control_design, raw, resolvers
        )
        control_triage = triage_findings(findings=findings, results=results)
        control_findings = control_triage.confirmed
        all_results.extend(results)

    # 7. REPORT (v2, additive)
    run_log = HarnessRunLog(
        scanners_run=scan_result.providers_used,
        agents_run=tuple(agents_run),
        agents_unavailable=tuple(agents_unavailable),
        findings_total=len(all_findings),
        confirmed_count=len(triage.confirmed),
        refuted_count=len(triage.refuted_dropped),
        unconfirmed_count=len(triage.unconfirmed),
    )
    report = ShadowAgentDiscoveryReport(
        report_id=str(uuid.uuid4()),
        scan_id=scan_result.scan_id,
        generated_at=datetime.now(timezone.utc).isoformat(),
        environment_id=scan_result.environment_id,
        environment_name=environment_name,
        summary=scan_result.summary,
        discovered_agents=build_harness_report_rows(
            scan_result, action_profiles, triage,
            tuple(all_results),
        ),
        executive_summary=(
            f"Harness run: {run_log.findings_total} finding(s) — "
            f"{run_log.confirmed_count} confirmed, "
            f"{run_log.refuted_count} refuted (dropped), "
            f"{run_log.unconfirmed_count} unconfirmed (labelled). "
            f"{len(control_findings)} verified control recommendation(s)."
        ),
        schema_version="shadow_discovery_report.v2",
        action_profiles=action_profiles,
        verification_summary={
            "confirmed": run_log.confirmed_count,
            "refuted_dropped": run_log.refuted_count,
            "unconfirmed": run_log.unconfirmed_count,
        },
        harness_run_log=run_log.to_dict(),
    )

    return HarnessResult(
        scan_result=scan_result,
        action_profiles=action_profiles,
        triage=triage,
        verification_results=tuple(all_results),
        control_findings=control_findings,
        run_log=run_log,
        report=report,
    )
