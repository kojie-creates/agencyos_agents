"""Smoke test for the SC-10 self-benchmark. Asserts the deterministic invariants
(consistency + evidence-gen = 100%) on the smallest tier. Throughput/latency are
machine-dependent and intentionally not asserted. Skips if the (gitignored) scale
CSVs have not been generated.
"""
import pytest

from tools.pilot_proof import scale_benchmark as SB


def test_tier1_consistency_and_evidence_invariants():
    csv_path = SB._SCALE_DIR / "pilot_10k.csv"
    if not csv_path.exists():
        pytest.skip("scale tiers not generated (run methodology_dataset to create them)")
    r = SB.bench_tier("Tier 1", "pilot_10k", latency_sample=2000)
    assert r.rows == 10_000
    assert r.consistency_pct == 100.0
    assert r.evidence_rate_pct == 100.0
    assert r.throughput_per_s > 0
