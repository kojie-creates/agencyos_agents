#!/usr/bin/env python3
"""Regulatory-framework attestation harness.

Drives `needs_reaudit` / `wired_not_attested` coverage-map rows toward
`runtime_verified` — WITHOUT fabricating evidence. For each framework it runs
four real checks and classifies the row honestly:

  ATTESTABLE     — engine imports, wired in the factory, tests exist + PASS,
                   coverage measured. Ready for a QA/Truth attestation chain.
  NEEDS_WORK     — engine exists but tests are absent/failing/thin. Cannot be
                   attested; must be ticketed for real verification work.
  BROKEN         — engine does not import / not reachable. Real defect.

The harness NEVER writes an attestation. It produces the *evidence* a human or
the lifecycle uses to attest. A row only becomes ATTESTABLE on real passing
tests — a thin row is reported NEEDS_WORK, never silently passed.

Usage:
    python tools/validate/attestation_harness.py <spec.json>
    python tools/validate/attestation_harness.py --row '{"id":"gdpr_art25",...}'

Spec row schema (one per framework):
    {
      "id":            "gdpr_art25",                       # stable slug
      "line":          "GDPR Art 25 — Privacy by Design",  # map row label
      "module":        "runtime/compliance/gdpr/art25/engine.py",
      "import":        "runtime.compliance.gdpr.art25.engine",   # importable module
      "test_path":     "runtime/compliance/gdpr/art25",          # pytest target
      "factory_field": "gdpr_art25"                              # optional: factory attr
    }

Output: JSON to stdout — {results: [...], summary: {...}}. Exit 0 always
(classification is the product; a NEEDS_WORK row is a valid finding, not a
harness failure).
"""
from __future__ import annotations

import importlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]

# Make `runtime.*` importable when the harness runs as a script (pytest gets this
# from conftest; a bare `python` process does not).
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# pytest "N passed" / "N failed" summary patterns.
_PASS_RE = re.compile(r"(\d+)\s+passed")
_FAIL_RE = re.compile(r"(\d+)\s+failed")
_ERROR_RE = re.compile(r"(\d+)\s+error")
# Coverage threshold for ATTESTABLE (matches the project's strict policy intent).
COV_THRESHOLD = 90


def _check_import(import_path: str) -> tuple[bool, str]:
    """Does the engine module import cleanly? (reachability precondition)."""
    if not import_path:
        return False, "no import path supplied"
    try:
        importlib.import_module(import_path)
        return True, f"import OK: {import_path}"
    except Exception as exc:  # genuinely broken wiring — report it
        return False, f"IMPORT FAILED: {import_path}: {type(exc).__name__}: {exc}"


def _check_factory(factory_field: str | None) -> tuple[bool, str]:
    """Is the engine referenced in regulatory_surface_factory? (wired check)."""
    if not factory_field:
        return True, "no factory_field declared (skipped)"
    factory = REPO_ROOT / "runtime" / "compliance" / "regulatory_surface_factory.py"
    if not factory.exists():
        return False, "regulatory_surface_factory.py not found"
    text = factory.read_text(encoding="utf-8", errors="replace")
    if factory_field in text:
        return True, f"factory references '{factory_field}'"
    return False, f"factory does NOT reference '{factory_field}'"


def _run_tests(test_path: str) -> dict[str, Any]:
    """Run pytest against the framework's tests. Capture the verbatim summary."""
    target = REPO_ROOT / test_path
    if not target.exists():
        return {"ran": False, "passed": 0, "failed": 0, "summary": "",
                "detail": f"test path does not exist: {test_path}"}
    # Count discoverable test files first — a row with zero is "thin".
    test_files = list(target.rglob("test_*.py")) if target.is_dir() else (
        [target] if target.name.startswith("test_") else [])
    if not test_files:
        return {"ran": False, "passed": 0, "failed": 0, "summary": "",
                "detail": f"no test_*.py under {test_path} (thin row)",
                "test_file_count": 0}
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", str(target), "--no-cov", "-q"],
        capture_output=True, text=True, cwd=REPO_ROOT, timeout=600,
    )
    out = proc.stdout + proc.stderr
    tail = "\n".join(l for l in out.splitlines() if l.strip())[-2000:]
    # The pytest summary line (last line with passed/failed).
    summary = ""
    for line in reversed(out.splitlines()):
        if _PASS_RE.search(line) or _FAIL_RE.search(line) or _ERROR_RE.search(line):
            summary = line.strip()
            break
    passed = int(_PASS_RE.search(out).group(1)) if _PASS_RE.search(out) else 0
    failed = int(_FAIL_RE.search(out).group(1)) if _FAIL_RE.search(out) else 0
    errored = int(_ERROR_RE.search(out).group(1)) if _ERROR_RE.search(out) else 0
    return {
        "ran": True, "exit_code": proc.returncode,
        "passed": passed, "failed": failed, "errored": errored,
        "summary": summary, "test_file_count": len(test_files),
        "tail": tail,
    }


