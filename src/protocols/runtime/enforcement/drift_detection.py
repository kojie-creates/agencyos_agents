"""
WQ-103 — Runtime Drift Detection

context authority: context/schemas/drift_detection_contract.md

Implements:
  - DriftEvent dataclass
  - DriftReport dataclass
  - sha256_file(): compute sha256 of a file
  - parse_manifest_paths(): extract declared source paths from a manifest .md file
  - check_runpack_drift(): run drift detection for one runpack against its manifest
  - check_all_manifests(): run drift detection across all active manifests
  - assert_no_drift(): hard-block if any DriftReport.drift_detected is true

Release block rules (WQ-103 §4):
  - drift_detected = true → release_blocked = true
  - release_blocked = true → hard-fail (DriftBlockError)
  - No warning-only mode
"""

from __future__ import annotations

import hashlib
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------


class DriftBlockError(RuntimeError):
    """
    Raised when drift is detected and release must be blocked.
    Hard-fail — must not be caught and suppressed.
    """


# ---------------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------------


@dataclass
class DriftEvent:
    condition: str  # MISSING | MODIFIED | EXTRA | STALE_ZIP
    path: str  # affected file path
    expected_sha256: Optional[str] = (
        None  # context source sha256 (null for EXTRA/STALE_ZIP)
    )
    actual_sha256: Optional[str] = None  # runpack file sha256 (null for MISSING)


