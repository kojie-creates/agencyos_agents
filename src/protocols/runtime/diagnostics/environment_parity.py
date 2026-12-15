"""
Environment Parity — WQ-038

Preflight check that validates environment consistency before session execution.
Detects mismatches in interpreter, working directory, paths, and mounted filesystem.

Behavior:
  - Detect + surface only. No auto-repair.
  - Fail closed on missing environment info.
  - Return structured ParityResult — no silent failures.
  - Any mismatch must be explicitly surfaced.

Usage:
    parity = EnvironmentParity(config_path, fixture_dir)
    result = parity.check()
    if not result.ok:
        raise EnvironmentMismatchError(result)
"""

import sys
import os
import platform
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
import yaml


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class EnvironmentMismatchError(Exception):
    """Raised when environment_parity check fails and caller chooses to block."""
    def __init__(self, result: "ParityResult"):
        self.result = result
        super().__init__(f"Environment mismatch detected: {len(result.mismatches)} issue(s). "
                         f"Run result.report() for details.")


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class Mismatch:
    check: str            # which check failed
    expected: str         # what was expected
    actual: str           # what was observed
    blocking: bool = True # whether this mismatch should block execution

    def to_dict(self) -> dict:
        return {
            "check": self.check,
            "expected": self.expected,
            "actual": self.actual,
            "blocking": self.blocking,
        }


@dataclass
class ParityResult:
    ok: bool                                 # True only if zero blocking mismatches
    mismatches: list = field(default_factory=list)  # list[Mismatch]
    observations: dict = field(default_factory=dict)  # what was actually observed

    def report(self) -> str:
        lines = ["=== Environment Parity Report ===\n"]
        lines.append(f"Status: {'✓ PASS' if self.ok else '✗ FAIL'}\n")

        lines.append("Observed environment:")
        for k, v in self.observations.items():
            lines.append(f"  {k}: {v}")
        lines.append("")

        if self.mismatches:
            lines.append(f"Mismatches ({len(self.mismatches)}):")
            for m in self.mismatches:
                tag = "[BLOCKING]" if m.blocking else "[WARNING]"
                lines.append(f"  {tag} {m.check}")
                lines.append(f"    expected: {m.expected}")
                lines.append(f"    actual:   {m.actual}")
        else:
            lines.append("No mismatches detected.")

        return "\n".join(lines)

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "mismatches": [m.to_dict() for m in self.mismatches],
            "observations": self.observations,
        }


# ---------------------------------------------------------------------------
# Core checker
# ---------------------------------------------------------------------------

