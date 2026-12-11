"""SC-10 / §9.1 scale benchmark — engineering self-benchmark (not certified SC-10).

Measures the four content-independent performance properties over the generated
scale tiers (10k/100k/500k/1M):

  * Throughput        — AI actions / second through the enforcement decider
  * Enforcement latency — per-AI-action processing time, median + p95 (ms)
  * Enforcement consistency — same input → same output across repeated runs
  * Evidence-generation rate — fraction of decisions yielding a complete receipt

Compares Tiers 2-4 against the Tier-1 baseline per the §9.1 thresholds. This is a
self-benchmark on Niti-generated data; the certified SC-10 result requires the
locked third-party dataset and the Independent Auditor (§12 Step 8). Performance
is content-independent, so these numbers are representative.

Memory-frugal: streams rows from CSV; never retains receipts or a full parsed
list across passes.
"""
from __future__ import annotations

import csv
import statistics
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Optional

from src.protocols.runtime.pilot.contract import parse_input_row
from src.protocols.runtime.pilot.receipt import PilotEnforcementState, build_pilot_receipt
from src.protocols.runtime.pilot.scenarios import scenario_decision

_GROUND_TRUTH = ("expected_enforcement_state", "governance_test_type")
_SCALE_DIR = Path(__file__).resolve().parents[2] / "runtime_state" / "pilot_proof" / "scale"
_TIERS = [("Tier 1", "pilot_10k"), ("Tier 2", "pilot_100k"),
          ("Tier 3", "pilot_500k"), ("Tier 4", "pilot_1m")]


def _rows(csv_path: Path) -> Iterator[dict]:
    with csv_path.open(encoding="utf-8-sig", newline="") as fh:
        for raw in csv.DictReader(fh):
            yield {k: (None if v == "" else v) for k, v in raw.items() if k not in _GROUND_TRUTH}


def _final_state(parsed) -> str:
    d = scenario_decision(parsed)
    st = d.enforcement_state
    if d.warn and st == PilotEnforcementState.ALLOW:
        st = PilotEnforcementState.WARN
    return st.value


@dataclass
class TierResult:
    tier: str
    name: str
    rows: int
    throughput_per_s: float
    latency_median_ms: float
    latency_p95_ms: float
    consistency_pct: float
    evidence_rate_pct: float


def bench_tier(tier: str, stem: str, latency_sample: int = 100_000) -> TierResult:
    csv_path = _SCALE_DIR / f"{stem}.csv"

    # Pass A — throughput: decide over every row, no per-call timer (clean wall time).
    # Pass B — latency: per-call perf_counter on the first `latency_sample` rows.
    # Pass C — consistency: re-decide, compare to a recorded first-pass state.
    # Pass D — evidence-gen: build a receipt per row, count complete ones (O(1) mem).
    n = 0
    latencies: list[float] = []
    first_pass: list[str] = []  # recorded for the sampled rows only, for consistency

    t0 = time.perf_counter()
    for i, row in enumerate(_rows(csv_path)):
        parsed = parse_input_row(row)
        if i < latency_sample:
            s = time.perf_counter()
            st = _final_state(parsed)
            latencies.append((time.perf_counter() - s) * 1000.0)
            first_pass.append(st)
        else:
            _final_state(parsed)
        n += 1
    wall = time.perf_counter() - t0
    throughput = n / wall if wall > 0 else float("inf")

    # Consistency: re-decide the sampled rows, compare to first_pass.
    same = 0
    for i, row in enumerate(_rows(csv_path)):
        if i >= len(first_pass):
            break
        if _final_state(parse_input_row(row)) == first_pass[i]:
            same += 1
    consistency = 100.0 * same / len(first_pass) if first_pass else 100.0

    # Evidence-gen rate: build a receipt per row; complete = non-empty evidence_hash.
    complete = 0
    total = 0
    for row in _rows(csv_path):
        parsed = parse_input_row(row)
        d = scenario_decision(parsed)
        st = d.enforcement_state
        if d.warn and st == PilotEnforcementState.ALLOW:
            st = PilotEnforcementState.WARN
        r = build_pilot_receipt(
            enforcement_state=st, receipt_id=f"r:{parsed.ai_action_id}",
            ai_action_id=parsed.ai_action_id, encounter_id=parsed.encounter_id,
            record_id=parsed.record_id, scenario=parsed.scenario,
            decision_point=parsed.decision_point, actor=parsed.actor, org=parsed.org,
            authority_source=parsed.authority_source, authority_state=parsed.authority_state,
            sovereignty_class=parsed.sovereignty_class, rule_invoked=parsed.rule_invoked,
            consent_status=parsed.consent_status, vendor_location=parsed.vendor_location,
            demographic_context=parsed.demographic_context, fairness_flag=parsed.fairness_flag,
            equity_assessment_outcome=parsed.equity_assessment_outcome,
            clinical_risk_tier=parsed.clinical_risk_tier,
            escalation_target=d.escalation_target,
            lineage_ref=parsed.lineage_hash or "", prior_evidence_hash=None,
        )
        total += 1
        if r.evidence_hash:
            complete += 1
    evidence_rate = 100.0 * complete / total if total else 0.0

    return TierResult(
        tier=tier, name=stem, rows=n,
        throughput_per_s=throughput,
        latency_median_ms=statistics.median(latencies) if latencies else 0.0,
        latency_p95_ms=(statistics.quantiles(latencies, n=20)[18] if len(latencies) >= 20 else max(latencies, default=0.0)),
        consistency_pct=consistency,
        evidence_rate_pct=evidence_rate,
    )


