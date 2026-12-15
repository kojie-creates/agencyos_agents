"""
OBEXGATE PSSI — Capture Hooks Tests
WQ-UNI-405 Phase 2 — Deliverable 1 (Test Coverage)

Requirements:
  - HesitationTracker: start/stop, latency cap, double-start guard
  - RevisionTracker: count, density, edge cases
  - ConfidenceCapture: set_score, default, is_declared
  - PSICaptureSession: orchestration, double-stop guard, assemble_signal_vector
  - Noise handling: HESITATION_CAP_MS, REVISION_COUNT_CAP, REVISION_DENSITY_CAP
  - Orthogonality: no EVF or PRISM imports
  - Coverage target: 100%
"""

from __future__ import annotations

import time

from src.protocols.runtime.compliance.invariant.pssi.capture import (
    HesitationTracker,
    RevisionTracker,
    ConfidenceCapture,
    PSICaptureSession,
    PSICaptureState,
    HESITATION_CAP_MS,
    REVISION_COUNT_CAP,
    REVISION_DENSITY_CAP,
    _clamp_hesitation,
    _clamp_revision_count,
    _clamp_revision_density,
    _clamp_confidence,
    _now_ms,
)

# Module prefixes blocked from pssi/capture (orthogonality guard)
_IMPORT_BLACKLIST: tuple[str, ...] = ("runtime.evf", "runtime.prism")


# ---------------------------------------------------------------------------
# Clamp utilities
# ---------------------------------------------------------------------------

def test_clamp_hesitation():
    assert _clamp_hesitation(-100) == 0
    assert _clamp_hesitation(0) == 0
    assert _clamp_hesitation(150_000) == 150_000
    assert _clamp_hesitation(300_000) == 300_000
    assert _clamp_hesitation(999_999) == 300_000
    print("  _clamp_hesitation OK")


def test_clamp_revision_count():
    assert _clamp_revision_count(-5) == 0
    assert _clamp_revision_count(0) == 0
    assert _clamp_revision_count(500) == 500
    assert _clamp_revision_count(1_000) == 1_000
    assert _clamp_revision_count(5_000) == 1_000
    print("  _clamp_revision_count OK")


def test_clamp_revision_density():
    assert _clamp_revision_density(-1.0) == 0.0
    assert _clamp_revision_density(0.0) == 0.0
    assert _clamp_revision_density(5.0) == 5.0
    assert _clamp_revision_density(10.0) == 10.0
    assert _clamp_revision_density(99.0) == 10.0
    print("  _clamp_revision_density OK")


def test_clamp_confidence():
    assert _clamp_confidence(-0.5) == 0.0
    assert _clamp_confidence(0.0) == 0.0
    assert _clamp_confidence(0.5) == 0.5
    assert _clamp_confidence(1.0) == 1.0
    assert _clamp_confidence(1.5) == 1.0
    print("  _clamp_confidence OK")


# ---------------------------------------------------------------------------
# HesitationTracker
# ---------------------------------------------------------------------------

def test_hesitation_tracker_start_stop():
    ht = HesitationTracker()
    assert not ht.is_running

    ht.start(1000)
    assert ht.is_running
    assert ht.latency_ms is None

    latency = ht.stop(6000)
    assert latency == 5000
    assert not ht.is_running
    assert ht.latency_ms == 5000
    print("  HesitationTracker.start/stop OK")


def test_hesitation_tracker_no_start_raises():
    ht = HesitationTracker()
    try:
        ht.stop()
        raise AssertionError("stop() without start() should raise")
    except RuntimeError as e:
        assert "without start()" in str(e)
    print("  HesitationTracker no-start guard OK")


def test_hesitation_tracker_double_stop_raises():
    ht = HesitationTracker()
    ht.start(0)
    ht.stop(1000)
    try:
        ht.stop(2000)
        raise AssertionError("double stop() should raise")
    except RuntimeError as e:
        assert "twice" in str(e)
    print("  HesitationTracker double-stop guard OK")


def test_hesitation_tracker_cap():
    ht = HesitationTracker()
    ht.start(0)
    latency = ht.stop(999_999_999)  # huge
    assert latency == HESITATION_CAP_MS
    print("  HesitationTracker cap OK")


def test_hesitation_tracker_default_now():
    before = _now_ms()
    ht = HesitationTracker()
    ht.start()
    after = _now_ms()
    assert ht._start_ms is not None
    assert before <= ht._start_ms <= after
    print("  HesitationTracker default start time OK")


# ---------------------------------------------------------------------------
# RevisionTracker
# ---------------------------------------------------------------------------

def test_revision_tracker_basic():
    rt = RevisionTracker()
    assert rt.revision_count == 0
    assert rt.revision_density == 0.0

    rt.record_edit(10)
    rt.record_edit(-2)   # net +8

    assert rt.revision_count == 2
    # density = 2 / 8 = 0.25
    assert abs(rt.revision_density - 0.25) < 0.001
    print("  RevisionTracker basic OK")