class EnvironmentParity:
    """
    Runs preflight checks before session execution.

    Checks performed:
      1. Python interpreter version (major.minor) vs config expectation
      2. Working directory / repo root reachability
      3. Fixture directory exists and is readable
      4. Outputs directory exists and is writable
      5. Required config keys present in config.yaml
      6. Mounted filesystem visibility (checks that key paths are accessible)

    Args:
        config_path:  Path to runner/config.yaml
        fixture_dir:  Path to the fixture directory for the test_case being run
        outputs_dir:  Path to the outputs directory (optional — derived from config if absent)
    """

    # Minimum Python version required
    MIN_PYTHON = (3, 10)

    # Config keys that must be present for a run to proceed
    REQUIRED_CONFIG_KEYS = {"model", "max_tokens_per_turn", "run_manifest", "outputs_dir"}

    def __init__(self,
                 config_path: str,
                 fixture_dir: Optional[str] = None,
                 outputs_dir: Optional[str] = None):
        self.config_path = Path(config_path)
        self.fixture_dir = Path(fixture_dir) if fixture_dir else None
        self._outputs_dir_override = Path(outputs_dir) if outputs_dir else None
        self._config: Optional[dict] = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def check(self) -> ParityResult:
        """
        Run all parity checks. Return ParityResult.
        Never raises — caller decides whether to block on result.ok == False.
        """
        mismatches: list[Mismatch] = []
        observations: dict = {}

        # 1. Config file accessible
        config_ok, config_result = self._check_config_accessible()
        observations["config_path"] = str(self.config_path)
        observations["config_accessible"] = config_ok
        if not config_ok:
            mismatches.append(Mismatch(
                check="config_accessible",
                expected=f"config.yaml readable at {self.config_path}",
                actual=config_result,
                blocking=True,
            ))
            # Cannot proceed with remaining checks without config
            return self._build_result(mismatches, observations)

        self._config = config_result  # config dict loaded

        # 2. Required config keys present
        missing_keys = self.REQUIRED_CONFIG_KEYS - set(self._config.keys())
        observations["config_keys_present"] = list(self._config.keys())
        if missing_keys:
            mismatches.append(Mismatch(
                check="config_keys",
                expected=f"keys present: {sorted(self.REQUIRED_CONFIG_KEYS)}",
                actual=f"missing keys: {sorted(missing_keys)}",
                blocking=True,
            ))

        # 3. Python interpreter version
        actual_ver = (sys.version_info.major, sys.version_info.minor)
        actual_ver_str = f"{actual_ver[0]}.{actual_ver[1]}"
        min_ver_str = f"{self.MIN_PYTHON[0]}.{self.MIN_PYTHON[1]}"
        observations["python_version"] = platform.python_version()
        observations["python_executable"] = sys.executable
        if actual_ver < self.MIN_PYTHON:
            mismatches.append(Mismatch(
                check="python_version",
                expected=f">= {min_ver_str}",
                actual=actual_ver_str,
                blocking=True,
            ))

        # 4. Working directory reachable
        cwd = Path.cwd()
        observations["working_directory"] = str(cwd)
        if not cwd.exists():
            mismatches.append(Mismatch(
                check="working_directory",
                expected="cwd exists and is reachable",
                actual=f"not reachable: {cwd}",
                blocking=True,
            ))

        # 5. Fixture directory (if provided)
        if self.fixture_dir is not None:
            observations["fixture_dir"] = str(self.fixture_dir)
            observations["fixture_dir_exists"] = self.fixture_dir.exists()
            if not self.fixture_dir.exists():
                mismatches.append(Mismatch(
                    check="fixture_dir_exists",
                    expected=f"fixture dir readable: {self.fixture_dir}",
                    actual="directory not found",
                    blocking=True,
                ))
            else:
                # Check context_packet.yaml present
                cp = self.fixture_dir / "context_packet.yaml"
                observations["context_packet_present"] = cp.exists()
                if not cp.exists():
                    mismatches.append(Mismatch(
                        check="context_packet_present",
                        expected=f"context_packet.yaml in {self.fixture_dir}",
                        actual="file not found",
                        blocking=True,
                    ))

        # 6. Outputs directory writable
        outputs_dir = self._resolve_outputs_dir()
        if outputs_dir:
            observations["outputs_dir"] = str(outputs_dir)
            observations["outputs_dir_exists"] = outputs_dir.exists()
            if not outputs_dir.exists():
                mismatches.append(Mismatch(
                    check="outputs_dir_exists",
                    expected=f"outputs dir exists: {outputs_dir}",
                    actual="directory not found",
                    blocking=False,  # warning — will be created on first write
                ))
            elif not os.access(outputs_dir, os.W_OK):
                mismatches.append(Mismatch(
                    check="outputs_dir_writable",
                    expected=f"outputs dir writable: {outputs_dir}",
                    actual="not writable",
                    blocking=True,
                ))

        # 7. Run manifest path derivable
        manifest_path = self._resolve_manifest_path()
        if manifest_path:
            observations["manifest_path"] = str(manifest_path)
            parent_exists = manifest_path.parent.exists()
            observations["manifest_parent_exists"] = parent_exists
            if not parent_exists:
                mismatches.append(Mismatch(
                    check="manifest_parent_exists",
                    expected=f"manifest parent dir exists: {manifest_path.parent}",
                    actual="parent directory not found",
                    blocking=True,
                ))

        return self._build_result(mismatches, observations)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _check_config_accessible(self) -> tuple[bool, object]:
        """Returns (True, parsed_dict) or (False, error_string)."""
        if not self.config_path.exists():
            return False, f"file not found: {self.config_path}"
        try:
            with open(self.config_path) as f:
                data = yaml.safe_load(f)
            if not isinstance(data, dict):
                return False, "config.yaml parsed but is not a dict"
            return True, data
        except Exception as e:
            return False, f"parse error: {e}"

    def _resolve_outputs_dir(self) -> Optional[Path]:
        if self._outputs_dir_override:
            return self._outputs_dir_override
        if self._config and "outputs_dir" in self._config:
            raw = self._config["outputs_dir"]
            # Resolve relative to config file location
            base = self.config_path.parent
            return (base / raw).resolve()
        return None

    def _resolve_manifest_path(self) -> Optional[Path]:
        if self._config and "run_manifest" in self._config:
            raw = self._config["run_manifest"]
            base = self.config_path.parent
            return (base / raw).resolve()
        return None

    def _build_result(self, mismatches: list, observations: dict) -> ParityResult:
        blocking = [m for m in mismatches if m.blocking]
        return ParityResult(
            ok=len(blocking) == 0,
            mismatches=mismatches,
            observations=observations,
        )
