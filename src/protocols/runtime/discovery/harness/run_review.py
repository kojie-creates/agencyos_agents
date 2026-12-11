"""One-command harness review runner (WQ-HARNESS-11).

Orchestrates: dispatch the four reasoning agents -> run the harness ->
acceptance check, in a single call. Model-agnostic by construction: agent
dispatch is a pluggable shell command TEMPLATE supplied by the operator
(`{kind}` and `{repo}` placeholders), whose stdout is the agent's findings
JSON. No LLM/Claude dependency lives in runtime/.

    python -m runtime.discovery.harness.run_review \
        --repo-root R --out-dir O \
        (--agent-cmd "<template>" | --agent-output-dir D) [--check]

Honesty: a failed agent command fails loud (RuntimeError / non-zero exit) —
never silently treated as "no findings", which would disguise a broken
dispatch as a clean run.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from src.protocols.runtime.discovery.agent_contracts import HarnessAgentKind
from src.protocols.runtime.discovery.harness.internal_run import (
    check_acceptance,
    run_internal,
)


def _dispatch_agents(agent_cmd: str, repo_root: Path, dest: Path) -> None:
    """Run agent_cmd once per agent kind; capture stdout JSON to dest/<kind>.json.

    Fail-loud: a non-zero exit from any agent command raises RuntimeError.
    """
    dest.mkdir(parents=True, exist_ok=True)
    for kind in HarnessAgentKind:
        # Token replace (not str.format): the command commonly contains literal
        # braces (JSON, shell) that str.format would choke on.
        cmd = agent_cmd.replace("{kind}", kind.value).replace("{repo}", str(repo_root))
        # shell=True: the command template is operator-supplied (not external
        # input) and lets the OS shell parse it cross-platform (Windows paths,
        # quoting). The operator owns what they wire here.
        proc = subprocess.run(
            cmd, shell=True, capture_output=True, text=True,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"agent command for {kind.value} failed "
                f"(exit {proc.returncode}): {proc.stderr.strip()[:300]}"
            )
        (dest / f"{kind.value}.json").write_text(proc.stdout, encoding="utf-8")


def run_review(
    *,
    repo_root: Path,
    out_dir: Path,
    agent_cmd: str | None = None,
    agent_output_dir: Path | None = None,
):
    """Dispatch (or read) agent findings, run the harness, check acceptance.

    Exactly one of ``agent_cmd`` / ``agent_output_dir`` must be given.
    Returns ``(HarnessResult, ok: bool, issues: list[str])``.
    """
    if bool(agent_cmd) == bool(agent_output_dir):
        raise ValueError(
            "exactly one of agent_cmd or agent_output_dir must be provided"
        )

    out_dir = Path(out_dir)
    if agent_cmd:
        agent_dir = out_dir / "agent_outputs"
        _dispatch_agents(agent_cmd, Path(repo_root), agent_dir)
    else:
        agent_dir = Path(agent_output_dir)

    # run_internal defaults to the live host_process scan.
    result = run_internal(
        agent_output_dir=agent_dir,
        repo_root=Path(repo_root),
        out_dir=out_dir,
    )
    ok, issues = check_acceptance(out_dir)
    return result, ok, issues


def main_review(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--agent-cmd", default=None,
                        help="shell command template with {kind} and {repo}")
    parser.add_argument("--agent-output-dir", default=None, type=Path,
                        help="pre-populated <kind>.json directory")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)

    try:
        _result, ok, issues = run_review(
            repo_root=args.repo_root, out_dir=args.out_dir,
            agent_cmd=args.agent_cmd, agent_output_dir=args.agent_output_dir,
        )
    except (RuntimeError, ValueError) as exc:
        print(f"review FAILED: {exc}", file=sys.stderr)
        return 1

    print(f"review complete -> {args.out_dir}")
    if args.check:
        print("ACCEPTANCE:", "PASS" if ok else "FAIL")
        for issue in issues:
            print(" -", issue)
        return 0 if ok else 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main_review())
