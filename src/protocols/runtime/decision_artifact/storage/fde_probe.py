"""OS-level full-disk-encryption detection.

WQ-UNI-3402. Used as the fallback signal when SQLCipher is unavailable
but the host disk is still encrypted. Result is cached for the process
lifetime; probe state is stable per boot.
"""
from __future__ import annotations

import logging
import re
import subprocess
import sys


_log = logging.getLogger(__name__)
_cache: dict[str, bool] = {}


def _probe_windows() -> bool:
    try:
        out = subprocess.run(
            ["manage-bde", "-status", "C:"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        _log.debug("manage-bde probe failed: %s", exc)
        return False
    return bool(re.search(r"Protection Status:\s+Protection On", out.stdout))


def _probe_darwin() -> bool:  # pragma: no cover - macOS-only

    try:
        out = subprocess.run(
            ["fdesetup", "status"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        _log.debug("fdesetup probe failed: %s", exc)
        return False
    return "FileVault is On." in out.stdout


def _probe_linux() -> bool:  # pragma: no cover - Linux-only

    try:
        out = subprocess.run(
            ["lsblk", "-o", "NAME,TYPE", "-nr"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        _log.debug("lsblk probe failed: %s", exc)
        return False
    for line in out.stdout.splitlines():
        if line.strip().endswith(" crypt"):
            return True
    return False


def os_fde_detected() -> bool:
    """True iff the host OS reports active disk encryption. Cached."""
    plat = sys.platform
    if plat in _cache:
        return _cache[plat]
    if plat == "win32":
        result = _probe_windows()
    elif plat == "darwin":  # pragma: no cover - platform gated
        result = _probe_darwin()
    elif plat.startswith("linux"):  # pragma: no cover - platform gated
        result = _probe_linux()
    else:  # pragma: no cover - platform gated
        result = False
    _cache[plat] = result
    return result


def _reset_cache_for_tests() -> None:
    """Test hook — never call from production code."""
    _cache.clear()
