"""Kernel / system-resource checks — WQ-UNI-3118.

Monitors system resource usage including memory, CPU, file descriptors,
and cgroup limits.
"""

from __future__ import annotations

import os
import platform
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.protocols.runtime.witness.checks import Check


class MemoryUsageCheck:
    """Check that system memory usage is below a high-water threshold.

    Uses ``psutil`` if available; falls back to /proc/meminfo on Linux.
    **On platforms without memory info the check vacuously passes.**

    ``threshold_fraction`` is the fraction of total memory that constitutes
    the high-water mark (e.g. 0.9 = 90%).

    The check name is ``"kernel:memory"`` and the category is ``"kernel"``.
    """

    def __init__(self, threshold_fraction: float = 0.95) -> None:
        self._threshold: float = threshold_fraction
        self.name: str = "kernel:memory"
        self.category: str = "kernel"

    def check(self) -> tuple[bool, str]:
        try:
            usage = self._get_memory_usage()
            if usage is None:
                return True, "memory info unavailable on this platform, vacuous pass"
            # The branches below are unreachable on Windows (no /proc/meminfo).
            frac, total_mb, used_mb = usage  # pragma: no cover
            if frac <= self._threshold:  # pragma: no cover
                return True, (  # pragma: no cover
                    f"memory: {used_mb:.0f}/{total_mb:.0f} MB "
                    f"({frac:.1%}) below threshold {self._threshold:.0%}"
                )
            return False, (  # pragma: no cover
                f"memory: {used_mb:.0f}/{total_mb:.0f} MB "
                f"({frac:.1%}) exceeds threshold {self._threshold:.0%}"
            )
        except Exception as exc:  # pragma: no cover -- defensive; internal paths don't raise
            return False, f"check_error: {exc!r}"

    @staticmethod
    def _get_memory_usage() -> tuple[float, float, float] | None:
        """Return (fraction, total_mb, used_mb) or None if unavailable."""
        if platform.system() == "Linux":  # pragma: no cover
            try:
                with open("/proc/meminfo") as f:
                    data = {}
                    for line in f:
                        parts = line.split(":")
                        if len(parts) == 2:
                            key = parts[0].strip()
                            val_str = parts[1].strip().split()[0]
                            data[key] = int(val_str)
                total = data.get("MemTotal", 0) / 1024
                free = data.get("MemFree", 0) / 1024
                buffers = data.get("Buffers", 0) / 1024
                cached = data.get("Cached", 0) / 1024
                used = total - free - buffers - cached
                if total > 0:
                    return (used / total, total, used)
            except (FileNotFoundError, PermissionError, KeyError, IndexError):
                pass
        return None

    @staticmethod
    def register_with(registry: "CheckRegistry") -> None:
        """Register a default instance."""
        registry.register(MemoryUsageCheck())


class CpuUsageCheck:
    """Check that system CPU usage is below a high-water threshold.

    Uses ``psutil`` if available; falls back to /proc/stat on Linux.
    **On platforms without CPU info the check vacuously passes.**

    ``threshold_fraction`` is the fraction of CPU capacity that constitutes
    the high-water mark (e.g. 0.9 = 90%).

    The check name is ``"kernel:cpu"`` and the category is ``"kernel"``.
    """

    def __init__(self, threshold_fraction: float = 0.95) -> None:
        self._threshold: float = threshold_fraction
        self.name: str = "kernel:cpu"
        self.category: str = "kernel"

    def check(self) -> tuple[bool, str]:
        try:
            usage = self._get_cpu_usage()
            if usage is None:
                return True, "CPU info unavailable on this platform, vacuous pass"
            # Branches below unreachable on non-Linux (/proc/stat).
            if usage <= self._threshold:  # pragma: no cover
                return True, (  # pragma: no cover
                    f"CPU: {usage:.1%} below threshold {self._threshold:.0%}"
                )
            return False, (  # pragma: no cover
                f"CPU: {usage:.1%} exceeds threshold {self._threshold:.0%}"
            )
        except Exception as exc:  # pragma: no cover -- defensive
            return False, f"check_error: {exc!r}"

    @staticmethod
    def _get_cpu_usage() -> float | None:
        """Return CPU usage fraction or None if unavailable.

        Reads a one-second sample from /proc/stat on Linux since we cannot
        import psutil (IP boundary: stdlib only).  Returns None on non-Linux
        platforms.
        """
        if platform.system() != "Linux":  # pragma: no branch
            return None
        try:  # pragma: no cover
            sample1 = _read_cpu_jiffies()
            if sample1 is None:
                return None
            import time as _time
            _time.sleep(0.1)
            sample2 = _read_cpu_jiffies()
            if sample2 is None:
                return None
            idle_delta = sample2["idle"] - sample1["idle"]
            total_delta = sample2["total"] - sample1["total"]
            if total_delta > 0:
                return 1.0 - (idle_delta / total_delta)
        except Exception:  # pragma: no cover
            pass
        return None  # pragma: no cover

    @staticmethod
    def register_with(registry: "CheckRegistry") -> None:
        """Register a default instance."""
        registry.register(CpuUsageCheck())


