"""Internal Harness Run — Track-1 acceptance entrypoint (WQ-HARNESS-08).

Runs the governance harness against OBEXGATE's own environment and
persists machine-checkable acceptance artifacts. Runnable, not a one-off
session:

    python -m runtime.discovery.harness.internal_run \
        --agent-output-dir <dir> --repo-root <dir> --out-dir <dir> [--check]

Dispatch decoupling: the four reasoning agents are dispatched externally
(per the anti-fabrication brief discipline) and drop their findings as
``<agent_kind>.json`` files into ``--agent-output-dir``. This module
schema-validates them into ``Finding`` objects; a missing file is recorded
as agent-unavailable (capability honesty), a malformed one fails loud.

Evidence contract for the internal run: file evidence only —
``source_type="file"``, ``source`` = repo-relative path, ``locator`` =
``line:N``, ``observed_value`` = the exact stripped line text. The file
resolver re-reads the cited line; mismatch refutes, missing file is a
loud COULD_NOT_CHECK.

Acceptance (roadmap D3.5, machine-checkable via --check):
  1. report.json exists and is schema v2;
  2. zero unconfirmed findings presented as fact (every unconfirmed
     reference carries an explicit UNCONFIRMED label);
  3. run_log.json lists agents/scanners not run;
  4. counts in report and run log agree.
"""

from __future__ import annotations

import argparse
import json
import socket
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Mapping

from src.protocols.runtime.discovery.action_classifier import classify_agents
from src.protocols.runtime.discovery.agent_contracts import HarnessAgentKind
from src.protocols.runtime.discovery.harness.orchestrator import HarnessResult, run_harness
from src.protocols.runtime.discovery.schema import ScanResult, ScanSummary
from src.protocols.runtime.discovery.verification import EvidenceRef, Finding


_NOT_RUN_PROVIDERS = (
    "cloud_api", "aws_cloud", "azure_cloud", "gcp_cloud", "network",
    "container", "sbom", "api_key_inventory", "config_audit",
)


def live_host_scan() -> ScanResult:
    """Run the real credential-free HostProcessScanner; mark every other
    provider not_scanned (capability honesty)."""
    from src.protocols.runtime.discovery.redaction import redact_agent
    from src.protocols.runtime.discovery.scanners.host_process import HostProcessScanner

    environment_id = f"internal:{socket.gethostname()}"
    # Redaction gate at capture time (WQ-UNI-3562): parity with
    # ScannerEngine.run_scan (scanner.py:801) — this path bypasses the
    # engine, so it must apply the same redact_agent gate itself.
    agents = tuple(
        redact_agent(a) for a in HostProcessScanner().scan(environment_id)
    )
    return ScanResult(
        scan_id=f"internal-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
        environment_id=environment_id,
        scanned_at=datetime.now(timezone.utc).isoformat(),
        providers_used=("host_process",),
        discovered_agents=agents,
        risk_classifications=(),
        summary=ScanSummary(len(agents), 0, 0, 0, len(agents)),
        provider_statuses={p: "not_scanned" for p in _NOT_RUN_PROVIDERS},
    )


