#!/usr/bin/env python3
"""Run deterministic gate for a lifecycle stage.

Usage:
    python tools/validate/run_gate.py <stage> [handoff_file]

Stages:
    architect      tools/validate/structural_sanity.py
    engineering    tools/validate/handoff_complete.py
    qa             tools/validate/pre_qa.py
    truth-keeper   tools/validate/pre_truth.py
    closure        tools/validate/closure_gate.py

Exit code: 0 = pass, non-zero = fail (stage should not begin).
"""
import sys
import subprocess

GATES = {
    "architect":         ("tools/validate/structural_sanity.py",     ["handoff file"]),
    "engineering":       ("tools/validate/handoff_complete.py",      ["handoff file"]),
    "qa":                ("tools/validate/pre_qa.py",                ["implementation report"]),
    "verify-artifacts":  ("tools/validate/verify_artifacts.py",      ["implementation report"]),
    "truth-keeper":      ("tools/validate/pre_truth.py",             ["qa report"]),
    "pre-commit":        ("tools/validate/pre_commit_lifecycle.py",  ["wq_id"]),
    "lifecycle-full":    ("tools/validate/lifecycle_full.py",        ["wq_id"]),
    "dispatch-brief":    ("tools/validate/validate_dispatch_brief.py", ["brief file"]),
    "report-contradictions": ("tools/validate/report_contradictions.py", ["final report"]),
    "ticket-final-state": ("tools/validate/ticket_final_state.py", ["wq_id"]),
    "closure":          ("tools/validate/closure_gate.py",        ["wq_id"]),
}

def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        sys.exit(1)

    stage = sys.argv[1].lower().replace("_", "-")
    if stage not in GATES:
        print(f"Unknown stage: {stage}")
        print(f"Known stages: {', '.join(GATES.keys())}")
        sys.exit(1)

    gate_script, needed_args = GATES[stage]
    extra_args = sys.argv[2:]

    cmd = [sys.executable, gate_script] + extra_args
    print(f"Gate [{stage}]: {gate_script}")
    result = subprocess.run(cmd, capture_output=False)

    if result.returncode == 0:
        print(f"Gate [{stage}]: PASS")
        sys.exit(0)
    else:
        print(f"Gate [{stage}]: FAIL — do not dispatch stage")
        sys.exit(result.returncode)

if __name__ == "__main__":
    main()
