"""FreshnessWindow + evaluate_freshness tests (WQ-UNI-3409)."""
from __future__ import annotations

import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.monitor import (
    AssuranceStatus,
    FreshnessWindow,
    MonitorRegistry,
    MonitorTarget,
    VerificationResult,
)


# ---------------------------------------------------------------------------
# FreshnessWindow resolution
# ---------------------------------------------------------------------------


class TestFreshnessWindow:
    def test_default_window(self):
        fw = FreshnessWindow()
        assert fw.window_for("m1", MonitorTarget.monitor) == timedelta(hours=1)

    def test_per_target_override(self):
        fw = FreshnessWindow(
            per_target={MonitorTarget.claim_gate: timedelta(minutes=30)}
        )
        assert fw.window_for("m1", MonitorTarget.monitor) == timedelta(hours=1)
        assert fw.window_for("m2", MonitorTarget.claim_gate) == timedelta(minutes=30)

    def test_per_monitor_override_wins(self):
        fw = FreshnessWindow(
            per_target={MonitorTarget.monitor: timedelta(minutes=30)},
            per_monitor={"m1": timedelta(minutes=5)},
        )
        assert fw.window_for("m1", MonitorTarget.monitor) == timedelta(minutes=5)
        assert fw.window_for("m2", MonitorTarget.monitor) == timedelta(minutes=30)

    def test_none_window_disables_enforcement(self):
        fw = FreshnessWindow(
            default=None,
            per_target={MonitorTarget.monitor: timedelta(hours=1)},
            per_monitor={"m1": None},
        )
        assert fw.window_for("m1", MonitorTarget.monitor) is None
        assert fw.window_for("m2", MonitorTarget.monitor) == timedelta(hours=1)

    def test_default_none_disables_all(self):
        fw = FreshnessWindow(default=None)
        assert fw.window_for("any", MonitorTarget.monitor) is None


# ---------------------------------------------------------------------------
# evaluate_freshness
# ---------------------------------------------------------------------------


def _result(
    monitor_id="m1",
    target=MonitorTarget.monitor,
    status=AssuranceStatus.current,
    observed_at=None,
):
    return VerificationResult(
        monitor_id=monitor_id,
        target=target,
        status=status,
        observed_at=observed_at or datetime.now(timezone.utc).isoformat(),
    )


def _ts(offset_seconds: int) -> str:
    """ISO timestamp offset from now by ``offset_seconds`` (negative = past)."""
    return (datetime.now(timezone.utc) + timedelta(seconds=offset_seconds)).isoformat()


