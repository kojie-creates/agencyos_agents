"""
WQ-155 — Freshness Policy Tuning & Audit

Validates:
  - Freshness outcome logging by source class
  - Replay of decision packets under different TTL values detects outcome changes
  - Spike detection for stale/indeterminate outcomes
  - No global TTL — per-source-class TTL is required
  - Edge cases: TTL=0, TTL=max, boundary conditions

Uses only frozen packets and FreshnessToken — no ambient state reads.
"""

from __future__ import annotations

from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional

import pytest

from .decision_packet import (
    AdmissibilityDecisionPacket,
    AdmissibilityDecision,
    CriterionResult,
    FreshnessOutcome,
    FreshnessToken,
    criterion_freshness,
    evaluate_packet,
    replay_decision,
    compute_packet_hash,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S+00:00")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso() -> str:
    return _iso(_now())


def _past_iso(seconds: int) -> str:
    return _iso(_now() - timedelta(seconds=seconds))


def _make_token(
    ttl: int = 300,
    skew: int = 0,
    evaluated_at: Optional[str] = None,
) -> FreshnessToken:
    return FreshnessToken(
        evaluated_at=evaluated_at or _now_iso(),
        time_source="system_utc",
        ttl_seconds=ttl,
        skew_tolerance_seconds=skew,
    )


def _make_candidate(
    *,
    produced_at_offset: int = 60,
    source_class: str = "constructable-authoritative",
) -> dict:
    """Minimal valid candidate with a freshness_marker produced_at_offset seconds ago."""
    return {
        "candidate_id": "cand-001",
        "candidate_admissibility": {
            "provenance": {
                "source_id": "src-001",
                "authority_class": source_class,
                "produced_at": _past_iso(produced_at_offset),
                "context_state_at": "snap-001",
                "provenance_chain": [{"node_id": "n1"}],
            },
            "authority_context": {"scope": "test"},
            "source_artifacts": [
                {"artifact_id": "art-001", "artifact_type": "handoff_packet"}
            ],
            "freshness_marker": {"produced_at": _past_iso(produced_at_offset)},
            "admissibility_class": "constructable-authoritative",
        },
    }


def _make_packet(
    *,
    candidate: Optional[dict] = None,
    token: Optional[FreshnessToken] = None,
    packet_id: str = "pkt-155",
) -> AdmissibilityDecisionPacket:
    if candidate is None:
        candidate = _make_candidate()
    if token is None:
        token = _make_token()
    return AdmissibilityDecisionPacket(
        candidate_snapshot=candidate,
        authority_snapshot={"authority_class": "constructable-authoritative"},
        context_snapshot_ref={"snapshot_id": "snap-001", "snapshot_hash": "abc123"},
        freshness_token=token,
        evidence_bundle={},
        packet_id=packet_id,
    )


# ---------------------------------------------------------------------------
# Per-source-class TTL policy
# ---------------------------------------------------------------------------

# Source-class-specific TTL values — a global TTL is forbidden.
# Each source class must declare its own TTL to prevent denial storms
# (TTL too short) or stale leakage (TTL too long).
SOURCE_CLASS_TTL: Dict[str, int] = {
    "constructable-authoritative": 300,
    "context": 600,
    "derived": 120,
}

DEFAULT_SKEW = 5


def ttl_for_source_class(source_class: str) -> int:
    """Return TTL for a source class. Raises if not registered (no fallback)."""
    if source_class not in SOURCE_CLASS_TTL:
        raise ValueError(
            f"No TTL registered for source_class={source_class!r} — global TTL forbidden"
        )
    return SOURCE_CLASS_TTL[source_class]


# ---------------------------------------------------------------------------
# Freshness outcome logger (pure, returns structured log entries)
# ---------------------------------------------------------------------------


def log_freshness_outcome(
    packet: AdmissibilityDecisionPacket,
    freshness_result: CriterionResult,
) -> dict:
    """
    Produce a structured log entry capturing freshness outcome by source class.

    Returns a dict suitable for appending to an audit log.
    """
    admissibility = (packet.candidate_snapshot or {}).get(
        "candidate_admissibility"
    ) or {}
    provenance = admissibility.get("provenance") or {}
    source_class = provenance.get("authority_class", "unknown")

    token = packet.freshness_token
    marker = admissibility.get("freshness_marker")
    produced_at = None
    if isinstance(marker, dict):
        produced_at = marker.get("produced_at")
    elif isinstance(marker, str):
        produced_at = marker

    return {
        "packet_id": packet.packet_id,
        "source_class": source_class,
        "freshness_result": freshness_result.value,
        "ttl_seconds": token.ttl_seconds if token else None,
        "skew_tolerance_seconds": token.skew_tolerance_seconds if token else None,
        "evaluated_at": token.evaluated_at if token else None,
        "produced_at": produced_at,
    }


# ---------------------------------------------------------------------------
# Replay under alternative TTL
# ---------------------------------------------------------------------------


def replay_with_ttl(
    packet: AdmissibilityDecisionPacket,
    new_ttl: int,
    new_skew: int = 0,
) -> tuple[CriterionResult, CriterionResult]:
    """
    Replay the freshness criterion under a new TTL value.

    Returns (original_result, new_result) so the caller can detect divergence.
    """
    original_result = criterion_freshness(packet)

    new_token = FreshnessToken(
        evaluated_at=packet.freshness_token.evaluated_at,
        time_source=packet.freshness_token.time_source,
        ttl_seconds=new_ttl,
        skew_tolerance_seconds=new_skew,
    )
    # Build a new packet with the replacement token
    new_packet = AdmissibilityDecisionPacket(
        candidate_snapshot=packet.candidate_snapshot,
        authority_snapshot=packet.authority_snapshot,
        context_snapshot_ref=packet.context_snapshot_ref,
        freshness_token=new_token,
        evidence_bundle=packet.evidence_bundle,
        packet_id=packet.packet_id,
    )
    new_result = criterion_freshness(new_packet)
    return original_result, new_result


# ---------------------------------------------------------------------------
# Spike detection
# ---------------------------------------------------------------------------


def detect_outcome_spikes(
    outcomes: List[dict],
    *,
    stale_threshold: float = 0.3,
    indeterminate_threshold: float = 0.1,
) -> dict:
    """
    Detect spikes in stale or indeterminate outcomes from a batch of log entries.

    Args:
        outcomes: list of log_freshness_outcome dicts.
        stale_threshold: fraction above which stale count is a spike.
        indeterminate_threshold: fraction above which indeterminate count is a spike.

    Returns dict with spike flags and rates per source class.
    """
    if not outcomes:
        return {"spike_detected": False, "by_source_class": {}}

    by_class: Dict[str, Dict[str, int]] = {}
    for entry in outcomes:
        sc = entry.get("source_class", "unknown")
        if sc not in by_class:
            by_class[sc] = {"total": 0, "stale": 0, "indeterminate": 0, "fresh": 0}
        by_class[sc]["total"] += 1
        result = entry.get("freshness_result", "")
        if result == "fail":
            by_class[sc]["stale"] += 1
        elif result == "indeterminate":
            by_class[sc]["indeterminate"] += 1
        elif result == "pass":
            by_class[sc]["fresh"] += 1

    spike_detected = False
    class_report: Dict[str, dict] = {}
    for sc, counts in by_class.items():
        total = counts["total"]
        stale_rate = counts["stale"] / total if total else 0
        indet_rate = counts["indeterminate"] / total if total else 0
        stale_spike = stale_rate > stale_threshold
        indet_spike = indet_rate > indeterminate_threshold
        if stale_spike or indet_spike:
            spike_detected = True
        class_report[sc] = {
            "total": total,
            "stale_count": counts["stale"],
            "stale_rate": stale_rate,
            "stale_spike": stale_spike,
            "indeterminate_count": counts["indeterminate"],
            "indeterminate_rate": indet_rate,
            "indeterminate_spike": indet_spike,
        }

    return {"spike_detected": spike_detected, "by_source_class": class_report}


# ===========================================================================
# Tests
# ===========================================================================


class TestFreshnessOutcomeLogging:
    """WQ-155: freshness outcomes must be logged by source class."""

    def test_log_entry_captures_source_class(self):
        packet = _make_packet()
        result = criterion_freshness(packet)
        entry = log_freshness_outcome(packet, result)
        assert entry["source_class"] == "constructable-authoritative"
        assert entry["freshness_result"] == "pass"
        assert entry["packet_id"] == "pkt-155"

    def test_log_entry_for_stale_packet(self):
        c = _make_candidate(produced_at_offset=600)
        token = _make_token(ttl=300)
        packet = _make_packet(candidate=c, token=token)
        result = criterion_freshness(packet)
        entry = log_freshness_outcome(packet, result)
        assert entry["freshness_result"] == "fail"
        assert entry["ttl_seconds"] == 300

    def test_log_entry_for_indeterminate(self):
        c = _make_candidate()
        c["candidate_admissibility"]["freshness_marker"] = {"other": "field"}
        token = _make_token()
        packet = _make_packet(candidate=c, token=token)
        result = criterion_freshness(packet)
        entry = log_freshness_outcome(packet, result)
        assert entry["freshness_result"] == "indeterminate"

    def test_log_entries_across_source_classes(self):
        entries = []
        for sc in ["constructable-authoritative", "context", "derived"]:
            c = _make_candidate(source_class=sc)
            token = _make_token(ttl=ttl_for_source_class(sc))
            packet = _make_packet(candidate=c, token=token)
            result = criterion_freshness(packet)
            entries.append(log_freshness_outcome(packet, result))

        source_classes = {e["source_class"] for e in entries}
        assert source_classes == {"constructable-authoritative", "context", "derived"}


class TestReplayUnderDifferentTTL:
    """WQ-155: replay historical packets under new TTL values."""

    def test_replay_same_ttl_same_result(self):
        packet = _make_packet(
            candidate=_make_candidate(produced_at_offset=60),
            token=_make_token(ttl=300),
        )
        orig, new = replay_with_ttl(packet, new_ttl=300)
        assert orig == new

    def test_replay_shorter_ttl_causes_stale(self):
        """Reducing TTL below the candidate age must flip pass -> fail."""
        packet = _make_packet(
            candidate=_make_candidate(produced_at_offset=100),
            token=_make_token(ttl=300),
        )
        orig, new = replay_with_ttl(packet, new_ttl=50)
        assert orig == CriterionResult.pass_
        assert new == CriterionResult.fail

    def test_replay_longer_ttl_causes_fresh(self):
        """Increasing TTL above candidate age must flip fail -> pass."""
        packet = _make_packet(
            candidate=_make_candidate(produced_at_offset=400),
            token=_make_token(ttl=300),
        )
        orig, new = replay_with_ttl(packet, new_ttl=600)
        assert orig == CriterionResult.fail
        assert new == CriterionResult.pass_

    def test_replay_detects_divergence_via_full_evaluate(self):
        """Full evaluate_packet replay must detect freshness-driven decision change."""
        c = _make_candidate(produced_at_offset=400)
        token_short = _make_token(ttl=300)
        packet_short = _make_packet(candidate=c, token=token_short, packet_id="pkt-div")
        result_short = evaluate_packet(packet_short)
        assert result_short.decision == AdmissibilityDecision.denied
        assert "freshness" in result_short.failing_criteria

        token_long = _make_token(ttl=600)
        packet_long = _make_packet(candidate=c, token=token_long, packet_id="pkt-div-2")
        result_long = evaluate_packet(packet_long)
        assert result_long.decision == AdmissibilityDecision.admitted

    def test_replay_with_skew_tolerance_boundary(self):
        """Skew tolerance can push a borderline-stale packet to fresh."""
        c = _make_candidate(produced_at_offset=310)
        token = _make_token(ttl=300, skew=0)
        packet = _make_packet(candidate=c, token=token)
        orig, new = replay_with_ttl(packet, new_ttl=300, new_skew=20)
        assert orig == CriterionResult.fail
        assert new == CriterionResult.pass_


class TestSpikeDetection:
    """WQ-155: detect spikes in stale/indeterminate outcomes."""

    def _make_entries(
        self, pass_: int, fail: int, indet: int, sc: str = "context"
    ) -> list:
        entries = []
        for _ in range(pass_):
            entries.append({"source_class": sc, "freshness_result": "pass"})
        for _ in range(fail):
            entries.append({"source_class": sc, "freshness_result": "fail"})
        for _ in range(indet):
            entries.append({"source_class": sc, "freshness_result": "indeterminate"})
        return entries

    def test_no_spike_when_all_fresh(self):
        entries = self._make_entries(10, 0, 0)
        report = detect_outcome_spikes(entries)
        assert report["spike_detected"] is False

    def test_stale_spike_detected(self):
        # 4 stale out of 10 -> 40% > 30% threshold
        entries = self._make_entries(6, 4, 0)
        report = detect_outcome_spikes(entries)
        assert report["spike_detected"] is True
        assert report["by_source_class"]["context"]["stale_spike"] is True

    def test_indeterminate_spike_detected(self):
        # 2 indeterminate out of 10 -> 20% > 10% threshold
        entries = self._make_entries(8, 0, 2)
        report = detect_outcome_spikes(entries)
        assert report["spike_detected"] is True
        assert report["by_source_class"]["context"]["indeterminate_spike"] is True

    def test_no_spike_below_threshold(self):
        # 2 stale out of 10 -> 20% < 30%; 0 indet
        entries = self._make_entries(8, 2, 0)
        report = detect_outcome_spikes(entries)
        assert report["spike_detected"] is False

    def test_empty_outcomes(self):
        report = detect_outcome_spikes([])
        assert report["spike_detected"] is False

    def test_spike_per_source_class(self):
        """Spike detection must be per source class, not global."""
        entries = self._make_entries(10, 0, 0, sc="context") + self._make_entries(
            2, 8, 0, sc="derived"
        )  # 80% stale
        report = detect_outcome_spikes(entries)
        assert report["spike_detected"] is True
        assert report["by_source_class"]["context"]["stale_spike"] is False
        assert report["by_source_class"]["derived"]["stale_spike"] is True

    def test_custom_thresholds(self):
        entries = self._make_entries(9, 1, 0)  # 10% stale
        report = detect_outcome_spikes(entries, stale_threshold=0.05)
        assert report["spike_detected"] is True


class TestNoGlobalTTL:
    """WQ-155: per-source-class TTL is required — no single global TTL."""

    def test_different_source_classes_get_different_ttls(self):
        ttls = {sc: ttl_for_source_class(sc) for sc in SOURCE_CLASS_TTL}
        # At least two distinct values must exist
        assert (
            len(set(ttls.values())) >= 2
        ), "Per-source-class TTL must differ across classes"

    def test_unregistered_source_class_raises(self):
        with pytest.raises(ValueError, match="No TTL registered"):
            ttl_for_source_class("unknown-class")

    def test_each_class_evaluated_with_own_ttl(self):
        """Each source class must use its class-specific TTL, not a shared one."""
        results = {}
        for sc, ttl in SOURCE_CLASS_TTL.items():
            c = _make_candidate(produced_at_offset=200, source_class=sc)
            token = _make_token(ttl=ttl)
            packet = _make_packet(candidate=c, token=token)
            results[sc] = criterion_freshness(packet)

        # "derived" has ttl=120, so 200s age -> fail
        assert results["derived"] == CriterionResult.fail
        # "constructable-authoritative" has ttl=300, so 200s age -> pass
        assert results["constructable-authoritative"] == CriterionResult.pass_
        # "context" has ttl=600, so 200s age -> pass
        assert results["context"] == CriterionResult.pass_

    def test_global_ttl_would_cause_wrong_outcomes(self):
        """Demonstrates that a single global TTL=300 mis-classifies derived (should deny at 200s)."""
        global_ttl = 300
        c = _make_candidate(produced_at_offset=200, source_class="derived")
        token_global = _make_token(ttl=global_ttl)
        packet = _make_packet(candidate=c, token=token_global)
        # Global TTL 300 would pass this (200 < 300)
        assert criterion_freshness(packet) == CriterionResult.pass_

        # But per-class TTL for "derived" is 120, so it should fail
        token_correct = _make_token(ttl=ttl_for_source_class("derived"))
        packet_correct = _make_packet(candidate=c, token=token_correct)
        assert criterion_freshness(packet_correct) == CriterionResult.fail


class TestEdgeCases:
    """WQ-155: TTL boundary conditions and edge cases."""

    def test_ttl_zero_always_stale(self):
        """TTL=0 means only age=0 is fresh — anything produced in the past is stale."""
        c = _make_candidate(produced_at_offset=1)
        token = _make_token(ttl=0)
        packet = _make_packet(candidate=c, token=token)
        assert criterion_freshness(packet) == CriterionResult.fail

    def test_ttl_zero_with_zero_age_fresh(self):
        """TTL=0 with age exactly 0 seconds should pass (boundary)."""
        now = _now_iso()
        c = _make_candidate()
        c["candidate_admissibility"]["freshness_marker"] = {"produced_at": now}
        token = FreshnessToken(
            evaluated_at=now,
            time_source="system_utc",
            ttl_seconds=0,
            skew_tolerance_seconds=0,
        )
        packet = _make_packet(candidate=c, token=token)
        assert criterion_freshness(packet) == CriterionResult.pass_

    def test_ttl_max_always_fresh(self):
        """Very large TTL should keep even old candidates fresh."""
        c = _make_candidate(produced_at_offset=86400)  # 1 day old
        token = _make_token(ttl=999_999_999)
        packet = _make_packet(candidate=c, token=token)
        assert criterion_freshness(packet) == CriterionResult.pass_

    def test_exact_boundary_ttl_passes(self):
        """Age exactly equal to TTL should pass (<=, not <)."""
        now = _now()
        evaluated_at = _iso(now)
        produced_at = _iso(now - timedelta(seconds=300))
        c = _make_candidate()
        c["candidate_admissibility"]["freshness_marker"] = {"produced_at": produced_at}
        token = FreshnessToken(
            evaluated_at=evaluated_at,
            time_source="system_utc",
            ttl_seconds=300,
            skew_tolerance_seconds=0,
        )
        packet = _make_packet(candidate=c, token=token)
        assert criterion_freshness(packet) == CriterionResult.pass_

    def test_one_second_over_ttl_fails(self):
        """Age one second over TTL should fail."""
        now = _now()
        evaluated_at = _iso(now)
        produced_at = _iso(now - timedelta(seconds=301))
        c = _make_candidate()
        c["candidate_admissibility"]["freshness_marker"] = {"produced_at": produced_at}
        token = FreshnessToken(
            evaluated_at=evaluated_at,
            time_source="system_utc",
            ttl_seconds=300,
            skew_tolerance_seconds=0,
        )
        packet = _make_packet(candidate=c, token=token)
        assert criterion_freshness(packet) == CriterionResult.fail

    def test_future_produced_at_is_indeterminate(self):
        """Candidate produced in the future relative to evaluation is indeterminate."""
        now = _now()
        evaluated_at = _iso(now)
        produced_at = _iso(now + timedelta(seconds=60))  # 60s in the future
        c = _make_candidate()
        c["candidate_admissibility"]["freshness_marker"] = {"produced_at": produced_at}
        token = FreshnessToken(
            evaluated_at=evaluated_at,
            time_source="system_utc",
            ttl_seconds=300,
            skew_tolerance_seconds=0,
        )
        packet = _make_packet(candidate=c, token=token)
        assert criterion_freshness(packet) == CriterionResult.indeterminate

    def test_skew_tolerance_extends_effective_ttl(self):
        """skew_tolerance_seconds is added to ttl_seconds for the window."""
        now = _now()
        evaluated_at = _iso(now)
        # Age = 310s, TTL = 300, skew = 10 -> effective = 310 -> pass (<=)
        produced_at = _iso(now - timedelta(seconds=310))
        c = _make_candidate()
        c["candidate_admissibility"]["freshness_marker"] = {"produced_at": produced_at}
        token = FreshnessToken(
            evaluated_at=evaluated_at,
            time_source="system_utc",
            ttl_seconds=300,
            skew_tolerance_seconds=10,
        )
        packet = _make_packet(candidate=c, token=token)
        assert criterion_freshness(packet) == CriterionResult.pass_

    def test_missing_time_source_is_indeterminate(self):
        token = FreshnessToken(
            evaluated_at=_now_iso(),
            time_source="",
            ttl_seconds=300,
        )
        packet = _make_packet(token=token)
        assert criterion_freshness(packet) == CriterionResult.indeterminate


class TestReplayValidation:
    """WQ-155: TTL changes validated via replay (success criterion)."""

    def test_replay_decision_stable_under_same_ttl(self):
        """replay_decision must match when TTL is unchanged."""
        packet = _make_packet()
        original = evaluate_packet(packet)
        replay = replay_decision(packet, original.packet_hash, original.decision)
        assert replay.matched is True
        assert replay.hash_verified is True

    def test_replay_detects_ttl_driven_divergence(self):
        """
        Changing the TTL in a replayed packet must surface as either
        a hash mismatch (different token = different packet) or decision divergence.
        """
        c = _make_candidate(produced_at_offset=200)
        token_original = _make_token(ttl=300)
        packet_original = _make_packet(candidate=c, token=token_original)
        original_result = evaluate_packet(packet_original)

        # Now replay with a shorter TTL that will cause freshness to fail
        token_new = _make_token(ttl=100)
        packet_new = _make_packet(candidate=c, token=token_new)
        # Use the ORIGINAL hash — the new packet has a different hash
        replay = replay_decision(
            packet_new,
            original_result.packet_hash,
            original_result.decision,
        )
        # Must detect the difference (hash mismatch since token changed)
        assert replay.hash_verified is False or replay.matched is False

    def test_batch_replay_surfaces_outcome_distribution_shift(self):
        """
        Replaying a batch of packets under a new TTL must show a measurable
        shift in the outcome distribution (stale spike).
        """
        packets = []
        for age in [50, 100, 150, 200, 250, 350, 400, 450]:
            c = _make_candidate(produced_at_offset=age)
            token = _make_token(ttl=300)
            packets.append(
                _make_packet(candidate=c, token=token, packet_id=f"pkt-{age}")
            )

        # Original distribution
        original_entries = []
        for pkt in packets:
            result = criterion_freshness(pkt)
            original_entries.append(log_freshness_outcome(pkt, result))

        original_report = detect_outcome_spikes(original_entries)
        # With TTL=300, ages 350/400/450 are stale -> 3/8 = 37.5% -> spike
        assert original_report["spike_detected"] is True

        # Replay under TTL=500 — all packets should be fresh
        new_entries = []
        for pkt in packets:
            _, new_result = replay_with_ttl(pkt, new_ttl=500)
            new_entries.append(
                {
                    "source_class": "constructable-authoritative",
                    "freshness_result": new_result.value,
                }
            )

        new_report = detect_outcome_spikes(new_entries)
        assert new_report["spike_detected"] is False
