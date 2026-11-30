"""Regression gate: engine and independent predictor must agree on every
in-contract combination (no engine bug / no internal rule contradiction
reachable by any valid row). See consistency_sweep for the rationale.
"""
from tools.pilot_proof import consistency_sweep as CS


def test_exhaustive_engine_predictor_agreement():
    total, mismatches = CS.sweep()
    assert total == 360_000, f"sweep coverage changed: {total}"
    assert mismatches == [], (
        f"{len(mismatches)} engine/predictor disagreement(s); first: {mismatches[:3]}"
    )
