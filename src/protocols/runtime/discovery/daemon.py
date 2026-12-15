"""
DiscoveryDaemon (WQ-UNI-3209).

Periodic scheduler that runs the host-process + api-key-inventory scanners
per tenant, reconciles results against the witness registry, and persists
the resulting ReconciliationDiff.

Independent of runtime/witness/daemon.py (which is contract-frozen per
WQ-UNI-3117). This daemon owns its own PID file at
``runtime_state/discovery_daemon.pid``.

CLI entrypoint (`python -m runtime.discovery.daemon`) is excluded from
coverage via ``# pragma: no cover``.
"""

from __future__ import annotations

import logging
import signal
import time
from pathlib import Path

from src.protocols.runtime.discovery.agent_registry import AgentRegistry
from src.protocols.runtime.discovery.persistence import write_diff, write_inventory
from src.protocols.runtime.discovery.reconciliation import Reconciler
from src.protocols.runtime.discovery.scanner import ScannerEngine
from src.protocols.runtime.discovery.scanners.api_key_inventory import ApiKeyInventoryScanner
from src.protocols.runtime.discovery.scanners.host_process import HostProcessScanner
from src.protocols.runtime.discovery.schema_extensions import ReconciliationDiff


logger = logging.getLogger(__name__)


PID_FILE_RELPATH = Path("runtime_state") / "discovery_daemon.pid"
DEFAULT_WITNESS_LOG = Path("runtime_state") / "witness_events.jsonl"
SIGTERM_DRAIN_SECONDS = 5


class DiscoveryDaemon:
    """Periodic discovery scan + reconciliation daemon."""

    def __init__(
        self,
        scan_interval_seconds: int,
        tenants: tuple[str, ...],
        *,
        project_root: Path | None = None,
        witness_log_path: Path | None = None,
        engine: ScannerEngine | None = None,
        registry: AgentRegistry | None = None,
        clock: "callable | None" = None,
        sleep_fn: "callable | None" = None,
    ) -> None:
        if scan_interval_seconds <= 0:
            raise ValueError("scan_interval_seconds must be positive")
        if not tenants:
            raise ValueError("at least one tenant_id is required")

        self._interval = scan_interval_seconds
        self._tenants = tenants
        self._project_root = project_root or Path.cwd()
        self._witness_log_path = witness_log_path or (
            self._project_root / DEFAULT_WITNESS_LOG
        )
        self._engine = engine or ScannerEngine(
            providers=[HostProcessScanner(), ApiKeyInventoryScanner()]
        )
        self._registry = registry or AgentRegistry(self._witness_log_path)
        self._reconciler = Reconciler(self._registry)
        self._clock = clock or time.monotonic
        self._sleep = sleep_fn or time.sleep
        self._stop_requested = False

    @property
    def stop_requested(self) -> bool:
        return self._stop_requested

    def request_stop(self) -> None:
        """Set the stop flag (called by SIGTERM handler or tests)."""
        self._stop_requested = True

    def run_once(self, tenant_id: str) -> ReconciliationDiff:
        """Run a single scan + reconcile + persist cycle for one tenant."""
        if tenant_id not in self._tenants:
            raise ValueError(
                f"tenant_id {tenant_id!r} not registered with daemon "
                f"(known: {self._tenants!r})"
            )
        scan = self._engine.run_scan(
            tenant_id,
            provider_names=["host_process", "api_key_inventory"],
        )
        diff = self._reconciler.reconcile(scan)
        root = self._project_root / "runtime_state"
        write_inventory(tenant_id, scan.discovered_agents, root=root)
        write_diff(tenant_id, diff, root=root)
        logger.info(
            "DiscoveryDaemon tenant=%s scan_id=%s unregistered=%d drifted=%d clean=%d",
            tenant_id,
            scan.scan_id,
            len(diff.unregistered),
            len(diff.drifted),
            len(diff.clean),
        )
        return diff

    def run_forever(self) -> None:
        """Blocking loop: run_once for each tenant, sleep, repeat.

        Honours ``request_stop()``. Each interval is broken into 1-second
        sleeps so SIGTERM drain stays under SIGTERM_DRAIN_SECONDS.
        """
        self._install_signal_handlers()
        self._write_pid_file()
        try:
            while not self._stop_requested:
                for tenant_id in self._tenants:
                    if self._stop_requested:
                        break
                    try:
                        self.run_once(tenant_id)
                    except Exception as exc:  # noqa: BLE001
                        logger.error(
                            "DiscoveryDaemon tenant=%s scan failed: %s",
                            tenant_id,
                            exc,
                        )
                if self._stop_requested:
                    break
                self._interruptible_sleep(self._interval)
        finally:
            self._remove_pid_file()

    # ── helpers ────────────────────────────────────────────────────────

    def _interruptible_sleep(self, total_seconds: int) -> None:
        elapsed = 0
        while elapsed < total_seconds and not self._stop_requested:
            self._sleep(1)
            elapsed += 1

    def _install_signal_handlers(self) -> None:
        def _handle(_signum, _frame):  # pragma: no cover - exercised via direct call
            self.request_stop()

        try:
            signal.signal(signal.SIGTERM, _handle)
            signal.signal(signal.SIGINT, _handle)
        except (ValueError, OSError):  # pragma: no cover - non-main-thread test envs
            logger.debug("DiscoveryDaemon: signal handlers not installable")

    def _pid_file_path(self) -> Path:
        return self._project_root / PID_FILE_RELPATH

    def _write_pid_file(self) -> None:
        path = self._pid_file_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        import os
        path.write_text(str(os.getpid()), encoding="utf-8")

    def _remove_pid_file(self) -> None:
        path = self._pid_file_path()
        try:
            if path.exists():
                path.unlink()
        except OSError:  # pragma: no cover - cleanup best-effort
            logger.debug("DiscoveryDaemon: failed to remove pid file")


def _main() -> None:  # pragma: no cover - CLI entrypoint
    import argparse

    parser = argparse.ArgumentParser(description="Run the DiscoveryDaemon")
    parser.add_argument("--tenant", action="append", required=True)
    parser.add_argument("--interval", type=int, default=300)
    args = parser.parse_args()
    DiscoveryDaemon(
        scan_interval_seconds=args.interval,
        tenants=tuple(args.tenant),
    ).run_forever()


if __name__ == "__main__":  # pragma: no cover
    _main()
