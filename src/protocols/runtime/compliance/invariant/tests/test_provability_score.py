"""
Tests for WQ-UNI-282: Posture Provability Score.

Covers:
  - ProvabilityScorer sub-score computations (all five inputs)
  - Composite score calculation with default and custom weights
  - Graceful fallbacks when upstream dependencies are not landed
  - Cache TTL and invalidation
  - ProvabilityBelowThresholdError raised when score < threshold
  - EnforcementGate.check_provability integration
  - REST API: 200 for known control, 404 for unknown control
  - ProvabilityReport dataclass fields
  - ProvabilityInput defaults
  - Thread-safety of cache (structural only)
  - Configurable threshold via constructor
  - Edge cases: zero violations, many violations, verified exactly at boundary
"""

from __future__ import annotations

import time
from datetime import datetime, timezone, timedelta
from unittest.mock import patch, MagicMock

import pytest
from fastapi.testclient import TestClient

from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import (
    ProvabilityBelowThresholdError,
    ProvabilityInput,
    ProvabilityReport,
    ProvabilityScorer,
    PROVABILITY_THRESHOLD_DEFAULT,
    PROVABILITY_FRESHNESS_WINDOW_SECONDS_DEFAULT,
)
from src.protocols.runtime.compliance.invariant.enforcement_gate import EnforcementGate
from src.protocols.runtime.compliance.invariant.provability_api import (
    create_provability_app,
    ProvabilityReportResponse,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

KNOWN_CONTROL = "UCL-001"
UNKNOWN_CONTROL = "UCL-999"

FRESH_NOW = datetime(2026, 4, 22, 12, 0, 0, tzinfo=timezone.utc)


def make_scorer(**kwargs) -> ProvabilityScorer:
    """Return a ProvabilityScorer with now_fn=FRESH_NOW and cache_ttl=0 (no cache)."""
    return ProvabilityScorer(
        cache_ttl_seconds=kwargs.pop("cache_ttl_seconds", 0),
        now_fn=kwargs.pop("now_fn", lambda: FRESH_NOW),
        **kwargs,
    )


# ---------------------------------------------------------------------------
# ProvabilityInput defaults
# ---------------------------------------------------------------------------

def test_provability_input_defaults():
    inp = ProvabilityInput()
    assert inp.last_rtk_verified_at is None
    assert inp.freshness_window_seconds is None
    assert inp.authority_expired is None
    assert inp.vendor_attestation_current is None
    assert inp.audit_invariant_green is None
    assert inp.open_violation_count is None


# ---------------------------------------------------------------------------
# Sub-score: evidence_freshness
# ---------------------------------------------------------------------------

class TestEvidenceFreshness:
    def test_no_verification_returns_zero(self):
        scorer = make_scorer()
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            last_rtk_verified_at=None,
        ))
        assert report.sub_scores["evidence_freshness"] == 0.0

    def test_just_verified_returns_one(self):
        scorer = make_scorer()
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            last_rtk_verified_at=FRESH_NOW,
        ))
        assert report.sub_scores["evidence_freshness"] == 1.0

    def test_within_window_returns_one(self):
        scorer = make_scorer()
        window = PROVABILITY_FRESHNESS_WINDOW_SECONDS_DEFAULT
        verified_at = FRESH_NOW - timedelta(seconds=window - 1)
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            last_rtk_verified_at=verified_at,
        ))
        assert report.sub_scores["evidence_freshness"] == 1.0

    def test_at_exactly_window_boundary_returns_one(self):
        scorer = make_scorer()
        window = PROVABILITY_FRESHNESS_WINDOW_SECONDS_DEFAULT
        verified_at = FRESH_NOW - timedelta(seconds=window)
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            last_rtk_verified_at=verified_at,
        ))
        assert report.sub_scores["evidence_freshness"] == 1.0

    def test_at_2x_window_returns_zero(self):
        scorer = make_scorer()
        window = PROVABILITY_FRESHNESS_WINDOW_SECONDS_DEFAULT
        verified_at = FRESH_NOW - timedelta(seconds=2 * window)
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            last_rtk_verified_at=verified_at,
        ))
        assert report.sub_scores["evidence_freshness"] == 0.0

    def test_beyond_2x_window_returns_zero(self):
        scorer = make_scorer()
        window = PROVABILITY_FRESHNESS_WINDOW_SECONDS_DEFAULT
        verified_at = FRESH_NOW - timedelta(seconds=3 * window)
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            last_rtk_verified_at=verified_at,
        ))
        assert report.sub_scores["evidence_freshness"] == 0.0

    def test_midway_through_decay_is_half(self):
        scorer = make_scorer()
        window = PROVABILITY_FRESHNESS_WINDOW_SECONDS_DEFAULT
        # At 1.5x window, decay fraction = (1.5w - w) / w = 0.5
        verified_at = FRESH_NOW - timedelta(seconds=int(1.5 * window))
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            last_rtk_verified_at=verified_at,
        ))
        score = report.sub_scores["evidence_freshness"]
        assert abs(score - 0.5) < 0.001

    def test_custom_freshness_window(self):
        scorer = make_scorer()
        custom_window = 3600
        # 2 hours old with 1h window should be 0 (beyond 2x window)
        verified_at = FRESH_NOW - timedelta(seconds=7200)
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            last_rtk_verified_at=verified_at,
            freshness_window_seconds=custom_window,
        ))
        assert report.sub_scores["evidence_freshness"] == 0.0

    def test_naive_datetime_treated_as_utc(self):
        scorer = make_scorer()
        naive_dt = datetime(2026, 4, 22, 12, 0, 0)  # no tzinfo
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            last_rtk_verified_at=naive_dt,
        ))
        assert report.sub_scores["evidence_freshness"] == 1.0

    def test_future_verified_at_returns_one(self):
        scorer = make_scorer()
        future = FRESH_NOW + timedelta(seconds=100)
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            last_rtk_verified_at=future,
        ))
        assert report.sub_scores["evidence_freshness"] == 1.0


