"""
Config source resolution for ConfigAuditScanner.

Provides the ConfigAuditConfig dataclass and resolution logic for
locating configuration management files (Terraform, Helm, Ansible).

Supports two source types:
  1. Local filesystem path -- scan a directory on the local machine.
  2. Git repository URL   -- clone a repo to a temp directory, scan, clean up.

At least one source must be provided. If both are provided, local path
takes precedence.
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Generator, Optional


@dataclass(frozen=True)
class ConfigAuditConfig:
    """Configuration for a ConfigAuditScanner scan.

    Fields:
        config_path:   Local filesystem path to config files. Mutually supporting
                       with git_repo_url (local path wins if both set).
        git_repo_url:  Git repository URL to clone and scan. Ignored if
                       config_path is set.
        git_branch:    Branch to clone (default: "main").
        git_depth:     Clone depth (default: 1, shallow clone). 0 = full clone.
    """
    config_path: Optional[str] = None
    git_repo_url: Optional[str] = None
    git_branch: str = "main"
    git_depth: int = 1

    def __post_init__(self) -> None:
        if not self.config_path and not self.git_repo_url:
            raise ValueError(
                "At least one of config_path or git_repo_url must be set"
            )


class ConfigSourceResolver:
    """Resolves config file locations for ConfigAuditScanner.

    Provides a context manager that yields local directory paths to scan.
    Handles Git clone + cleanup and local path validation.

    Usage:
        resolver = ConfigSourceResolver(config)
        with resolver.resolve() as scan_dir:
            for file_path in scan_dir.rglob("*.tf"):
                ...
    """

    def __init__(self, config: ConfigAuditConfig) -> None:
        self._config = config
        self._temp_dir: tempfile.TemporaryDirectory | None = None

    def resolve(self) -> Generator[Path, None, None]:
        """Resolve the config source directory.

        Yields:
            Path to a local directory containing config files to scan.
        """
        if self._config.config_path:
            path = Path(self._config.config_path)
            if not path.exists():
                raise FileNotFoundError(
                    f"Config path does not exist: {self._config.config_path}"
                )
            if not path.is_dir():
                raise NotADirectoryError(
                    f"Config path is not a directory: {self._config.config_path}"
                )
            yield path
            return

        if self._config.git_repo_url:
            with tempfile.TemporaryDirectory(prefix="shadow-config-scan-") as tmpdir:
                self._clone_repo(tmpdir)
                yield Path(tmpdir)
            return

        # Should not reach here due to __post_init__ validation
        raise RuntimeError("No config source configured")

    def _clone_repo(self, target_dir: str) -> None:
        """Clone a Git repository to the target directory.

        Args:
            target_dir: Local path to clone into.
        """
        import subprocess

        cmd = [
            "git", "clone",
            "--depth", str(self._config.git_depth),
            "--branch", self._config.git_branch,
            self._config.git_repo_url,
            target_dir,
        ]

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=300,  # 5-minute timeout for clone
        )

        if result.returncode != 0:
            raise RuntimeError(
                f"Git clone failed: {result.stderr.strip()}"
            )


def discover_config_files(
    scan_dir: Path,
    patterns: tuple[str, ...] = ("*.tf", "*.tf.json", "values.yaml",
                                 "kustomization.yaml", "*.yml", "*.yaml"),
) -> list[Path]:
    """Discover configuration files matching the given patterns.

    Args:
        scan_dir: Directory to scan recursively.
        patterns: Glob patterns for config files.

    Returns:
        List of matching file paths.
    """
    files: list[Path] = []
    for pattern in patterns:
        files.extend(sorted(scan_dir.rglob(pattern)))
    return files