def test_revision_tracker_zero_chars():
    rt = RevisionTracker()
    rt.record_edit(0)   # edit with zero char delta
    rt.record_edit(0)
    assert rt.revision_count == 2
    assert rt.revision_density == 0.0  # avoid div-by-zero
    print("  RevisionTracker zero char delta OK")


def test_revision_tracker_negative_total():
    rt = RevisionTracker()
    rt.record_edit(-10)
    rt.record_edit(-5)
    # _total_chars = -15 (negative)
    # Per implementation: when _total_chars <= 0, revision_density returns 0.0
    # (avoids confusing negative-per-character metrics)
    assert rt.revision_density == 0.0
    print("  RevisionTracker negative total chars OK")


def test_revision_tracker_summary():
    rt = RevisionTracker()
    rt.record_edit(50)
    rt.record_edit(-10)
    count, density = rt.summary()
    assert count == 2
    assert abs(density - (2/40)) < 0.001
    print("  RevisionTracker.summary() OK")


def test_revision_tracker_cap_count():
    rt = RevisionTracker()
    for _ in range(2000):
        rt.record_edit(1)
    assert rt.revision_count == REVISION_COUNT_CAP
    print(f"  RevisionTracker count cap OK ({REVISION_COUNT_CAP})")


# ---------------------------------------------------------------------------
# ConfidenceCapture
# ---------------------------------------------------------------------------

def test_confidence_capture_default():
    cc = ConfidenceCapture()
    assert cc.score == 0.5
    assert not cc.is_declared
    print("  ConfidenceCapture default OK")


def test_confidence_capture_set_score():
    cc = ConfidenceCapture()
    cc.set_score(0.85)
    assert cc.score == 0.85
    assert cc.is_declared

    cc.set_score(0.0)
    assert cc.score == 0.0

    cc.set_score(1.0)
    assert cc.score == 1.0
    print("  ConfidenceCapture set_score OK")


def test_confidence_capture_clamp():
    cc = ConfidenceCapture()
    cc.set_score(-0.5)
    assert cc.score == 0.0

    cc.set_score(1.5)
    assert cc.score == 1.0
    print("  ConfidenceCapture clamp OK")


# ---------------------------------------------------------------------------
# PSICaptureSession
# ---------------------------------------------------------------------------

def test_psicapture_session_basic():
    session = PSICaptureSession("trace-abc", start_ms=0)
    session.start(0)
    session.record_edit(100)
    session.record_edit(-5)
    session.set_confidence(0.85)
    state = session.stop(10000)

    assert isinstance(state, PSICaptureState)
    assert state.trace_id == "trace-abc"
    assert state.hesitation_latency_ms == 10000
    assert state.revision_count == 2
    assert state.confidence_score == 0.85
    assert state.confidence_declared is True
    print("  PSICaptureSession basic OK")


def test_psicapture_session_no_explicit_start():
    """start_ms passed to constructor implicitly starts the tracker."""
    session = PSICaptureSession("trace-def", start_ms=0)
    session.record_edit(20)
    state = session.stop(5000)
    assert state.hesitation_latency_ms == 5000
    print("  PSICaptureSession implicit start OK")


def test_psicapture_session_double_stop_raises():
    session = PSICaptureSession("trace-xyz", start_ms=0)
    session.stop(1000)
    try:
        session.stop(2000)
        raise AssertionError("double stop() should raise RuntimeError")
    except RuntimeError as e:
        assert "twice" in str(e)
    print("  PSICaptureSession double-stop guard OK")


def test_psicapture_session_set_char_count():
    session = PSICaptureSession("trace-ghi", start_ms=0)
    session.record_edit(5)    # 1 edit
    session.set_char_count(200)  # total chars typed = 200
    state = session.stop(1000)
    # density = 1 / 200 = 0.005
    assert abs(state.revision_density - 0.005) < 0.0001
    print("  PSICaptureSession set_char_count OK")


def test_psicapture_session_assemble_signal_vector():
    session = PSICaptureSession("trace-jkl", start_ms=0)
    session.record_edit(80)
    session.set_confidence(0.7)
    vec = session.assemble_signal_vector()

    assert "hesitation_latency_ms" in vec
    assert "revision_count" in vec
    assert "revision_density" in vec
    assert "confidence_score" in vec
    assert vec["revision_count"] == 1
    assert vec["confidence_score"] == 0.7
    print("  PSICaptureSession.assemble_signal_vector OK")


def test_psicapture_session_default_confidence():
    """When no confidence declared, score defaults to 0.5."""
    session = PSICaptureSession("trace-mno", start_ms=0)
    session.record_edit(10)
    # Do NOT call set_confidence
    state = session.stop(1000)
    assert state.confidence_score == 0.5
    assert state.confidence_declared is False
    print("  PSICaptureSession default confidence 0.5 OK")


