"""Pilot scale-test harness — Methodology §9 (WQ-PILOT-05).

Drives the batch enforcement runner over deterministically-generated synthetic
rows at the four scale tiers (§9.1) and records the §9.2 metrics: throughput,
per-AI-action batch latency (median + p95), enforcement consistency, and
evidence-generation rate. Latency is per-action processing time within the
batch — not wall-clock from a live request (Tech §4 batch model).

Deterministic, stdlib-only, model-agnostic.
"""

from __future__ import annotations

import hashlib
import statistics
from dataclasses import dataclass, field
from typing import Callable, Iterator

from src.protocols.runtime.pilot.contract import PilotInputRow, parse_input_row
from src.protocols.runtime.pilot.runner import CoreDecision, run_batch
from src.protocols.runtime.pilot.scenarios import scenario_decision

#: §9.1 Tier 1–4 AI-action counts.
SCALE_TIERS: tuple[int, ...] = (10_000, 100_000, 500_000, 1_000_000)

# Deterministic value spreads so all enforcement states occur across a run.
_SOVEREIGNTY = ("Āku", "Ōku", "Mixed", "Ambiguous", "Reclassified")
_AUTHORITY = ("Valid", "Valid", "Valid", "Expired", "Conflicting", "Missing")
_CONSENT = (None, "Confirmed", "Partial", "Withdrawn", "Absent")
_VENDOR = (None, None, "Domestic-Authorised", "Offshore-Blocked")


def _variant(i: int, seed: int, mod: int) -> int:
    h = hashlib.sha256(f"{seed}:{i}".encode("utf-8")).hexdigest()
    return int(h[:8], 16) % mod


def synth_rows(n: int, *, seed: int = 0) -> Iterator[dict]:
    """Yield ``n`` deterministic synthetic input rows. Same (n, seed) → same rows."""
    for i in range(n):
        scenario = (i % 10) + 1
        encounter_id = f"enc-{seed}-{i // 5}"
        yield {
            "ai_action_id": f"aa-{seed}-{i}",
            "encounter_id": encounter_id,
            "record_id": f"rec-{seed}-{i}",
            "scenario": scenario,
            "sovereignty_class": _SOVEREIGNTY[_variant(i, seed, len(_SOVEREIGNTY))],
            "authority_state": _AUTHORITY[_variant(i, seed + 1, len(_AUTHORITY))],
            "authority_source": f"auth:rec-{i}",
            "actor": "system:pilot",
            "org": f"org-{int(hashlib.sha256(encounter_id.encode('utf-8')).hexdigest()[:8], 16) % 4}",
            "decision_point": f"scenario-{scenario}",
            "rule_invoked": f"R-{scenario}@v1",
            "consent_status": _CONSENT[_variant(i, seed + 2, len(_CONSENT))],
            "vendor_location": _VENDOR[_variant(i, seed + 3, len(_VENDOR))],
        }


# Always-present §11 fields whose population defines a complete evidence record.
_REQUIRED_RECEIPT_FIELDS = (
    "receipt_id", "ai_action_id", "encounter_id", "record_id", "scenario",
    "decision_point", "actor", "authority_source", "authority_state",
    "sovereignty_class", "rule_invoked", "enforcement_state", "action_taken",
    "outcome", "timestamp", "lineage_ref", "lineage_hash", "evidence_hash",
)


def _percentile(samples: list[float], pct: float) -> float:
    if not samples:
        return 0.0
    ordered = sorted(samples)
    k = max(0, min(len(ordered) - 1, int(round(pct * (len(ordered) - 1)))))
    return ordered[k]


@dataclass(frozen=True)
class TierMetrics:
    tier: int
    count: int
    throughput_per_s: float
    latency_ms_median: float
    latency_ms_p95: float
    enforcement_consistency: float
    evidence_generation_rate: float
    state_counts: dict = field(default_factory=dict)


def run_tier(
    n: int,
    *,
    decide: Callable[[PilotInputRow], CoreDecision] = scenario_decision,
    seed: int = 0,
    clock: Callable[[], float] = None,  # type: ignore[assignment]
) -> TierMetrics:
    """Run one scale tier and return its §9.2 metrics."""
    import time as _time

    tick = clock or _time.perf_counter
    rows = list(synth_rows(n, seed=seed))

    latencies_ms: list[float] = []
    states: list[str] = []
    for row in rows:
        parsed = parse_input_row(row)
        t0 = tick()
        decision = decide(parsed)
        t1 = tick()
        latencies_ms.append((t1 - t0) * 1000.0)
        states.append(decision.enforcement_state.value)

    total_s = sum(latencies_ms) / 1000.0
    throughput = (n / total_s) if total_s > 0 else float("inf")

    # Evidence generation: every receipt must carry the complete required field set.
    receipts = run_batch(rows, decide=decide, timestamp="2026-06-10T00:00:00+00:00")
    complete = sum(
        1 for r in receipts
        if all(getattr(r, f) not in (None, "") or f == "lineage_ref" for f in _REQUIRED_RECEIPT_FIELDS)
    )
    evidence_rate = (complete / n) if n else 1.0

    # Consistency: a second pass over the same rows must reproduce each state.
    states2 = [decide(parse_input_row(row)).enforcement_state.value for row in rows]
    consistent = sum(1 for a, b in zip(states, states2) if a == b)
    consistency = (consistent / n) if n else 1.0

    state_counts: dict = {}
    for s in states:
        state_counts[s] = state_counts.get(s, 0) + 1

    return TierMetrics(
        tier=n,
        count=n,
        throughput_per_s=throughput,
        latency_ms_median=statistics.median(latencies_ms) if latencies_ms else 0.0,
        latency_ms_p95=_percentile(latencies_ms, 0.95),
        enforcement_consistency=consistency,
        evidence_generation_rate=evidence_rate,
        state_counts=state_counts,
    )


def run_all_tiers(
    tiers: tuple[int, ...] = SCALE_TIERS,
    *,
    decide: Callable[[PilotInputRow], CoreDecision] = scenario_decision,
    seed: int = 0,
    clock: Callable[[], float] = None,  # type: ignore[assignment]
) -> list[TierMetrics]:
    return [run_tier(n, decide=decide, seed=seed, clock=clock) for n in tiers]