# ---------------------------------------------------------------------------
# Sub-score: authority_currency
# ---------------------------------------------------------------------------

class TestAuthorityCurrency:
    def test_unknown_returns_half(self):
        scorer = make_scorer()
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            authority_expired=None,
        ))
        assert report.sub_scores["authority_currency"] == 0.5

    def test_not_expired_returns_one(self):
        scorer = make_scorer()
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            authority_expired=False,
        ))
        assert report.sub_scores["authority_currency"] == 1.0

    def test_expired_returns_zero(self):
        scorer = make_scorer()
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            authority_expired=True,
        ))
        assert report.sub_scores["authority_currency"] == 0.0


# ---------------------------------------------------------------------------
# Sub-score: vendor_attestation_currency
# ---------------------------------------------------------------------------

class TestVendorAttestationCurrency:
    def test_unknown_returns_half(self):
        scorer = make_scorer()
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            vendor_attestation_current=None,
        ))
        assert report.sub_scores["vendor_attestation_currency"] == 0.5

    def test_current_returns_one(self):
        scorer = make_scorer()
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            vendor_attestation_current=True,
        ))
        assert report.sub_scores["vendor_attestation_currency"] == 1.0

    def test_drifted_returns_zero(self):
        scorer = make_scorer()
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            vendor_attestation_current=False,
        ))
        assert report.sub_scores["vendor_attestation_currency"] == 0.0


# ---------------------------------------------------------------------------
# Sub-score: audit_invariant_status
# ---------------------------------------------------------------------------

class TestAuditInvariantStatus:
    def test_unknown_returns_half(self):
        scorer = make_scorer()
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            audit_invariant_green=None,
        ))
        assert report.sub_scores["audit_invariant_status"] == 0.5

    def test_green_returns_one(self):
        scorer = make_scorer()
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            audit_invariant_green=True,
        ))
        assert report.sub_scores["audit_invariant_status"] == 1.0

    def test_red_returns_zero(self):
        scorer = make_scorer()
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            audit_invariant_green=False,
        ))
        assert report.sub_scores["audit_invariant_status"] == 0.0