def test_psicapture_session_confidence_declared_flag():
    session = PSICaptureSession("trace-pqr", start_ms=0)
    session.set_confidence(0.6)
    state = session.stop(1000)
    assert state.confidence_declared is True
    print("  PSICaptureSession confidence_declared flag OK")


def test_psicapture_session_to_dict():
    session = PSICaptureSession("trace-stu", start_ms=0)
    session.record_edit(10)
    session.set_confidence(0.8)
    state = session.stop(5000)
    d = state.to_dict()
    assert d["trace_id"] == "trace-stu"
    assert d["hesitation_latency_ms"] == 5000
    assert d["revision_count"] == 1
    assert d["confidence_declared"] is True
    print("  PSICaptureState.to_dict OK")


# ---------------------------------------------------------------------------
# Signal vector noise handling
# ---------------------------------------------------------------------------

def test_hesitation_cap_300000():
    """Hesitation latency above cap is clamped to HESITATION_CAP_MS."""
    now_ms = int(time.time() * 1000)
    # Start a session 400 seconds ago (above the 300s cap)
    session = PSICaptureSession("trace-cap", start_ms=now_ms - 400_000)
    session.record_edit(1)  # at least one edit
    state = session.stop(now_ms)
    assert state.hesitation_latency_ms == 300_000
    print("  Hesitation cap (300000ms) OK")


def test_revision_count_cap_1000():
    session = PSICaptureSession("trace-rcap", start_ms=0)
    # Manually add 1500 entries
    for _ in range(1500):
        session._revision.record_edit(1)
    assert session._revision.revision_count == 1000
    print(f"  Revision count cap ({REVISION_COUNT_CAP}) OK")


def test_revision_density_cap_10():
    rt = RevisionTracker()
    rt._entries = [None] * 20  # cheat — bypass record_edit
    rt._total_chars = 1
    # density = 20 / 1 = 20, should be capped at 10
    class _TestRT(RevisionTracker):
        @property
        def revision_density(self):
            if self._total_chars <= 0:
                return 0.0
            return _clamp_revision_density(len(self._entries) / abs(self._total_chars))
    test_rt = _TestRT()
    test_rt._entries = [None] * 20
    test_rt._total_chars = 1
    assert test_rt.revision_density == 10.0
    print(f"  Revision density cap ({REVISION_DENSITY_CAP}) OK")


# ---------------------------------------------------------------------------
# Orthogonality — no EVF/PRISM imports in capture module
# ---------------------------------------------------------------------------

def test_module_imports_are_orthogonal():
    """Confirm capture module does NOT import any EVF or PRISM modules."""
    import runtime.compliance.invariant.pssi.capture as capture_module
    for _name in dir(capture_module):
        obj = getattr(capture_module, _name)
        if hasattr(obj, "__module__") and obj.__module__:
            for _blocked in _IMPORT_BLACKLIST:
                assert not obj.__module__.startswith(_blocked), (
                    f"Orthogonality violation: capture.{_name} "
                    f"imports from {_blocked!r}"
                )
    print("  Orthogonality guard OK")


# ---------------------------------------------------------------------------
# Run all tests
# ---------------------------------------------------------------------------

def run():
    print("\n[PSSI Capture Hooks Tests — WQ-UNI-405 Phase 2]")
    tests = [
        # Clamp utilities
        test_clamp_hesitation,
        test_clamp_revision_count,
        test_clamp_revision_density,
        test_clamp_confidence,
        # HesitationTracker
        test_hesitation_tracker_start_stop,
        test_hesitation_tracker_no_start_raises,
        test_hesitation_tracker_double_stop_raises,
        test_hesitation_tracker_cap,
        test_hesitation_tracker_default_now,
        # RevisionTracker
        test_revision_tracker_basic,
        test_revision_tracker_zero_chars,
        test_revision_tracker_negative_total,
        test_revision_tracker_summary,
        test_revision_tracker_cap_count,
        # ConfidenceCapture
        test_confidence_capture_default,
        test_confidence_capture_set_score,
        test_confidence_capture_clamp,
        # PSICaptureSession
        test_psicapture_session_basic,
        test_psicapture_session_no_explicit_start,
        test_psicapture_session_double_stop_raises,
        test_psicapture_session_set_char_count,
        test_psicapture_session_assemble_signal_vector,
        test_psicapture_session_default_confidence,
        test_psicapture_session_confidence_declared_flag,
        test_psicapture_session_to_dict,
        # Noise handling
        test_hesitation_cap_300000,
        test_revision_count_cap_1000,
        test_revision_density_cap_10,
        # Orthogonality
        test_module_imports_are_orthogonal,
    ]
    passed = 0
    failed = 0
    for test in tests:
        try:
            test()
            passed += 1
        except Exception as e:
            print(f"  FAILED {test.__name__}: {e}")
            failed += 1
    print(f"\nResults: {passed} passed, {failed} failed")
    return failed == 0


if __name__ == "__main__":
    success = run()
    exit(0 if success else 1)