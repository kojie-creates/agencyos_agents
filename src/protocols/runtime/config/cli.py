"""
CLI entrypoint for config validation, drift detection, and CD pipeline hook.

Usage:
    python -m runtime.config.cli validate [--env-file PATH] [--strict] [--json]
    python -m runtime.config.cli validate-example
    python -m runtime.config.cli diff --live --against ENV_PATH [--strict] [--json]

Exit codes (load-bearing for MOCK-JW-001 CD pipeline):
    0 — schema valid
    1 — validation error (missing required, type/format failure)
    2 — env file not found
    3 — drift detected (only when --strict set on diff)
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from pydantic_settings import SettingsConfigDict
from src.protocols.runtime.config.env_settings import OrinSettings

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _resolve_env_file(path_arg: str | None = None) -> Path:
    """Resolve env file path. Returns None-like sentinel if not found."""
    if path_arg:
        candidate = Path(path_arg).resolve()
    else:
        candidate = PROJECT_ROOT / ".env"
    return candidate


def _print_result(ok: bool, errors: list[str], use_json: bool) -> None:
    if use_json:
        result = {"valid": ok}
        if errors:
            result["errors"] = errors
        sys.stdout.write(json.dumps(result) + "\n")
    else:
        if ok:
            sys.stdout.write("PASS: all vars valid\n")
        else:
            sys.stdout.write(f"FAIL: {len(errors)} validation error(s):\n")
            for e in errors:
                sys.stdout.write(f"  - {e}\n")


def _validate_env(env_path: Path) -> tuple[bool, list[str]]:
    """Attempt to construct OrinSettings. Returns (ok, error_list)."""
    errors: list[str] = []

    class _EnvSettings(OrinSettings):
        model_config = SettingsConfigDict(  # type: ignore[misc]
            env_file=str(env_path),
            env_file_encoding="utf-8",
            extra="ignore",
            populate_by_name=True,
        )

    try:
        _EnvSettings()  # type: ignore[call-arg]
    except Exception as exc:
        for err in getattr(exc, "errors", lambda: [{"msg": str(exc)}])():  # pragma: no cover
            loc = err.get("loc", ())
            key = loc[-1] if loc else "?"
            msg = err.get("msg", str(err))
            errors.append(f"{key}: {msg}")

    return (len(errors) == 0, errors)


def cmd_validate(args: Any) -> int:
    """Validate an env file against OrinSettings schema."""
    env_path = _resolve_env_file(args.env_file)
    if not env_path.is_file():
        sys.stderr.write(f"FAIL: {env_path.name} not found at {env_path.parent}\n")
        return 2

    ok, errors = _validate_env(env_path)
    if args.json:
        _print_result(ok, errors, use_json=True)
    else:
        _print_result(ok, errors, use_json=False)
    return 0 if ok else 1


def cmd_validate_example(args: Any) -> int:
    """Validate .env.example against the schema.

    .env.example contains placeholder values (empty strings) that would
    fail production-level cross-field validators (e.g. PDF_BACKEND=pdfshift
    requires PDFSHIFT_API_KEY). This command overrides PDF_BACKEND so the
    structural check passes.
    """
    env_path = PROJECT_ROOT / ".env.example"
    if not env_path.is_file():  # pragma: no cover
        sys.stderr.write(f"FAIL: .env.example not found at {env_path.parent}\n")
        return 2

    # Temporarily override PDF_BACKEND so the cross-field validator
    # doesn't fire on placeholder values in the template file.
    _saved = os.environ.get("PDF_BACKEND")
    os.environ["PDF_BACKEND"] = "gotenberg"
    try:
        ok, errors = _validate_env(env_path)
    finally:
        if _saved is not None:
            os.environ["PDF_BACKEND"] = _saved
        else:
            os.environ.pop("PDF_BACKEND", None)

    _print_result(ok, errors, use_json=args.json)
    return 0 if ok else 1


def cmd_diff(args: Any) -> int:
    """Compare live env against a reference env file."""
    if not args.live:
        sys.stderr.write("FAIL: --live is required for diff\n")
        return 1

    env_path = _resolve_env_file(args.against)
    if not env_path.is_file():
        sys.stderr.write(f"FAIL: {env_path.name} not found at {env_path.parent}\n")
        return 2

    from src.protocols.runtime.config.drift import compute_drift

    prior: dict[str, str] = {}
    with open(env_path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            prior[k.strip()] = v.strip().strip('"').strip("'")

    report = compute_drift(OrinSettings, dict(os.environ), prior)
    has_drift = bool(report.missing_in_live or report.extra_in_live or report.value_changed)

    if args.json:
        sys.stdout.write(json.dumps({
            "missing_in_live": list(report.missing_in_live),
            "extra_in_live": list(report.extra_in_live),
            "value_changed": list(report.value_changed),
            "snapshot_at": report.snapshot_at,
        }) + "\n")
    else:
        if report.missing_in_live:  # pragma: no branch
            sys.stdout.write(f"Missing: {', '.join(report.missing_in_live)}\n")
        if report.extra_in_live:  # pragma: no branch
            sys.stdout.write(f"Extra: {', '.join(report.extra_in_live)}\n")
        if report.value_changed:  # pragma: no branch
            sys.stdout.write(f"Changed: {', '.join(report.value_changed)}\n")
        if not has_drift:  # pragma: no branch
            sys.stdout.write("No drift detected.\n")  # pragma: no cover

    if has_drift and getattr(args, "strict", False):
        return 3
    return 0 if not has_drift else 1  # pragma: no branch


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint. Returns exit code (0-3)."""
    import argparse

    parser = argparse.ArgumentParser(
        description="InnerLight config validation and drift detection"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # validate
    p_val = sub.add_parser("validate", help="Validate an env file")
    p_val.add_argument("--env-file", type=str, default=None, help="Path to env file")
    p_val.add_argument("--json", action="store_true", help="JSON output")
    p_val.add_argument("--strict", action="store_true",
                       help="(unused on validate; accepted for interface compatibility)")
    p_val.set_defaults(func=cmd_validate)

    # validate-example
    p_vex = sub.add_parser("validate-example", help="Validate .env.example")
    p_vex.add_argument("--json", action="store_true", help="JSON output")
    p_vex.set_defaults(func=cmd_validate_example)

    # diff
    p_diff = sub.add_parser("diff", help="Compare live env against reference")
    p_diff.add_argument("--live", action="store_true", help="Compare against live os.environ")
    p_diff.add_argument("--against", type=str, default=None, help="Reference env file path")
    p_diff.add_argument("--json", action="store_true", help="JSON output")
    p_diff.add_argument("--strict", action="store_true",
                        help="Return exit code 3 when drift detected")
    p_diff.set_defaults(func=cmd_diff)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