@dataclass
class DriftReport:
    runpack: str
    drift_detected: bool
    drift_events: list[DriftEvent] = field(default_factory=list)
    release_blocked: bool = False

    def __post_init__(self) -> None:
        # Invariant: release_blocked iff drift_detected
        if self.drift_detected:
            self.release_blocked = True


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def sha256_file(path: Path) -> str:
    """Compute hex sha256 of file at path."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    """Compute hex sha256 of bytes."""
    return hashlib.sha256(data).hexdigest()


def parse_manifest_paths(manifest_path: Path) -> list[str]:
    """
    Extract declared source paths from a manifest .md file.

    Parses lines that look like:
      - context/schemas/foo.md
      - runtime/router/host_router.py

    Returns a list of relative path strings as declared in the manifest.
    Only includes lines under proper manifest sections (list items starting
    with '- ' that look like file paths with an extension).
    """
    paths: list[str] = []
    path_pattern = re.compile(r"^-\s+([\w/.\-]+\.\w+)\s*$")

    with manifest_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            m = path_pattern.match(line)
            if m:
                candidate = m.group(1)
                # Exclude glob-style exclusions and README-style entries
                if "**" not in candidate and not candidate.startswith("#"):
                    paths.append(candidate)

    return paths


# ---------------------------------------------------------------------------
# Core drift check
# ---------------------------------------------------------------------------


def check_runpack_drift(
    *,
    manifest_path: Path,
    context_root: Path,
    runpack_dir: Path,
    zip_path: Optional[Path] = None,
) -> DriftReport:
    """
    Run drift detection for one runpack against its manifest (WQ-103 §3).

    Args:
        manifest_path:  Path to manifest .md file
        context_root: Root of innerlight_v_next (context source)
        runpack_dir:    Path to the flat runpack directory
        zip_path:       Optional path to the portable zip for STALE_ZIP check

    Returns DriftReport with drift_detected and drift_events populated.
    """
    runpack_name = runpack_dir.name
    events: list[DriftEvent] = []

    declared_paths = parse_manifest_paths(manifest_path)
    declared_set: set[str] = set(declared_paths)

    # Step 1+2: check each declared path for MISSING or MODIFIED
    for rel_path in declared_paths:
        context_file = context_root / rel_path
        runpack_file = runpack_dir / rel_path

        if not context_file.exists():
            # context source missing — structural error but record it
            events.append(
                DriftEvent(
                    condition="MISSING",
                    path=rel_path,
                    expected_sha256=None,
                    actual_sha256=None,
                )
            )
            continue

        expected_sha = sha256_file(context_file)

        if not runpack_file.exists():
            events.append(
                DriftEvent(
                    condition="MISSING",
                    path=rel_path,
                    expected_sha256=expected_sha,
                    actual_sha256=None,
                )
            )
            continue

        actual_sha = sha256_file(runpack_file)
        if expected_sha != actual_sha:
            events.append(
                DriftEvent(
                    condition="MODIFIED",
                    path=rel_path,
                    expected_sha256=expected_sha,
                    actual_sha256=actual_sha,
                )
            )

    # Step 3: scan runpack for EXTRA files (not declared in manifest)
    if runpack_dir.exists():
        for runpack_file in runpack_dir.rglob("*"):
            if runpack_file.is_file():
                try:
                    rel = str(runpack_file.relative_to(runpack_dir))
                    # Normalize to forward slashes
                    rel_normalized = rel.replace("\\", "/")
                except ValueError:
                    continue
                if rel_normalized not in declared_set:
                    events.append(
                        DriftEvent(
                            condition="EXTRA",
                            path=rel_normalized,
                            expected_sha256=None,
                            actual_sha256=sha256_file(runpack_file),
                        )
                    )

    # Step 4: STALE_ZIP check
    if zip_path is not None and zip_path.exists() and runpack_dir.exists():
        zip_sha = sha256_file(zip_path)

        # Compute sha256 of directory tree contents (deterministic: sorted paths)
        dir_hash = hashlib.sha256()
        for f in sorted(runpack_dir.rglob("*")):
            if f.is_file():
                rel = str(f.relative_to(runpack_dir)).replace("\\", "/")
                dir_hash.update(rel.encode())
                dir_hash.update(sha256_file(f).encode())
        dir_sha = dir_hash.hexdigest()

        # Also verify zip internal contents match directory
        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                zip_internal_hash = hashlib.sha256()
                for name in sorted(zf.namelist()):
                    info = zf.getinfo(name)
                    if not info.is_dir():
                        zip_internal_hash.update(name.encode())
                        zip_internal_hash.update(zf.read(name))
                zip_content_sha = zip_internal_hash.hexdigest()
        except Exception:
            zip_content_sha = "__unreadable__"

        if zip_content_sha != dir_sha:
            events.append(
                DriftEvent(
                    condition="STALE_ZIP",
                    path=str(zip_path),
                    expected_sha256=dir_sha,
                    actual_sha256=zip_content_sha,
                )
            )

    drift_detected = len(events) > 0
    return DriftReport(
        runpack=runpack_name,
        drift_detected=drift_detected,
        drift_events=events,
        release_blocked=drift_detected,
    )


def check_all_manifests(
    *,
    manifests_dir: Path,
    context_root: Path,
    runpacks_dir: Path,
    portable_dir: Optional[Path] = None,
) -> list[DriftReport]:
    """
    Run drift detection across all active manifests (WQ-103 §1).

    Active manifests: all *_runpack_v1.md files in manifests_dir.
    Returns one DriftReport per manifest.
    """
    reports: list[DriftReport] = []

    manifest_files = sorted(manifests_dir.glob("*_runpack_v1.md"))
    for manifest_path in manifest_files:
        # Derive runpack name from manifest filename: claude_runpack_v1.md → v1_claude_runpack
        stem = manifest_path.stem  # e.g. claude_runpack_v1
        parts = stem.split("_")
        # Reconstruct runpack dir name: v1_<host>_runpack
        if len(parts) >= 3:
            host = parts[0]
            version = parts[-1]  # v1
            runpack_name = f"{version}_{host}_runpack"
        else:
            runpack_name = stem

        runpack_dir = runpacks_dir / runpack_name
        zip_path: Optional[Path] = None
        if portable_dir is not None:
            candidate_zip = portable_dir / f"{runpack_name}.zip"
            if candidate_zip.exists():
                zip_path = candidate_zip

        report = check_runpack_drift(
            manifest_path=manifest_path,
            context_root=context_root,
            runpack_dir=runpack_dir,
            zip_path=zip_path,
        )
        reports.append(report)

    return reports


def assert_no_drift(reports: list[DriftReport]) -> None:
    """
    Hard-block release if any DriftReport shows drift_detected=true.

    Raises DriftBlockError — must not be caught and suppressed.
    No warning-only mode.
    """
    blocking = [r for r in reports if r.drift_detected]
    if blocking:
        summary = "; ".join(
            f"{r.runpack}: {len(r.drift_events)} drift event(s) "
            f"({', '.join(e.condition for e in r.drift_events[:3])}{'...' if len(r.drift_events) > 3 else ''})"
            for r in blocking
        )
        raise DriftBlockError(
            f"release blocked — drift detected in {len(blocking)} runpack(s): {summary}"
        )
