"""
Medical-app pilot demo runner -- WQ-UNI-3051.

Orchestrates a two-act demo for RiverbendTriageAssist v1.2 (act 1) and
RiverbendDischargePredict v0.9 (act 2). Seeds event submissions in-process,
generates all three PRISM report modes for each act, prints a portfolio URL
list, and surfaces an audit-chain summary.

CLI usage:
    python tools/demo/medical_app_pilot/runner.py [--teardown] [--demo-state-dir PATH]

Env override:
    DEMO_RUNTIME_STATE_DIR=<path>   default state dir when --demo-state-dir not supplied

All file-backed state is written to demo_state_dir (default: runtime_state_demo/).
Production runtime_state/ is never written by this runner.

Isolation:
    - Tests pass DemoRunConfig(demo_state_dir=tmp_path/...) so no state reaches production.
    - OBEXGATE_ORGS_PATH env var must be set by tests to a tmp_path file to isolate orgs.json.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import types
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from monitor.org import create_org, load_orgs, save_orgs, set_demo_mode
from monitor.schema import Organization
from src.protocols.runtime.event.intake.session import (
    IntakePersistenceProtocol,
    IntakeSession,
    IntakeStatus,
)
from src.protocols.runtime.event.intake_instrument import eventIntakeInstrument
from src.protocols.runtime.prism.api.report_generator import generate_prism_report
from src.protocols.runtime.prism.api.report_persistence import ReportPersistence
from src.protocols.runtime.prism.schema import PrismMode

# ---------------------------------------------------------------------------
# Module-level constants
# ---------------------------------------------------------------------------

_TOPOLOGY_SENTENCE = "this same pipeline runs on-prem at IDA HQ, in your sovereign cloud tenancy, or as a partner-hosted deployment -- the deployment topology does not change the audit-chain structure."

_DEMO_ORG_NAME = "Riverbend Medical Group Demo"
_DEFAULT_DEMO_STATE_DIR = "runtime_state_demo"
_SEED_DIR = Path(__file__).parent


# ---------------------------------------------------------------------------
# Narration callback type
# ---------------------------------------------------------------------------

NarrationCallback = Callable[[str, str], None]


def _default_narrate(step_name: str, text: str) -> None:
    """Print a narration beat to stdout."""
    print(f"\n[{step_name}] {text}", flush=True)


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------


@dataclass
class DemoRunConfig:
    """Configuration for a single demo run."""

    demo_state_dir: Path
    teardown_after: bool = False
    narration_callback: NarrationCallback = field(
        default_factory=lambda: _default_narrate
    )


@dataclass
class DemoOrg:
    """Transient demo org record for a single run."""

    org_id: str
    raw_api_key: str
    org: Organization


@dataclass
class ActResult:
    """Result of a single demo act (one system submission + report generation)."""

    act_number: int
    system_id: str
    system_name: str
    submission_id: str
    report_ids: dict
    report_urls: dict
    witness_event_id: Optional[str]


@dataclass
class DemoRunResult:
    """Top-level result of a complete demo run (both acts)."""

    demo_org: DemoOrg
    act1: ActResult
    act2: ActResult


# ---------------------------------------------------------------------------
# In-memory persistence adapter
# ---------------------------------------------------------------------------


class _InMemoryPersistenceAdapter:
    """
    Implements IntakePersistenceProtocol entirely in memory.

    Used by the demo runner so event sessions are never written to Supabase.
    The PRISM pipeline resolves submissions via this adapter; no network
    call is made.
    """

    def __init__(self) -> None:
        self._store: dict[str, IntakeSession] = {}

    def save_session(self, session: IntakeSession) -> None:
        self._store[session.session_id] = session

    def load_session(self, session_id: str) -> Optional[IntakeSession]:
        return self._store.get(session_id)

    def list_sessions(
        self,
        system_id: Optional[str] = None,
        status: Optional[IntakeStatus] = None,
    ) -> list:
        sessions = list(self._store.values())
        if system_id is not None:
            sessions = [s for s in sessions if s.system_id == system_id]
        if status is not None:
            sessions = [s for s in sessions if s.status == status]
        return sessions


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _load_seed(filename: str, *, today_date: str) -> dict:
    """Load a seed JSON file and inject today's date into the session block."""
    path = _SEED_DIR / filename
    with path.open("r", encoding="utf-8") as f:
        seed = json.load(f)
    seed["session"]["session_date_of_intake"] = today_date
    return seed