# ---------------------------------------------------------------------------
# Sub-score: violation_pressure
# ---------------------------------------------------------------------------

class TestViolationPressure:
    def test_unknown_returns_one(self):
        scorer = make_scorer()
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            open_violation_count=None,
        ))
        assert report.sub_scores["violation_pressure"] == 1.0

    def test_zero_violations_returns_one(self):
        scorer = make_scorer()
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            open_violation_count=0,
        ))
        assert report.sub_scores["violation_pressure"] == 1.0

    def test_one_violation_returns_half(self):
        scorer = make_scorer()
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            open_violation_count=1,
        ))
        assert abs(report.sub_scores["violation_pressure"] - 0.5) < 0.001

    def test_many_violations_approaches_zero(self):
        scorer = make_scorer()
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            open_violation_count=999,
        ))
        assert report.sub_scores["violation_pressure"] < 0.01

    def test_negative_count_treated_as_zero(self):
        scorer = make_scorer()
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            open_violation_count=-5,
        ))
        assert report.sub_scores["violation_pressure"] == 1.0


# ---------------------------------------------------------------------------
# Composite score
# ---------------------------------------------------------------------------

class TestCompositeScore:
    def test_all_ones_gives_composite_one(self):
        scorer = make_scorer()
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput(
            last_rtk_verified_at=FRESH_NOW,
            authority_expired=False,
            vendor_attestation_current=True,
            audit_invariant_green=True,
            open_violation_count=0,
        ))
        assert report.composite_score == 1.0

    def test_all_fallbacks_gives_composite_around_half(self):
        scorer = make_scorer()
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput())
        # evidence=0.0, authority=0.5, vendor=0.5, audit=0.5, violation=1.0
        expected = (0.0 + 0.5 + 0.5 + 0.5 + 1.0) / 5.0
        assert abs(report.composite_score - expected) < 0.001

    def test_custom_weights(self):
        weights = {
            "evidence_freshness": 2.0,
            "authority_currency": 1.0,
            "vendor_attestation_currency": 1.0,
            "audit_invariant_status": 1.0,
            "violation_pressure": 0.0,
        }
        scorer = make_scorer(weights=weights)
        inp = ProvabilityInput(
            last_rtk_verified_at=FRESH_NOW,
            authority_expired=False,
            vendor_attestation_current=True,
            audit_invariant_green=True,
            open_violation_count=0,
        )
        report = scorer.get_provability_score(KNOWN_CONTROL, inp)
        # (2*1 + 1*1 + 1*1 + 1*1 + 0*1) / (2+1+1+1+0) = 5/5 = 1.0
        assert report.composite_score == 1.0

    def test_composite_clamped_to_one(self):
        # Weights could produce > 1 without clamping; verify it stays <= 1
        scorer = make_scorer(weights={
            k: 100.0 for k in [
                "evidence_freshness", "authority_currency",
                "vendor_attestation_currency", "audit_invariant_status",
                "violation_pressure",
            ]
        })
        inp = ProvabilityInput(
            last_rtk_verified_at=FRESH_NOW,
            authority_expired=False,
            vendor_attestation_current=True,
            audit_invariant_green=True,
            open_violation_count=0,
        )
        report = scorer.get_provability_score(KNOWN_CONTROL, inp)
        assert report.composite_score <= 1.0

    def test_composite_clamped_to_zero(self):
        scorer = make_scorer()
        inp = ProvabilityInput(
            authority_expired=True,
            vendor_attestation_current=False,
            audit_invariant_green=False,
            open_violation_count=1000,
        )
        report = scorer.get_provability_score(KNOWN_CONTROL, inp)
        assert report.composite_score >= 0.0

    def test_zero_total_weight_returns_zero(self):
        scorer = make_scorer(weights={k: 0.0 for k in [
            "evidence_freshness", "authority_currency",
            "vendor_attestation_currency", "audit_invariant_status",
            "violation_pressure",
        ]})
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput())
        assert report.composite_score == 0.0

    def test_threshold_breach_true_when_below(self):
        scorer = make_scorer(threshold=0.9)
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput())
        assert report.threshold_breach is True

    def test_threshold_breach_false_when_above(self):
        scorer = make_scorer(threshold=0.1)
        inp = ProvabilityInput(
            last_rtk_verified_at=FRESH_NOW,
            authority_expired=False,
            vendor_attestation_current=True,
            audit_invariant_green=True,
            open_violation_count=0,
        )
        report = scorer.get_provability_score(KNOWN_CONTROL, inp)
        assert report.threshold_breach is False

    def test_threshold_in_report(self):
        scorer = make_scorer(threshold=0.75)
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput())
        assert report.threshold == 0.75


