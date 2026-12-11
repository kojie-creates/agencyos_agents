"""
Tests for runtime/evf/upload_rate_limit.OrgUploadRateLimiter — WQ-UNI-3026.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.evf.upload_rate_limit import (
    DEFAULT_MAX_UPLOADS,
    DEFAULT_WINDOW_SECONDS,
    OrgUploadRateLimiter,
)


class TestOrgUploadRateLimiter:
    def test_defaults_match_architect_design(self):
        assert DEFAULT_MAX_UPLOADS == 20
        assert DEFAULT_WINDOW_SECONDS == 24 * 60 * 60

    def test_constructor_rejects_zero_max_uploads(self):
        with pytest.raises(ValueError):
            OrgUploadRateLimiter(max_uploads=0)

    def test_constructor_rejects_negative_window(self):
        with pytest.raises(ValueError):
            OrgUploadRateLimiter(window_seconds=-1)

    def test_first_call_allowed(self):
        limiter = OrgUploadRateLimiter(max_uploads=2)
        assert limiter.check_and_record("org_a") is True

    def test_under_cap_all_allowed(self):
        limiter = OrgUploadRateLimiter(max_uploads=5)
        for _ in range(5):
            assert limiter.check_and_record("org_a") is True

    def test_at_cap_next_call_denied(self):
        limiter = OrgUploadRateLimiter(max_uploads=3)
        for _ in range(3):
            assert limiter.check_and_record("org_a") is True
        # 4th must be denied — and must NOT consume a slot.
        assert limiter.check_and_record("org_a") is False
        assert limiter.current_count("org_a") == 3

    def test_per_org_isolation(self):
        limiter = OrgUploadRateLimiter(max_uploads=2)
        limiter.check_and_record("org_a")
        limiter.check_and_record("org_a")
        # org_b is independent.
        assert limiter.check_and_record("org_b") is True

    def test_check_and_record_requires_org_id(self):
        limiter = OrgUploadRateLimiter()
        with pytest.raises(ValueError):
            limiter.check_and_record("")

    def test_current_count_empty_org(self):
        limiter = OrgUploadRateLimiter()
        assert limiter.current_count("nope") == 0

    def test_current_count_empty_string_arg(self):
        limiter = OrgUploadRateLimiter()
        assert limiter.current_count("") == 0

    def test_reset_single_org(self):
        limiter = OrgUploadRateLimiter(max_uploads=2)
        limiter.check_and_record("org_a")
        limiter.reset("org_a")
        assert limiter.current_count("org_a") == 0

    def test_reset_all(self):
        limiter = OrgUploadRateLimiter(max_uploads=2)
        limiter.check_and_record("org_a")
        limiter.check_and_record("org_b")
        limiter.reset()
        assert limiter.current_count("org_a") == 0
        assert limiter.current_count("org_b") == 0

    def test_partial_eviction_keeps_recent_entries(self, monkeypatch):
        """Eviction only drops entries OLDER than the window — recent entries stay."""
        import runtime.evf.upload_rate_limit as mod

        clock = {"t": 1000.0}
        monkeypatch.setattr(mod.time, "time", lambda: clock["t"])
        limiter = OrgUploadRateLimiter(max_uploads=5, window_seconds=60.0)
        # Three calls at t=1000, 1010, 1059.
        assert limiter.check_and_record("org_a") is True
        clock["t"] = 1010.0
        assert limiter.check_and_record("org_a") is True
        clock["t"] = 1059.0
        assert limiter.check_and_record("org_a") is True
        # At t=1062 the first entry (1000) is stale; second (1010) and
        # third (1059) remain. current_count must hit the eviction loop
        # exactly once.
        clock["t"] = 1062.0
        assert limiter.current_count("org_a") == 2

    def test_eviction_when_window_passes(self, monkeypatch):
        """Stale entries leave the deque once they fall outside the window."""
        import runtime.evf.upload_rate_limit as mod

        clock = {"t": 1000.0}

        def fake_time():
            return clock["t"]

        monkeypatch.setattr(mod.time, "time", fake_time)
        limiter = OrgUploadRateLimiter(max_uploads=2, window_seconds=60.0)
        assert limiter.check_and_record("org_a") is True
        assert limiter.check_and_record("org_a") is True
        assert limiter.check_and_record("org_a") is False
        # Advance past the window — old entries should be evicted.
        clock["t"] += 61
        assert limiter.current_count("org_a") == 0
        # And eviction from inside check_and_record (line 78) is exercised
        # by allowing a fresh record-after-stale.
        assert limiter.check_and_record("org_a") is True

    def test_check_and_record_evicts_stale_then_allows(self, monkeypatch):
        """check_and_record's eviction loop runs even when a slot is available."""
        import runtime.evf.upload_rate_limit as mod

        clock = {"t": 1000.0}
        monkeypatch.setattr(mod.time, "time", lambda: clock["t"])
        limiter = OrgUploadRateLimiter(max_uploads=3, window_seconds=60.0)
        assert limiter.check_and_record("org_a") is True
        assert limiter.check_and_record("org_a") is True
        # Advance well past the window — both prior entries become stale.
        clock["t"] = 2000.0
        # The next check_and_record exercises the eviction loop body.
        assert limiter.check_and_record("org_a") is True
        assert limiter.current_count("org_a") == 1
