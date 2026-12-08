from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from tools.dispatch.lifecycle_brief import build_lifecycle_brief
from tools.validate.validate_dispatch_brief import validate_text

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "tools" / "dispatch" / "build_lifecycle_brief.py"


def test_lifecycle_brief_defaults_to_full_current_ticket_no_sprawl() -> None:
    brief = build_lifecycle_brief("WQ-UNI-3278", title="Emergency halt propagation")

    assert "execution_mode: full" in brief
    assert "current_ticket_only: true" in brief
    assert "no_child_tickets_without_ps_approval: true" in brief
    assert "stop_condition: closure_or_blocker_only" in brief
    assert "Product Steward -> Architect -> Engineering -> QA Tester -> Runtime Truth Keeper -> Product Steward -> closed" in brief
    assert "Do not create follow-up tickets" in brief
    assert "Engineering must implement feasible in-scope work" in brief
    assert "Known limitations" in brief
    assert "bypass_used: true|false" in brief
    assert "bypass_detail:" in brief
    assert "report-contradictions" in brief
    assert "ticket-final-state" in brief
    assert "status=closed" in brief
    assert "stage=closed" in brief
    assert "current_owner=product_steward" in brief
    assert validate_text(brief, expected_ticket="WQ-UNI-3278").ok


def test_lifecycle_brief_cli_emits_validate_command() -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--ticket",
            "WQ-UNI-3278",
            "--title",
            "Emergency halt propagation",
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert "python tools/validate/validate_dispatch_brief.py" in result.stdout
    assert "WQ-UNI-3278" in result.stdout
