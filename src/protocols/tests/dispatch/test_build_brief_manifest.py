"""WQ-UNI-3373 REQ-3373-4 — dispatch brief manifest self-check integration."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from src.protocols.runtime.governance.context_fidelity.manifest import (
    ManifestSelfCheckError,
    build_manifest,
)
from src.protocols.runtime.governance.context_fidelity.schema import LastVerifiedGroundTruth
from tools.dispatch.build_brief import (
    build_brief,
    check_manifest_before_send,
    main,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
BUILD_BRIEF = REPO_ROOT / "tools" / "dispatch" / "build_brief.py"


GOOD_MANIFEST_DICT = build_manifest(
    session_id="sess-1",
    ticket_ids=["WQ-UNI-3373"],
    current_stage="engineering",
    open_commitments=["ship banner"],
    unresolved_blockers=[],
    last_verified_ground_truth=LastVerifiedGroundTruth(
        ref="team/handoffs/x.md", as_of="2026-05-17T00:00:00+00:00"
    ),
    manifest_id="m-good",
    generated_at="2026-05-17T00:00:00+00:00",
).to_dict()


def test_check_manifest_passes_on_good_manifest() -> None:
    # No exception = pass.
    check_manifest_before_send(GOOD_MANIFEST_DICT)


def test_check_manifest_raises_on_bad_manifest() -> None:
    bad = json.loads(json.dumps(GOOD_MANIFEST_DICT))
    bad["required_fields"]["current_stage"] = ""
    bad["required_fields"]["ticket_ids"] = []
    with pytest.raises(ManifestSelfCheckError):
        check_manifest_before_send(bad)


def test_build_brief_pure_function_still_works() -> None:
    out = build_brief(
        ticket="WQ-UNI-3373",
        role="engineering",
        deliverables=["runtime/governance/context_fidelity/schema.py"],
        design="team/handoffs/cluster_4c_calibration_ux_unified_architect_design.md",
    )
    assert "WQ-UNI-3373" in out
    assert "Step 1" in out
    assert "schema.py" in out


def test_cli_dry_run_with_good_manifest(tmp_path: Path) -> None:
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(GOOD_MANIFEST_DICT), encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            str(BUILD_BRIEF),
            "--ticket",
            "WQ-UNI-3373",
            "--role",
            "engineering",
            "--deliverables",
            "runtime/governance/context_fidelity/schema.py",
            "--manifest",
            str(manifest_path),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "WQ-UNI-3373" in result.stdout


def test_main_in_process_with_good_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(GOOD_MANIFEST_DICT), encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "build_brief.py",
            "--ticket",
            "WQ-UNI-3373",
            "--role",
            "engineering",
            "--deliverables",
            "runtime/governance/context_fidelity/schema.py,tests/context_fidelity/test_schema.py",
            "--design",
            "team/handoffs/cluster_4c_calibration_ux_unified_architect_design.md",
            "--input",
            "extra-ref-1",
            "--constraint",
            "100% coverage",
            "--manifest",
            str(manifest_path),
        ],
    )
    main()
    out = capsys.readouterr()
    assert "WQ-UNI-3373" in out.out
    assert "extra-ref-1" in out.out
    assert "100% coverage" in out.out


def test_main_in_process_aborts_on_bad_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bad = json.loads(json.dumps(GOOD_MANIFEST_DICT))
    bad["required_fields"]["current_stage"] = ""
    manifest_path = tmp_path / "bad.json"
    manifest_path.write_text(json.dumps(bad), encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "build_brief.py",
            "--ticket",
            "WQ-UNI-3373",
            "--role",
            "engineering",
            "--deliverables",
            "runtime/governance/context_fidelity/schema.py",
            "--manifest",
            str(manifest_path),
        ],
    )
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2


def test_main_in_process_without_manifest(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "build_brief.py",
            "--ticket",
            "WQ-UNI-3373",
            "--role",
            "engineering",
            "--deliverables",
            "runtime/governance/context_fidelity/schema.py",
        ],
    )
    main()
    out = capsys.readouterr()
    assert "WQ-UNI-3373" in out.out


def test_cli_aborts_on_bad_manifest(tmp_path: Path) -> None:
    bad = json.loads(json.dumps(GOOD_MANIFEST_DICT))
    bad["required_fields"]["current_stage"] = ""
    manifest_path = tmp_path / "bad.json"
    manifest_path.write_text(json.dumps(bad), encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            str(BUILD_BRIEF),
            "--ticket",
            "WQ-UNI-3373",
            "--role",
            "engineering",
            "--deliverables",
            "runtime/governance/context_fidelity/schema.py",
            "--manifest",
            str(manifest_path),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2
    assert "manifest self-check failed" in result.stderr