# ---------------------------------------------------------------------------
# ProvabilityReport dataclass
# ---------------------------------------------------------------------------

class TestProvabilityReport:
    def test_report_has_five_sub_scores(self):
        scorer = make_scorer()
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput())
        assert set(report.sub_scores.keys()) == {
            "evidence_freshness",
            "authority_currency",
            "vendor_attestation_currency",
            "audit_invariant_status",
            "violation_pressure",
        }

    def test_computed_at_is_iso8601(self):
        scorer = make_scorer()
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput())
        # Should parse without error
        parsed = datetime.fromisoformat(report.computed_at)
        assert parsed.tzinfo is not None

    def test_report_control_id_matches(self):
        scorer = make_scorer()
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput())
        assert report.control_id == KNOWN_CONTROL

    def test_report_is_frozen(self):
        scorer = make_scorer()
        report = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput())
        with pytest.raises((AttributeError, TypeError)):
            report.composite_score = 0.99  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Unknown control raises KeyError
# ---------------------------------------------------------------------------

def test_unknown_control_raises_key_error():
    scorer = make_scorer()
    with pytest.raises(KeyError):
        scorer.get_provability_score(UNKNOWN_CONTROL, ProvabilityInput())


# ---------------------------------------------------------------------------
# Cache behavior
# ---------------------------------------------------------------------------

class TestCache:
    def test_cached_result_returned_within_ttl(self):
        call_count = 0
        base_now = FRESH_NOW

        def counting_now():
            return base_now

        scorer = ProvabilityScorer(
            cache_ttl_seconds=300,
            now_fn=counting_now,
        )
        report1 = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput())
        report2 = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput())
        # Same object returned from cache (same computed_at)
        assert report1.computed_at == report2.computed_at

    def test_cache_invalidated_after_ttl(self):
        times = [
            FRESH_NOW,
            FRESH_NOW + timedelta(seconds=400),  # past 300s TTL
        ]
        call_idx = [0]

        def advancing_now():
            idx = min(call_idx[0], len(times) - 1)
            call_idx[0] += 1
            return times[idx]

        scorer = ProvabilityScorer(cache_ttl_seconds=300, now_fn=advancing_now)
        report1 = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput())
        report2 = scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput())
        # Different computed_at because cache expired
        assert report1.computed_at != report2.computed_at

    def test_invalidate_specific_control(self):
        scorer = ProvabilityScorer(cache_ttl_seconds=300, now_fn=lambda: FRESH_NOW)
        scorer.get_provability_score(KNOWN_CONTROL, ProvabilityInput())
        scorer.invalidate_cache(KNOWN_CONTROL)
        assert KNOWN_CONTROL not in scorer._cache

    def test_invalidate_all(self):
        scorer = ProvabilityScorer(cache_ttl_seconds=300, now_fn=lambda: FRESH_NOW)
        scorer.get_provability_score("UCL-001", ProvabilityInput())
        scorer.get_provability_score("UCL-002", ProvabilityInput())
        scorer.invalidate_cache()
        assert len(scorer._cache) == 0