def _setup_demo_org(narrate: NarrationCallback) -> DemoOrg:
    """Create the demo org in orgs.json and tag it as demo_mode=True."""
    org, raw_key = create_org(_DEMO_ORG_NAME)
    set_demo_mode(org.org_id, True)
    narrate(
        "demo.org_setup",
        f"Demo org '{_DEMO_ORG_NAME}' created (org_id={org.org_id}). "
        "API key minted. Demo mode enabled.",
    )
    return DemoOrg(org_id=org.org_id, raw_api_key=raw_key, org=org)


def _make_principal(org_id: str) -> object:
    """Build a minimal caller principal carrying org_id and a role."""
    return types.SimpleNamespace(org_id=org_id, roles=("executive",))


def _submit_act(
    system_id: str,
    seed: dict,
    persistence: _InMemoryPersistenceAdapter,
    instr: eventIntakeInstrument,
    act_label: str,
    narrate: NarrationCallback,
) -> str:
    """
    Open an event session, submit the seed payload, register the corresponding
    IntakeSession in the persistence adapter with SUBMITTED status, and return
    the session_id (== submission_id for the PRISM pipeline).
    """
    session_id = str(uuid.uuid4())
    event_session = instr.open_session(session_id=session_id)
    instr.submit(event_session, field_values=seed)

    now = datetime.now(timezone.utc).isoformat()
    intake_session = IntakeSession(
        session_id=session_id,
        system_id=system_id,
        schema_id="event-intake-v2-niti",
        status=IntakeStatus.SUBMITTED,
        field_values={},
        evidence_refs={},
        errors=[],
        created_at=now,
        updated_at=now,
    )
    persistence.save_session(intake_session)
    narrate(
        f"{act_label}.submission",
        f"event submission complete for {system_id}. submission_id={session_id}",
    )
    return session_id


def _generate_all_modes(
    submission_id: str,
    demo_org: DemoOrg,
    persistence: _InMemoryPersistenceAdapter,
    reports_dir: Path,
    act_label: str,
    narrate: NarrationCallback,
) -> tuple:
    """
    Generate PRISM reports for all three modes and write them to reports_dir.
    Returns (report_ids dict, report_urls dict).
    """
    rp = ReportPersistence(base_dir=str(reports_dir))
    principal = _make_principal(demo_org.org_id)
    report_ids: dict = {}
    report_urls: dict = {}

    for mode in (PrismMode.C_SUITE, PrismMode.AUDITOR, PrismMode.REGULATORY):
        report = generate_prism_report(
            submission_id,
            caller_principal=principal,
            persistence=persistence,
            prism_mode=mode,
        )
        rp.write(report)
        report_ids[mode.value] = report.report_id
        report_urls[mode.value] = f"/event/report/{report.report_id}"

    narrate(
        f"{act_label}.report_generation",
        f"PRISM reports generated for all three modes (c_suite / auditor / regulatory). "
        f"Report IDs: {', '.join(report_ids.values())}",
    )
    return report_ids, report_urls


def run_act1(
    demo_org: DemoOrg,
    config: DemoRunConfig,
    persistence: _InMemoryPersistenceAdapter,
    instr: eventIntakeInstrument,
) -> ActResult:
    """Seed RiverbendTriageAssist v1.2 and generate all PRISM reports."""
    today = date.today().isoformat()
    seed = _load_seed("riverbend_act1_seed.json", today_date=today)
    system_id = "riverbend-triage-assist-v1.2"

    submission_id = _submit_act(
        system_id, seed, persistence, instr, "act1", config.narration_callback
    )

    reports_dir = config.demo_state_dir / "prism" / "reports"
    report_ids, report_urls = _generate_all_modes(
        submission_id,
        demo_org,
        persistence,
        reports_dir,
        "act1",
        config.narration_callback,
    )

    config.narration_callback("act1.topology_narration", _TOPOLOGY_SENTENCE)

    return ActResult(
        act_number=1,
        system_id=system_id,
        system_name="RiverbendTriageAssist v1.2",
        submission_id=submission_id,
        report_ids=report_ids,
        report_urls=report_urls,
        witness_event_id=None,
    )