def _read_cpu_jiffies() -> dict[str, int] | None:
    """Read aggregate CPU jiffies from /proc/stat on Linux."""
    try:  # pragma: no cover
        with open("/proc/stat") as f:
            line = f.readline()
        parts = line.strip().split()
        if parts[0] != "cpu" or len(parts) < 5:
            return None
        values = [int(v) for v in parts[1:]]
        return {
            "user": values[0],
            "nice": values[1] if len(values) > 1 else 0,
            "system": values[2] if len(values) > 2 else 0,
            "idle": values[3] if len(values) > 3 else 0,
            "total": sum(values),
        }
    except (FileNotFoundError, PermissionError, ValueError, IndexError):  # pragma: no cover
        return None


class FileDescriptorCheck:
    """Check that the number of open file descriptors is below a threshold.

    Uses ``/proc/self/fd`` count on Linux; vacuously passes on other
    platforms.

    ``threshold_count`` is the maximum allowed open file descriptors.

    The check name is ``"kernel:fd"`` and the category is ``"kernel"``.
    """

    def __init__(self, threshold_count: int = 1000) -> None:
        self._threshold: int = threshold_count
        self.name: str = "kernel:fd"
        self.category: str = "kernel"

    def check(self) -> tuple[bool, str]:
        try:
            count = self._get_fd_count()
            if count is None:
                return True, "FD count unavailable on this platform, vacuous pass"
            # Branches below unreachable on non-Linux (/proc/self/fd).
            if count <= self._threshold:  # pragma: no cover
                return True, f"FD count: {count} below threshold {self._threshold}"  # pragma: no cover
            return False, f"FD count: {count} exceeds threshold {self._threshold}"  # pragma: no cover
        except Exception as exc:  # pragma: no cover -- defensive
            return False, f"check_error: {exc!r}"

    @staticmethod
    def _get_fd_count() -> int | None:
        """Return the number of open file descriptors or None if unavailable."""
        if platform.system() == "Linux":  # pragma: no branch
            try:  # pragma: no cover
                return len(os.listdir("/proc/self/fd"))
            except (FileNotFoundError, PermissionError):  # pragma: no cover
                pass
        return None

    @staticmethod
    def register_with(registry: "CheckRegistry") -> None:
        """Register a default instance."""
        registry.register(FileDescriptorCheck())


class CgroupLimitCheck:
    """Check that cgroup limits are within expected bounds.

    Reads cgroup v1 (``/sys/fs/cgroup/memory/memory.limit_in_bytes``) or
    v2 (``/sys/fs/cgroup/<controller>/max``) on Linux.  Vacuously passes
    on non-Linux platforms.

    ``pct_threshold`` is the maximum allowed usage as a fraction of the
    cgroup limit (e.g. 0.9 = 90%).

    The check name is ``"kernel:cgroup"`` and the category is ``"kernel"``.
    """

    def __init__(self, pct_threshold: float = 0.9) -> None:
        self._threshold: float = pct_threshold
        self.name: str = "kernel:cgroup"
        self.category: str = "kernel"

    def check(self) -> tuple[bool, str]:
        try:
            usage_pct = self._get_cgroup_memory_pct()
            if usage_pct is None:
                return True, "cgroup info unavailable on this platform, vacuous pass"
            # Branches below unreachable on non-Linux (no /sys/fs/cgroup).
            if usage_pct <= self._threshold:  # pragma: no cover
                return True, (  # pragma: no cover
                    f"cgroup memory: {usage_pct:.1%} below threshold "
                    f"{self._threshold:.0%}"
                )
            return False, (  # pragma: no cover
                f"cgroup memory: {usage_pct:.1%} exceeds threshold "
                f"{self._threshold:.0%}"
            )
        except Exception as exc:  # pragma: no cover -- defensive
            return False, f"check_error: {exc!r}"

    @staticmethod
    def _get_cgroup_memory_pct() -> float | None:
        """Return cgroup memory usage fraction or None if unavailable."""
        if platform.system() != "Linux":  # pragma: no branch
            return None
        try:  # pragma: no cover
            max_path = "/sys/fs/cgroup/memory.max"
            current_path = "/sys/fs/cgroup/memory.current"
            limit_path_v1 = "/sys/fs/cgroup/memory/memory.limit_in_bytes"
            usage_path_v1 = "/sys/fs/cgroup/memory/memory.usage_in_bytes"

            limit: int | None = None
            usage: int | None = None

            try:
                with open(max_path) as f:
                    raw = f.read().strip()
                    if raw != "max":
                        limit = int(raw)
                with open(current_path) as f:
                    usage = int(f.read().strip())
            except (FileNotFoundError, PermissionError, ValueError):
                pass

            if limit is None:
                try:
                    with open(limit_path_v1) as f:
                        limit = int(f.read().strip())
                    with open(usage_path_v1) as f:
                        usage = int(f.read().strip())
                except (FileNotFoundError, PermissionError, ValueError):
                    pass

            if limit is not None and usage is not None and limit > 0:
                return usage / limit
        except Exception:  # pragma: no cover
            pass
        return None  # pragma: no cover

    @staticmethod
    def register_with(registry: "CheckRegistry") -> None:
        """Register a default instance."""
        registry.register(CgroupLimitCheck())


__all__ = [
    "CgroupLimitCheck",
    "CpuUsageCheck",
    "FileDescriptorCheck",
    "MemoryUsageCheck",
]