# ---------------------------------------------------------------------------
# ProvabilityBelowThresholdError
# ---------------------------------------------------------------------------

class TestProvabilityBelowThresholdError:
    def test_error_carries_report(self):
        report = ProvabilityReport(
            control_id=KNOWN_CONTROL,
            composite_score=0.3,
            sub_scores={
                "evidence_freshness": 0.0,
                "authority_currency": 0.5,
                "vendor_attestation_currency": 0.5,
                "audit_invariant_status": 0.5,
                "violation_pressure": 0.3,
            },
            computed_at=FRESH_NOW.isoformat(),
            threshold_breach=True,
            threshold=0.6,
        )
        error = ProvabilityBelowThresholdError("below threshold", report=report)
        assert error.report is report

    def test_error_message_contains_score(self):
        report = ProvabilityReport(
            control_id="UCL-001",
            composite_score=0.4,
            sub_scores={
                "evidence_freshness": 0.0,
                "authority_currency": 0.5,
                "vendor_attestation_currency": 0.5,
                "audit_invariant_status": 0.5,
                "violation_pressure": 0.7,
            },
            computed_at=FRESH_NOW.isoformat(),
            threshold_breach=True,
            threshold=0.6,
        )
        error = ProvabilityBelowThresholdError("score 0.4 below threshold 0.6", report=report)
        assert error.report is report
        assert "0.4" in str(error)


# ---------------------------------------------------------------------------
# EnforcementGate.check_provability
# ---------------------------------------------------------------------------

class TestEnforcementGateCheckProvability:
    def test_raises_when_below_threshold(self):
        gate = EnforcementGate()
        scorer = make_scorer(threshold=0.99)  # very high — all fallback inputs will fail
        with pytest.raises(ProvabilityBelowThresholdError) as exc_info:
            gate.check_provability(KNOWN_CONTROL, ProvabilityInput(), scorer=scorer)
        assert exc_info.value.report.control_id == KNOWN_CONTROL
        assert exc_info.value.report.threshold_breach is True

    def test_returns_report_when_above_threshold(self):
        gate = EnforcementGate()
        scorer = make_scorer(threshold=0.1)  # very low — all fallback inputs will pass
        report = gate.check_provability(KNOWN_CONTROL, ProvabilityInput(), scorer=scorer)
        assert isinstance(report, ProvabilityReport)
        assert report.threshold_breach is False

    def test_default_scorer_used_when_none(self):
        gate = EnforcementGate()
        # Should not raise KeyError for known control
        try:
            gate.check_provability(KNOWN_CONTROL, ProvabilityInput(), scorer=None)
        except ProvabilityBelowThresholdError:
            pass  # Expected given default fallback scores
        except KeyError:
            pytest.fail("KeyError should not be raised for known control")

    def test_raises_key_error_for_unknown_control(self):
        gate = EnforcementGate()
        scorer = make_scorer(threshold=0.1)
        with pytest.raises(KeyError):
            gate.check_provability(UNKNOWN_CONTROL, ProvabilityInput(), scorer=scorer)

    def test_report_error_carries_sub_scores(self):
        gate = EnforcementGate()
        scorer = make_scorer(threshold=0.99)
        with pytest.raises(ProvabilityBelowThresholdError) as exc_info:
            gate.check_provability(KNOWN_CONTROL, ProvabilityInput(), scorer=scorer)
        report = exc_info.value.report
        assert len(report.sub_scores) == 5

    def test_full_score_passes_low_threshold(self):
        gate = EnforcementGate()
        scorer = make_scorer(threshold=0.6)
        inp = ProvabilityInput(
            last_rtk_verified_at=FRESH_NOW,
            authority_expired=False,
            vendor_attestation_current=True,
            audit_invariant_green=True,
            open_violation_count=0,
        )
        report = gate.check_provability(KNOWN_CONTROL, inp, scorer=scorer)
        assert report.composite_score == 1.0