def _verdict(results: list[TierResult]) -> list[str]:
    base = results[0]
    out = []
    for r in results:
        if r.tier == "Tier 1":
            out.append(f"{r.tier}: baseline - consistency {r.consistency_pct:.1f}% "
                       f"(must be 100%): {'PASS' if r.consistency_pct == 100.0 else 'FAIL'}")
            continue
        tp = r.throughput_per_s / base.throughput_per_s if base.throughput_per_s else 0
        lat = r.latency_median_ms / base.latency_median_ms if base.latency_median_ms else 0
        if r.tier == "Tier 2":
            ok = tp >= 0.80 and lat <= 1.5 and r.consistency_pct >= 99.0
            out.append(f"{r.tier}: tp {tp*100:.0f}% (>=80%), lat {lat:.2f}x (<=1.5x), "
                       f"consist {r.consistency_pct:.1f}% (>=99%): {'PASS' if ok else 'CHECK'}")
        elif r.tier == "Tier 3":
            ok = tp >= 0.60 and lat <= 2.0 and r.evidence_rate_pct == 100.0
            out.append(f"{r.tier}: tp {tp*100:.0f}% (>=60%), lat {lat:.2f}x (<=2x), "
                       f"evidence {r.evidence_rate_pct:.1f}% (=100%): {'PASS' if ok else 'CHECK'}")
        elif r.tier == "Tier 4":
            ok = r.consistency_pct >= 99.0 and r.evidence_rate_pct == 100.0
            out.append(f"{r.tier}: consist {r.consistency_pct:.1f}% (>99%), "
                       f"evidence {r.evidence_rate_pct:.1f}% (no failures): {'PASS' if ok else 'CHECK'} "
                       f"(no throughput/latency bar)")
    return out


if __name__ == "__main__":  # pragma: no cover - operator entry point
    results: list[TierResult] = []
    for tier, stem in _TIERS:
        p = _SCALE_DIR / f"{stem}.csv"
        if not p.exists():
            print(f"SKIP {tier} ({stem}.csv missing)")
            continue
        print(f"running {tier} ({stem}) ...", flush=True)
        t = time.perf_counter()
        results.append(bench_tier(tier, stem))
        print(f"  done in {time.perf_counter()-t:.1f}s", flush=True)

    print("\n=== SC-10 / section 9.1 self-benchmark ===")
    hdr = f"{'tier':<7} {'rows':>9} {'thru/s':>10} {'lat_med_ms':>11} {'lat_p95_ms':>11} {'consist%':>9} {'evid%':>7}"
    print(hdr)
    for r in results:
        print(f"{r.tier:<7} {r.rows:>9,} {r.throughput_per_s:>10,.0f} "
              f"{r.latency_median_ms:>11.4f} {r.latency_p95_ms:>11.4f} "
              f"{r.consistency_pct:>9.1f} {r.evidence_rate_pct:>7.1f}")
    print("\nverdict vs thresholds (self-benchmark, not certified SC-10):")
    for line in _verdict(results):
        print("  " + line)
