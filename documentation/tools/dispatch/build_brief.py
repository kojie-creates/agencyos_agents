#!/usr/bin/env python3
"""Generate subagent dispatch briefs with interleaved verification.

Closes the hallucination anti-pattern (long brief + "report-only at end"
suppression). Every Write/Edit step in the generated brief is paired
with an immediate Read-back verification step. The subagent cannot
silently skip work without breaking the visible numbered sequence.

Usage:
    python tools/dispatch/build_brief.py \
        --ticket WQ-UNI-3197 \
        --role engineering \
        --deliverables tools/witness/verify_event.py,tests/witness/test_verify_event_cli.py \
        --design team/handoffs/WQ-UNI-3197_architect_design.md

Output is the dispatch prompt body, ready to paste into Agent.prompt.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from textwrap import dedent

REPO_ROOT = Path(__file__).resolve().parents[2]

# WQ-UNI-3373 — make repo importable so manifest_self_check is callable
# when this module is invoked as a script.
if str(REPO_ROOT) not in sys.path:  # pragma: no cover - import-time guard
    sys.path.insert(0, str(REPO_ROOT))

from src.protocols.runtime.governance.context_fidelity.manifest import (  # noqa: E402
    ManifestSelfCheckError,
    manifest_self_check,
)
from src.protocols.runtime.governance.context_fidelity.schema import ContextManifest  # noqa: E402


def check_manifest_before_send(manifest_data: dict) -> None:
    """WQ-UNI-3373 REQ-3373-4 — manifest self-check gate.

    Called before a dispatch brief is emitted. Raises ManifestSelfCheckError
    if the supplied manifest violates the preservation contract.
    """
    manifest = ContextManifest.from_dict(manifest_data)
    manifest_self_check(manifest)


HEADER = dedent("""\
    EXECUTE {ticket} implementation. Action work, not advisory.
    Working directory: {worktree}

    Worktree isolation (coordinator-managed):
      - Coordinator created an isolated git worktree at {worktree}
        on branch {branch} BEFORE this dispatch. All your file edits
        MUST happen inside {worktree}. Do NOT `cd` out, do NOT
        `git switch` to another branch, do NOT touch {root}.
      - Do NOT run `git worktree add` or `git worktree remove` yourself.
        Lifecycle is owned by the coordinator: create pre-dispatch,
        merge after gates pass, remove worktree post-merge to keep
        the project tree clean.
      - Commit your work on this branch when gates pass. Do not push,
        do not merge, do not delete the branch or worktree.

    Anti-hallucination protocol (NON-NEGOTIABLE):
      - Every Write/Edit MUST be immediately followed by Read on the
        same path OR `Bash: ls -la <path>`. No exceptions.
      - No completion claims without quoted evidence (line counts,
        pytest summary lines, coverage report lines).
      - If you skip verification mid-stream, the dispatch is treated
        as a fabrication and the work is redone in the main session.
    """)


STEP_TEMPLATE = dedent("""\
    ## Step {n}: write {path}
    1. Use Write tool with file_path={abs_path}
    2. IMMEDIATELY use Read tool on {abs_path} - confirm file exists.
    3. Echo: "VERIFIED step {n}: {path} ({{line_count}} lines)"
    """)


FOOTER = dedent("""\
    ## Final step: gate validation

    Run BOTH gates before reporting completion:
        python tools/validate/run_gate.py qa <implementation_report>
        python tools/validate/verify_artifacts.py <implementation_report>

    Both MUST exit 0. If either fails, fix and re-verify.

    ## Final report format

    Match engineering.md output format EXACTLY:
      - files_created_or_modified (each entry with line_count + first_lines)
      - test_evidence (verbatim pytest summary line + exit code)
      - coverage_evidence (verbatim coverage report lines)
      - gate_results (pre_qa: PASS|FAIL, verify_artifacts: PASS|FAIL)
      - completion_status (complete only if both gates PASS)

    Quoted evidence is mandatory. Paraphrasing is fabrication.
    """)


def _step(n: int, path: str, base: Path) -> str:
    abs_path = (base / path).as_posix()
    return STEP_TEMPLATE.format(n=n, path=path, abs_path=abs_path)


def _worktree_path(ticket: str) -> Path:
    return REPO_ROOT.parent / f"Orin-{ticket}"


def _branch_name(ticket: str) -> str:
    return ticket.lower().replace("_", "-")


def build_brief(
    *,
    ticket: str,
    role: str,
    deliverables: list[str],
    design: str | None = None,
    extra_inputs: list[str] | None = None,
    constraints: list[str] | None = None,
) -> str:
    worktree = _worktree_path(ticket)
    branch = _branch_name(ticket)
    parts: list[str] = [
        HEADER.format(
            ticket=ticket,
            root=REPO_ROOT.as_posix(),
            worktree=worktree.as_posix(),
            branch=branch,
        )
    ]

    if design:
        parts.append(f"## Authoritative design\n\n- {design} (read first)\n")
    if extra_inputs:
        parts.append(
            "## Reference inputs\n\n" + "\n".join(f"- {p}" for p in extra_inputs) + "\n"
        )
    if constraints:
        parts.append(
            "## Constraints\n\n" + "\n".join(f"- {c}" for c in constraints) + "\n"
        )

    parts.append("## Implementation steps (verify after each write)\n")
    for i, d in enumerate(deliverables, start=1):
        parts.append(_step(i, d, worktree))

    parts.append(FOOTER)
    return "\n".join(parts)


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Generate dispatch brief with interleaved verification."
    )
    ap.add_argument("--ticket", required=True)
    ap.add_argument("--role", required=True)
    ap.add_argument("--deliverables", required=True, help="Comma-separated paths.")
    ap.add_argument("--design", help="Path to architect design doc.")
    ap.add_argument("--input", action="append", default=[], dest="extra_inputs")
    ap.add_argument("--constraint", action="append", default=[], dest="constraints")
    ap.add_argument(
        "--manifest",
        help=(
            "Path to a ContextManifest JSON file. WQ-UNI-3373: when provided, "
            "the manifest is self-checked before the brief is emitted. "
            "A failed check aborts dispatch with exit code 2."
        ),
    )
    ns = ap.parse_args()

    if ns.manifest:
        manifest_path = Path(ns.manifest)
        manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
        try:
            check_manifest_before_send(manifest_data)
        except ManifestSelfCheckError as exc:
            sys.stderr.write(f"manifest self-check failed: {exc}\n")
            raise SystemExit(2)

    brief = build_brief(
        ticket=ns.ticket,
        role=ns.role,
        deliverables=[d.strip() for d in ns.deliverables.split(",") if d.strip()],
        design=ns.design,
        extra_inputs=ns.extra_inputs,
        constraints=ns.constraints,
    )

    worktree = _worktree_path(ns.ticket).as_posix()
    branch = _branch_name(ns.ticket)
    sys.stderr.write(dedent(f"""\
        # Coordinator commands (run BEFORE dispatch):
        git worktree add {worktree} -b {branch}

        # After gates pass + merge, run to keep project clean:
        git worktree remove {worktree}
        git branch -d {branch}

        """))
    sys.stdout.write(brief)


if __name__ == "__main__":  # pragma: no cover - script entrypoint
    main()