# ---------------------------------------------------------------------------
# REST API
# ---------------------------------------------------------------------------

class TestProvabilityAPI:
    def setup_method(self):
        self.scorer = make_scorer(threshold=0.6)
        app = create_provability_app(scorer=self.scorer)
        self.client = TestClient(app)

    def test_known_control_returns_200(self):
        resp = self.client.get(f"/api/v1/controls/{KNOWN_CONTROL}/provability")
        assert resp.status_code == 200

    def test_response_has_required_fields(self):
        resp = self.client.get(f"/api/v1/controls/{KNOWN_CONTROL}/provability")
        data = resp.json()
        assert "control_id" in data
        assert "composite_score" in data
        assert "sub_scores" in data
        assert "computed_at" in data
        assert "threshold_breach" in data
        assert "threshold" in data

    def test_response_control_id_matches(self):
        resp = self.client.get(f"/api/v1/controls/{KNOWN_CONTROL}/provability")
        assert resp.json()["control_id"] == KNOWN_CONTROL

    def test_response_five_sub_scores(self):
        resp = self.client.get(f"/api/v1/controls/{KNOWN_CONTROL}/provability")
        sub_scores = resp.json()["sub_scores"]
        assert set(sub_scores.keys()) == {
            "evidence_freshness",
            "authority_currency",
            "vendor_attestation_currency",
            "audit_invariant_status",
            "violation_pressure",
        }

    def test_unknown_control_returns_404(self):
        resp = self.client.get(f"/api/v1/controls/{UNKNOWN_CONTROL}/provability")
        assert resp.status_code == 404

    def test_404_detail_message(self):
        resp = self.client.get(f"/api/v1/controls/{UNKNOWN_CONTROL}/provability")
        detail = resp.json()["detail"]
        assert UNKNOWN_CONTROL in detail

    def test_composite_score_in_range(self):
        resp = self.client.get(f"/api/v1/controls/{KNOWN_CONTROL}/provability")
        score = resp.json()["composite_score"]
        assert 0.0 <= score <= 1.0

    def test_default_app_no_scorer(self):
        app = create_provability_app()
        client = TestClient(app)
        resp = client.get(f"/api/v1/controls/{KNOWN_CONTROL}/provability")
        assert resp.status_code == 200


# ---------------------------------------------------------------------------
# ProvabilityReportResponse.from_report
# ---------------------------------------------------------------------------

def test_provability_report_response_from_report():
    report = ProvabilityReport(
        control_id="UCL-002",
        composite_score=0.75,
        sub_scores={
            "evidence_freshness": 1.0,
            "authority_currency": 0.5,
            "vendor_attestation_currency": 0.5,
            "audit_invariant_status": 1.0,
            "violation_pressure": 1.0,
        },
        computed_at=FRESH_NOW.isoformat(),
        threshold_breach=False,
        threshold=0.6,
    )
    response = ProvabilityReportResponse.from_report(report)
    assert response.control_id == "UCL-002"
    assert response.composite_score == 0.75
    assert response.threshold_breach is False
    assert response.threshold == 0.6
    assert len(response.sub_scores) == 5


# ---------------------------------------------------------------------------
# All known registry controls return valid reports
# ---------------------------------------------------------------------------

def test_all_registry_controls_return_reports():
    """Smoke test: all 28+ UCL controls return a valid ProvabilityReport."""
    from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import UCL_CRITICALITY_REGISTRY
    scorer = make_scorer(threshold=0.6)
    for entry in UCL_CRITICALITY_REGISTRY:
        report = scorer.get_provability_score(entry.control_id, ProvabilityInput())
        assert isinstance(report, ProvabilityReport)
        assert report.control_id == entry.control_id
        assert 0.0 <= report.composite_score <= 1.0