def load_agent_outputs(
    agent_output_dir: Path,
) -> tuple[dict[str, tuple[Finding, ...]], tuple[str, ...]]:
    """Load <kind>.json files into Finding tuples.

    Returns (findings_by_kind, missing_kinds). Malformed JSON or a finding
    that does not satisfy the Finding/EvidenceRef schema raises — fail-loud,
    never a silently empty agent.
    """
    findings_by_kind: dict[str, tuple[Finding, ...]] = {}
    missing: list[str] = []
    for kind in HarnessAgentKind:
        path = Path(agent_output_dir) / f"{kind.value}.json"
        if not path.exists():
            missing.append(kind.value)
            continue
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"agent output for {kind.value} is not valid JSON: {exc}"
            ) from exc
        try:
            findings = tuple(
                Finding(
                    finding_id=item["finding_id"],
                    claim=item["claim"],
                    severity=item["severity"],
                    evidence_refs=tuple(
                        EvidenceRef(**ref) for ref in item["evidence_refs"]
                    ),
                    reproduction=item["reproduction"],
                    producing_agent=item["producing_agent"],
                )
                for item in raw
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(
                f"agent output for {kind.value} violates the Finding schema: "
                f"{type(exc).__name__}: {exc}"
            ) from exc
        findings_by_kind[kind.value] = findings
    return findings_by_kind, tuple(missing)


def file_resolver_for(repo_root: Path) -> Callable[[EvidenceRef], str]:
    """Resolver that re-reads the cited repo line. Loud on every failure."""
    root = Path(repo_root)

    def resolve(ref: EvidenceRef) -> str:
        path = root / ref.source
        if not path.exists():
            raise FileNotFoundError(f"cited file does not exist: {ref.source}")
        if not ref.locator.startswith("line:"):
            raise ValueError(
                f"unsupported locator {ref.locator!r}; internal run uses line:N"
            )
        line_no = int(ref.locator.split(":", 1)[1])
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        if not (1 <= line_no <= len(lines)):
            raise ValueError(
                f"locator {ref.locator} out of range for {ref.source} "
                f"({len(lines)} lines)"
            )
        return lines[line_no - 1].strip()

    return resolve


def run_internal(
    *,
    agent_output_dir: Path,
    repo_root: Path,
    out_dir: Path,
    scan: Callable[[], ScanResult] = live_host_scan,
) -> HarnessResult:
    """Execute the internal run and persist acceptance artifacts."""
    findings_by_kind, missing = load_agent_outputs(Path(agent_output_dir))

    agent_runners: dict[HarnessAgentKind, Callable] = {}
    for kind in HarnessAgentKind:
        if kind.value not in findings_by_kind:
            continue  # absent -> orchestrator logs agents_unavailable
        payload = findings_by_kind[kind.value]
        if kind == HarnessAgentKind.control_design:
            agent_runners[kind] = lambda confirmed, _p=payload: _p
        else:
            agent_runners[kind] = lambda ctx, _p=payload: _p

    scan_result_holder: dict[str, ScanResult] = {}

    def scan_and_hold() -> ScanResult:
        sr = scan()
        scan_result_holder["sr"] = sr
        return sr

    result = run_harness(
        scan=scan_and_hold,
        profiler=lambda sr: classify_agents(sr, evidence={}),
        agent_runners=agent_runners,
        resolvers={"file": file_resolver_for(Path(repo_root))},
        environment_name="OBEXGATE internal",
    )

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(
        json.dumps(result.report.to_dict(), indent=2), encoding="utf-8")
    run_log = result.run_log.to_dict()
    run_log["provider_statuses"] = dict(
        scan_result_holder["sr"].provider_statuses)
    (out / "run_log.json").write_text(
        json.dumps(run_log, indent=2), encoding="utf-8")
    return result


def check_acceptance(out_dir: Path) -> tuple[bool, list[str]]:
    """Machine-checkable D3.5 acceptance over persisted artifacts."""
    out = Path(out_dir)
    issues: list[str] = []

    report_path = out / "report.json"
    log_path = out / "run_log.json"
    if not report_path.exists() or not log_path.exists():
        return False, ["report.json or run_log.json missing"]

    report = json.loads(report_path.read_text(encoding="utf-8"))
    run_log = json.loads(log_path.read_text(encoding="utf-8"))

    if report.get("schema_version") != "shadow_discovery_report.v2":
        issues.append(f"report is not v2: {report.get('schema_version')}")

    # No unconfirmed finding presented as fact: every row prose that
    # references a finding while unconfirmed findings exist must carry the
    # explicit UNCONFIRMED label next to that reference.
    unconfirmed_total = report.get("verification_summary", {}).get("unconfirmed", 0)
    for row in report.get("discovered_agents", []):
        prose = row.get("suggested_remediation", "")
        if "finding" in prose.lower() and unconfirmed_total:
            for chunk in prose.split(";"):
                if "finding" in chunk.lower() and "confirmed" not in chunk.lower():
                    issues.append(
                        f"unconfirmed finding presented without label: {chunk.strip()!r}"
                    )

    if "agents_unavailable" not in run_log or "provider_statuses" not in run_log:
        issues.append("run log missing capability-honesty fields")

    vs = report.get("verification_summary", {})
    if vs and run_log.get("confirmed_count") != vs.get("confirmed"):
        issues.append("report/run-log confirmed counts disagree")

    return (not issues), issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent-output-dir", required=True, type=Path)
    parser.add_argument("--repo-root", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--check", action="store_true",
                        help="run acceptance checks after the run")
    args = parser.parse_args(argv)

    result = run_internal(
        agent_output_dir=args.agent_output_dir,
        repo_root=args.repo_root,
        out_dir=args.out_dir,
    )
    print(f"run complete: {result.run_log.to_dict()}")
    if args.check:
        ok, issues = check_acceptance(args.out_dir)
        print("ACCEPTANCE:", "PASS" if ok else "FAIL")
        for issue in issues:
            print(" -", issue)
        return 0 if ok else 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())


def find_latest_harness_report(artifacts_dir: Path) -> dict | None:
    """Return the persisted v2 harness report dict, or None if absent.

    Read-only locator for the dashboard endpoint (WQ-HARNESS-10): no
    path-guessing in the server, no live dispatch — serves what a prior
    ``run_internal`` wrote to ``<artifacts_dir>/report.json``.
    """
    report_path = Path(artifacts_dir) / "report.json"
    if not report_path.exists():
        return None
    return json.loads(report_path.read_text(encoding="utf-8"))