class TestEvaluateFreshness:
    def test_no_window_returns_empty(self):
        reg = MonitorRegistry()
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(
            _result(observed_at=_ts(-7200)), verifier="bob"
        )
        assert reg.evaluate_freshness() == {}

    def test_current_within_window_not_stale(self):
        reg = MonitorRegistry(freshness_window=FreshnessWindow(default=timedelta(hours=2)))
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(
            _result(observed_at=_ts(-1800)), verifier="bob"  # 30 min ago, window=2h
        )
        assert reg.evaluate_freshness() == {}

    def test_current_outside_window_stale(self):
        reg = MonitorRegistry(freshness_window=FreshnessWindow(default=timedelta(minutes=10)))
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(
            _result(observed_at=_ts(-1800)), verifier="bob"  # 30 min ago, window=10m
        )
        stale = reg.evaluate_freshness()
        assert stale == {"m1": AssuranceStatus.stale}

    def test_no_verification_excluded(self):
        reg = MonitorRegistry(freshness_window=FreshnessWindow(default=timedelta(minutes=5)))
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        assert reg.evaluate_freshness() == {}

    def test_verifier_set_failed_excluded(self):
        """Only 'current' can auto-stale; verifier-set failed is left alone."""
        reg = MonitorRegistry(freshness_window=FreshnessWindow(default=timedelta(minutes=5)))
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(
            _result(status=AssuranceStatus.failed, observed_at=_ts(-3600)),
            verifier="bob",
        )
        assert reg.evaluate_freshness() == {}

    def test_verifier_set_stale_excluded(self):
        """Verifier-observed stale is not re-reported as auto-stale."""
        reg = MonitorRegistry(freshness_window=FreshnessWindow(default=timedelta(minutes=5)))
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(
            _result(status=AssuranceStatus.stale, observed_at=_ts(-3600)),
            verifier="bob",
        )
        assert reg.evaluate_freshness() == {}

    def test_per_target_window(self):
        fw = FreshnessWindow(
            default=timedelta(hours=24),
            per_target={MonitorTarget.claim_gate: timedelta(minutes=5)},
        )
        reg = MonitorRegistry(freshness_window=fw)
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.register(monitor_id="m2", target=MonitorTarget.claim_gate, owner="alice")
        reg.record_verification(
            _result("m1", MonitorTarget.monitor, observed_at=_ts(-3600)),
            verifier="bob",
        )
        reg.record_verification(
            _result("m2", MonitorTarget.claim_gate, observed_at=_ts(-3600)),
            verifier="bob",
        )
        stale = reg.evaluate_freshness()
        # m1: 1h old, 24h window → not stale
        # m2: 1h old, 5m window → stale
        assert "m1" not in stale
        assert stale.get("m2") is AssuranceStatus.stale

    def test_per_monitor_override(self):
        fw = FreshnessWindow(
            default=timedelta(hours=1),
            per_monitor={"m1": timedelta(minutes=2)},
        )
        reg = MonitorRegistry(freshness_window=fw)
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.register(monitor_id="m2", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(
            _result("m1", observed_at=_ts(-600)),  # 10 min ago, window=2m → stale
            verifier="bob",
        )
        reg.record_verification(
            _result("m2", observed_at=_ts(-600)),  # 10 min ago, window=1h → not stale
            verifier="bob",
        )
        stale = reg.evaluate_freshness()
        assert stale == {"m1": AssuranceStatus.stale}

    def test_monitor_with_none_window_never_stales(self):
        fw = FreshnessWindow(
            default=timedelta(minutes=5),
            per_monitor={"m1": None},
        )
        reg = MonitorRegistry(freshness_window=fw)
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(
            _result("m1", observed_at=_ts(-7200)), verifier="bob"
        )
        assert reg.evaluate_freshness() == {}

    def test_only_latest_verification_matters(self):
        reg = MonitorRegistry(freshness_window=FreshnessWindow(default=timedelta(minutes=10)))
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        # Old verification — would be stale
        reg.record_verification(
            _result(observed_at=_ts(-3600)), verifier="bob"
        )
        # Fresh verification — keeps it current
        reg.record_verification(
            _result(observed_at=_ts(-60)), verifier="bob"
        )
        assert reg.evaluate_freshness() == {}

    def test_explicit_now_param(self):
        reg = MonitorRegistry(freshness_window=FreshnessWindow(default=timedelta(hours=1)))
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        observed = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        reg.record_verification(
            _result(observed_at=observed.isoformat()), verifier="bob"
        )
        # now = 2 hours after observed → stale with 1h window
        now = observed + timedelta(hours=2)
        stale = reg.evaluate_freshness(now=now)
        assert stale == {"m1": AssuranceStatus.stale}


# ---------------------------------------------------------------------------
# effective_status
# ---------------------------------------------------------------------------


class TestEffectiveStatus:
    def test_returns_recorded_when_not_current(self):
        reg = MonitorRegistry(freshness_window=FreshnessWindow(default=timedelta(minutes=5)))
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(
            _result(status=AssuranceStatus.failed, observed_at=_ts(-3600)),
            verifier="bob",
        )
        assert reg.effective_status("m1") is AssuranceStatus.failed

    def test_returns_current_when_within_window(self):
        reg = MonitorRegistry(freshness_window=FreshnessWindow(default=timedelta(hours=2)))
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(
            _result(observed_at=_ts(-60)), verifier="bob"
        )
        assert reg.effective_status("m1") is AssuranceStatus.current

    def test_returns_stale_when_outside_window(self):
        reg = MonitorRegistry(freshness_window=FreshnessWindow(default=timedelta(minutes=1)))
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(
            _result(observed_at=_ts(-600)), verifier="bob"
        )
        assert reg.effective_status("m1") is AssuranceStatus.stale

    def test_returns_unknown_when_no_verification(self):
        reg = MonitorRegistry(freshness_window=FreshnessWindow(default=timedelta(minutes=5)))
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        assert reg.effective_status("m1") is AssuranceStatus.unknown

    def test_no_window_returns_recorded(self):
        """Without freshness_window, effective_status == recorded status."""
        reg = MonitorRegistry()
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(
            _result(observed_at=_ts(-7200)), verifier="bob"
        )
        assert reg.effective_status("m1") is AssuranceStatus.current


# ---------------------------------------------------------------------------
# Boundary cases
# ---------------------------------------------------------------------------


class TestBoundaryCases:
    def test_exactly_at_window_boundary_not_stale(self):
        """observed_at + window == now → not stale (must exceed, not meet)."""
        fw = FreshnessWindow(default=timedelta(hours=1))
        reg = MonitorRegistry(freshness_window=fw)
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        now = datetime.now(timezone.utc)
        observed = now - timedelta(hours=1)
        reg.record_verification(
            _result(observed_at=observed.isoformat()), verifier="bob"
        )
        assert reg.evaluate_freshness(now=now) == {}

    def test_one_second_past_window_is_stale(self):
        fw = FreshnessWindow(default=timedelta(hours=1))
        reg = MonitorRegistry(freshness_window=fw)
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        now = datetime.now(timezone.utc)
        observed = now - timedelta(hours=1, seconds=1)
        reg.record_verification(
            _result(observed_at=observed.isoformat()), verifier="bob"
        )
        stale = reg.evaluate_freshness(now=now)
        assert stale == {"m1": AssuranceStatus.stale}

    def test_invalid_observed_at_skipped(self):
        """Malformed timestamps are skipped rather than raising."""
        reg = MonitorRegistry(freshness_window=FreshnessWindow(default=timedelta(minutes=5)))
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        # Inject a result with bad observed_at via the internal entry
        entry = reg._monitors["m1"]
        entry.history.append(
            VerificationResult(
                monitor_id="m1",
                target=MonitorTarget.monitor,
                status=AssuranceStatus.current,
                observed_at="not-a-timestamp",
            )
        )
        assert reg.evaluate_freshness() == {}


# ---------------------------------------------------------------------------
# Integration with persistence (WQ-UNI-3408)
# ---------------------------------------------------------------------------


class TestFreshnessWithPersistence:
    def test_freshness_works_with_persisted_registry(self):
        db_path = Path(tempfile.NamedTemporaryFile(suffix=".db", delete=False).name)
        try:
            fw = FreshnessWindow(default=timedelta(minutes=10))
            reg = MonitorRegistry(db_path=db_path, freshness_window=fw)
            reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
            reg.record_verification(
                _result(observed_at=_ts(-3600)), verifier="bob"
            )
            reg.close()

            # Reload — freshness window should still apply
            reg2 = MonitorRegistry(db_path=db_path, freshness_window=fw)
            try:
                assert reg2.effective_status("m1") is AssuranceStatus.stale
            finally:
                reg2.close()
        finally:
            for ext in ("", "-wal", "-shm"):
                p = Path(str(db_path) + ext)
                p.unlink(missing_ok=True)