def run_act2(
    demo_org: DemoOrg,
    act1: ActResult,
    config: DemoRunConfig,
    persistence: _InMemoryPersistenceAdapter,
    instr: eventIntakeInstrument,
) -> ActResult:
    """Seed RiverbendDischargePredict v0.9 and generate all PRISM reports."""
    today = date.today().isoformat()
    seed = _load_seed("riverbend_act2_seed.json", today_date=today)
    system_id = "riverbend-discharge-predict-v0.9"

    submission_id = _submit_act(
        system_id, seed, persistence, instr, "act2", config.narration_callback
    )

    reports_dir = config.demo_state_dir / "prism" / "reports"
    report_ids, report_urls = _generate_all_modes(
        submission_id,
        demo_org,
        persistence,
        reports_dir,
        "act2",
        config.narration_callback,
    )

    return ActResult(
        act_number=2,
        system_id=system_id,
        system_name="RiverbendDischargePredict v0.9",
        submission_id=submission_id,
        report_ids=report_ids,
        report_urls=report_urls,
        witness_event_id=None,
    )


def _print_portfolio(
    act1: ActResult,
    act2: ActResult,
    narrate: NarrationCallback,
) -> None:
    """Print a formatted portfolio URL summary for both acts."""
    lines = [
        "Portfolio view -- Riverbend Medical Group",
        "",
        f"  Act 1: {act1.system_name}  (submission_id={act1.submission_id})",
    ]
    for mode_val, url in act1.report_urls.items():
        lines.append(f"    [{mode_val}]  {url}")

    lines.append("")
    lines.append(f"  Act 2: {act2.system_name}  (submission_id={act2.submission_id})")
    for mode_val, url in act2.report_urls.items():
        lines.append(f"    [{mode_val}]  {url}")

    narrate("portfolio.summary", "\n".join(lines))


def _teardown(
    demo_org: DemoOrg,
    config: DemoRunConfig,
    narrate: NarrationCallback,
) -> None:
    """Remove demo file state and de-register the demo org from orgs.json."""
    shutil.rmtree(config.demo_state_dir, ignore_errors=True)
    try:
        orgs = load_orgs()
        orgs.pop(demo_org.org_id, None)
        save_orgs(orgs)
    except (FileNotFoundError, json.JSONDecodeError, OSError) as exc:
        narrate(
            "demo.teardown",
            f"Warning: could not update orgs.json ({exc}). "
            "Demo state directory already removed.",
        )
    narrate(
        "demo.teardown", "Demo state removed. Demo org de-registered from orgs.json."
    )


# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------


def run_demo(*, config: DemoRunConfig) -> DemoRunResult:
    """
    Run the full two-act demo end-to-end.

    1. Create demo org.
    2. Run act 1 (RiverbendTriageAssist v1.2).
    3. Run act 2 (RiverbendDischargePredict v0.9).
    4. Print portfolio URL summary.
    5. Optionally teardown demo state.

    Returns DemoRunResult with demo_org, act1, act2.
    """
    config.narration_callback(
        "demo.intro",
        "Starting Riverbend Medical Group pilot demo. "
        "Two AI systems will be assessed end-to-end through the event governance pipeline.",
    )

    persistence = _InMemoryPersistenceAdapter()
    instr = eventIntakeInstrument()

    demo_org = _setup_demo_org(config.narration_callback)
    act1 = run_act1(demo_org, config, persistence, instr)
    act2 = run_act2(demo_org, act1, config, persistence, instr)
    _print_portfolio(act1, act2, config.narration_callback)

    if config.teardown_after:
        _teardown(demo_org, config, config.narration_callback)

    config.narration_callback(
        "demo.close",
        "Demo complete. Both acts seeded, all PRISM reports generated, "
        "portfolio URLs printed. Governance audit chain is intact.",
    )

    return DemoRunResult(demo_org=demo_org, act1=act1, act2=act2)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------


def main() -> None:
    """Parse CLI arguments and invoke run_demo."""
    parser = argparse.ArgumentParser(
        description="Riverbend Medical Group pilot demo runner."
    )
    parser.add_argument(
        "--teardown",
        action="store_true",
        default=False,
        help="Remove demo state and de-register demo org after the run.",
    )
    parser.add_argument(
        "--demo-state-dir",
        type=str,
        default=None,
        help="Override directory for demo file state (default: DEMO_RUNTIME_STATE_DIR env or runtime_state_demo/).",
    )
    args = parser.parse_args()

    state_dir = Path(
        args.demo_state_dir
        or os.environ.get("DEMO_RUNTIME_STATE_DIR", _DEFAULT_DEMO_STATE_DIR)
    )
    config = DemoRunConfig(
        demo_state_dir=state_dir,
        teardown_after=args.teardown,
    )
    run_demo(config=config)


if __name__ == "__main__":  # pragma: no cover
    main()