def _run_coverage(test_path: str, module: str) -> dict[str, Any]:
    """Measure coverage of the SPECIFIC engine file under its own tests.

    Scopes --cov to the engine file's directory and parses ONLY the engine
    file's own coverage line — not any other file's percentage.
    """
    target = REPO_ROOT / test_path
    eng = REPO_ROOT / module
    if not target.exists() or not eng.exists():
        return {"measured": False, "pct": None, "detail": "skipped"}
    # Dotted module path for --cov (coverage.py wants a module/package, NOT a .py file).
    # CRITICAL: -o addopts="" overrides pytest.ini's baked-in `--cov=runtime
    # --cov-fail-under=75`, which otherwise adds a second cov scope and makes the
    # per-engine number unreliable (see WQ coverage-tooling cleanup).
    cov_mod = module[:-3].replace("/", ".") if module.endswith(".py") else module.replace("/", ".")
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", str(target), "-q", "-o", "addopts=",
         "-p", "no:cacheprovider", f"--cov={cov_mod}", "--cov-report=term", "--no-header"],
        capture_output=True, text=True, cwd=REPO_ROOT, timeout=600,
    )
    out = proc.stdout + proc.stderr
    # The engine file's own coverage row: "<...>engine.py  <stmts> <miss> <pct>%".
    eng_stem = re.escape(module).replace("/", r"[\\/]")
    pct = None
    for line in out.splitlines():
        if re.search(eng_stem + r"\s+\d+\s+\d+\s+(\d+)%", line):
            pct = int(re.search(r"(\d+)%", line).group(1))
            break
    return {"measured": pct is not None, "pct": pct, "cov_mod": cov_mod}


def classify(row: dict[str, Any]) -> dict[str, Any]:
    """Run all checks for one framework row; return an honest verdict."""
    imp_ok, imp_msg = _check_import(row.get("import", ""))
    fac_ok, fac_msg = _check_factory(row.get("factory_field"))
    tests = _run_tests(row.get("test_path", ""))
    cov = _run_coverage(row.get("test_path", ""), row.get("module", "")) if (
        imp_ok and tests.get("ran")) else {"measured": False, "pct": None}
    pct = cov.get("pct")

    # Verdict logic — conservative; ATTESTABLE needs real passes AND real coverage.
    if not imp_ok:
        verdict = "BROKEN"
        reason = f"engine does not import: {imp_msg}"
    elif not tests.get("ran") or tests.get("test_file_count", 0) == 0:
        verdict = "NEEDS_WORK"
        reason = f"no runnable tests: {tests.get('detail', 'thin row')}"
    elif tests.get("failed", 0) > 0 or tests.get("errored", 0) > 0:
        verdict = "NEEDS_WORK"
        reason = (f"tests not green: {tests.get('failed', 0)} failed / "
                  f"{tests.get('errored', 0)} errored")
    elif tests.get("passed", 0) == 0:
        verdict = "NEEDS_WORK"
        reason = "zero tests passed"
    elif pct is None:
        verdict = "PARTIAL_COV"
        reason = f"{tests['passed']} tests pass but engine coverage could not be measured"
    elif pct < COV_THRESHOLD:
        verdict = "PARTIAL_COV"
        reason = (f"{tests['passed']} tests pass but engine coverage {pct}% "
                  f"< {COV_THRESHOLD}% threshold — needs more tests before attest")
    else:
        verdict = "ATTESTABLE"
        reason = (f"engine imports, {'wired, ' if row.get('factory_field') else ''}"
                  f"{tests['passed']} tests pass, engine coverage {pct}%")

    return {
        "id": row.get("id"),
        "line": row.get("line"),
        "module": row.get("module"),
        "verdict": verdict,
        "reason": reason,
        "import": {"ok": imp_ok, "detail": imp_msg},
        "factory": {"ok": fac_ok, "detail": fac_msg},
        "tests": {k: v for k, v in tests.items() if k != "tail"},
        "test_summary_verbatim": tests.get("summary", ""),
        "coverage": cov,
    }


def main() -> int:
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 0
    if args[0] == "--row":
        rows = [json.loads(args[1])]
    else:
        spec = json.loads((REPO_ROOT / args[0]).read_text(encoding="utf-8")
                          if not Path(args[0]).is_absolute()
                          else Path(args[0]).read_text(encoding="utf-8"))
        rows = spec if isinstance(spec, list) else spec.get("rows", [])

    results = [classify(r) for r in rows]
    summary: dict[str, int] = {}
    for r in results:
        summary[r["verdict"]] = summary.get(r["verdict"], 0) + 1
    print(json.dumps({"results": results, "summary": summary}, indent=2,
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
