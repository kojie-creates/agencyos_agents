"""
Gap detection and investigation flow — WQ-UNI-3327.

Detects missing evidence, stale evidence, disputed time, sequence gaps,
rejected receipts, permanent failure, and Discovery-unreachable states.
Produces gap investigation records and severity-tracked investigation lifecycle.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class GapCategory(str, Enum):
    """Categories of detectable evidence gaps."""

    missing_evidence = "missing_evidence"
    stale_evidence = "stale_evidence"
    disputed_time = "disputed_time"
    sequence_gap = "sequence_gap"
    rejected_receipt = "rejected_receipt"
    permanent_failure = "permanent_failure"
    discovery_unreachable = "discovery_unreachable"


class GapSeverity(str, Enum):
    """Severity level assigned to a detected gap."""

    medium = "medium"
    high = "high"
    critical = "critical"

    def __ge__(self, other: GapSeverity) -> bool:
        order = [GapSeverity.medium, GapSeverity.high, GapSeverity.critical]
        return order.index(self) >= order.index(other)


class InvestigationStatus(str, Enum):
    """Lifecycle state of a gap investigation."""

    open = "open"
    investigating = "investigating"
    resolved = "resolved"
    escalated = "escalated"


class CoverageImpact(str, Enum):
    """Effect of an unresolved gap on coverage mode."""

    none_ = "none"
    degraded = "degraded"
    blocked = "blocked"


# ---------------------------------------------------------------------------
# Gap record
# ---------------------------------------------------------------------------


@dataclass
class GapRecord:
    """Single evidence gap detection record.

    Carries source layer, action/receipt references, sequence information,
    evidence_id where available, category, severity, and reason.
    """

    gap_id: str
    category: GapCategory
    severity: GapSeverity
    layer_id: str
    detection_time: str                          # RFC 3339 nanosecond
    reason: str
    investigation_status: InvestigationStatus = InvestigationStatus.open
    coverage_impact: CoverageImpact = CoverageImpact.degraded

    # Optional references
    evidence_id: str | None = None
    receipt_id: str | None = None
    sequence_number: int | None = None
    source_layer: str | None = None              # Layer that detected the gap

    # Sequence gap range
    expected_range_start: int | None = None
    expected_range_end: int | None = None

    # Resolution
    resolved_at: str | None = None
    resolution_notes: str | None = None

    # Escalation
    escalated_at: str | None = None
    escalation_reason: str | None = None

    # Dispute tracking
    disputed_count: int = 0                     # Consecutive disputed timestamps

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict."""
        return {
            "gap_id": self.gap_id,
            "category": self.category.value,
            "severity": self.severity.value,
            "layer_id": self.layer_id,
            "detection_time": self.detection_time,
            "reason": self.reason,
            "investigation_status": self.investigation_status.value,
            "coverage_impact": self.coverage_impact.value,
            "evidence_id": self.evidence_id,
            "receipt_id": self.receipt_id,
            "sequence_number": self.sequence_number,
            "source_layer": self.source_layer,
            "expected_range_start": self.expected_range_start,
            "expected_range_end": self.expected_range_end,
            "resolved_at": self.resolved_at,
            "resolution_notes": self.resolution_notes,
            "escalated_at": self.escalated_at,
            "escalation_reason": self.escalation_reason,
            "disputed_count": self.disputed_count,
        }


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


@dataclass
class GapDetectorConfig:
    """Configurable thresholds for gap detection."""

    # Staleness thresholds in seconds
    local_stale_threshold_sec: int = 300         # 5 min
    lan_stale_threshold_sec: int = 900           # 15 min
    enterprise_stale_threshold_sec: int = 3600   # 1 h

    # Sync deadline (missing-evidence silence) in seconds
    local_sync_deadline_sec: int = 600           # 10 min
    lan_sync_deadline_sec: int = 1800            # 30 min

    # Sequence gap severity thresholds
    single_seq_gap_severity: GapSeverity = GapSeverity.medium
    contiguous_seq_gap_threshold: int = 3        # ≥3 → high
    large_seq_gap_threshold: int = 100           # >100 → critical

    # Clock skew
    clock_skew_dispute_threshold_ms: int = 5000
    consecutive_dispute_threshold: int = 3       # After 3 → escalation

    # Discovery
    discovery_staleness_threshold_sec: int = 300

    # Investigation escalation deadline (seconds)
    investigation_escalation_deadline_sec: int = 86400  # 24 h


# ---------------------------------------------------------------------------
# Default config
# ---------------------------------------------------------------------------

DEFAULT_CONFIG = GapDetectorConfig()


# ---------------------------------------------------------------------------
# Gap detector
# ---------------------------------------------------------------------------


class GapDetector:
    """Stateful gap detector for cross-layer evidence flows.

    Tracks per-layer sequence continuity, sync activity, clock-skew disputes,
    and open investigations. Detects all seven gap categories and assigns
    severity per design doc rules.
    """

    def __init__(self, config: GapDetectorConfig | None = None) -> None:
        self._config = config or DEFAULT_CONFIG

        # Per (layer_id, tenant_id) state
        self._last_sequence: dict[tuple[str, str], int] = {}
        self._last_sync_time: dict[tuple[str, str], str | None] = {}
        self._consecutive_disputes: dict[str, int] = {}
        self._last_discovery_advisory_time: str | None = None

        # Open investigations
        self._investigations: dict[str, GapRecord] = {}
        self._closed_investigations: dict[str, GapRecord] = {}

        # Internal counter for dedup
        self._seen_evidence_ids: set[str] = set()

    # ------------------------------------------------------------------
    # Public API — feed evidence events
    # ------------------------------------------------------------------

    def observe_evidence(self, envelope_dict: dict[str, Any]) -> list[GapRecord]:
        """Feed an evidence envelope and detect gaps.

        Returns list of newly detected GapRecord objects (may be empty).
        Duplicate evidence_ids are silently ignored.
        """
        eid = envelope_dict.get("evidence_id", "")
        if eid in self._seen_evidence_ids:
            return []
        self._seen_evidence_ids.add(eid)

        layer_id = envelope_dict.get("layer_id", "")
        tenant_id = envelope_dict.get("tenant_id", "")
        seq = envelope_dict.get("sequence_number")
        ts = envelope_dict.get("timestamp", "")
        skew = envelope_dict.get("clock_skew_estimate_ms")
        evidence_type = envelope_dict.get("evidence_type", "decision")

        key = (layer_id, tenant_id or "")
        gaps: list[GapRecord] = []

        # 1. Sequence gap detection
        seq_gaps = self._detect_sequence_gap(key, layer_id, seq, eid)
        gaps.extend(seq_gaps)

        # 2. Update last seen sequence
        if seq is not None and isinstance(seq, int):
            self._last_sequence[key] = max(
                self._last_sequence.get(key, 0), seq
            )

        # 3. Update last sync time from evidence timestamp (reflects
        #    when the layer actually produced evidence, not ingestion time)
        if ts:
            self._last_sync_time[key] = ts
        else:
            self._last_sync_time[key] = _now_iso()

        # 4. Stale evidence detection
        if ts:
            stale_gaps = self._detect_stale_evidence(
                layer_id, ts, eid, evidence_type,
            )
            gaps.extend(stale_gaps)

        # 5. Disputed time detection
        if skew is not None and isinstance(skew, (int, float)):
            dispute_gaps = self._detect_disputed_time(
                layer_id, skew, eid, seq,
            )
            gaps.extend(dispute_gaps)

        return gaps

    def observe_heartbeat(
        self, layer_id: str, tenant_id: str = "",
    ) -> list[GapRecord]:
        """Update last sync time for a layer without evidence.

        Returns empty list (no gaps from heartbeat itself).
        """
        key = (layer_id, tenant_id or "")
        self._last_sync_time[key] = _now_iso()
        return []

    def report_rejected_receipt(
        self,
        layer_id: str,
        evidence_id: str,
        reason: str,
        receipt_id: str | None = None,
        sequence_number: int | None = None,
    ) -> GapRecord:
        """Report a rejected receipt/evidence. Returns a GapRecord."""
        gap = GapRecord(
            gap_id=_new_gap_id(),
            category=GapCategory.rejected_receipt,
            severity=GapSeverity.medium,
            layer_id=layer_id,
            detection_time=_now_iso(),
            reason=f"Receipt rejected: {reason}",
            evidence_id=evidence_id,
            receipt_id=receipt_id,
            sequence_number=sequence_number,
            coverage_impact=CoverageImpact.degraded,
        )
        self._investigations[gap.gap_id] = gap
        return gap

    def report_permanent_failure(
        self,
        layer_id: str,
        evidence_id: str,
        reason: str,
        regulatory_attention: bool = False,
    ) -> GapRecord:
        """Report a permanent failure. Returns a GapRecord.

        Assigns critical severity when regulatory_attention is True.
        """
        severity = GapSeverity.critical if regulatory_attention else GapSeverity.high
        impact = CoverageImpact.blocked if regulatory_attention else CoverageImpact.degraded
        gap = GapRecord(
            gap_id=_new_gap_id(),
            category=GapCategory.permanent_failure,
            severity=severity,
            layer_id=layer_id,
            detection_time=_now_iso(),
            reason=f"Permanent failure: {reason}",
            evidence_id=evidence_id,
            coverage_impact=impact,
        )
        self._investigations[gap.gap_id] = gap
        return gap

    def report_discovery_unreachable(
        self, reason: str = "Discovery Gate not reachable",
    ) -> GapRecord:
        """Report Discovery Gate being unreachable. Returns a GapRecord."""
        gap = GapRecord(
            gap_id=_new_gap_id(),
            category=GapCategory.discovery_unreachable,
            severity=GapSeverity.high,
            layer_id="discovery:gate",
            detection_time=_now_iso(),
            reason=reason,
            coverage_impact=CoverageImpact.degraded,
        )
        self._investigations[gap.gap_id] = gap
        return gap

    # ------------------------------------------------------------------
    # Missing evidence (layer silence) detection
    # ------------------------------------------------------------------

    def detect_missing_evidence(
        self, layer_id: str, tenant_id: str = "",
    ) -> list[GapRecord]:
        """Check if a layer has gone silent beyond its sync deadline.

        Returns list of newly detected GapRecord objects (empty if
        layer is still within deadline or was never seen).
        """
        key = (layer_id, tenant_id or "")
        last_ts = self._last_sync_time.get(key)
        if last_ts is None:
            return []  # Never seen — no baseline to call missing

        now = datetime.now(timezone.utc)
        try:
            last = datetime.fromisoformat(
                last_ts.replace("Z", "+00:00")
            )
        except ValueError:
            return []

        deadline_sec = self._sync_deadline_for_layer(layer_id)
        elapsed = (now - last).total_seconds()

        if elapsed > deadline_sec * 2:  # Double deadline = permanent silence
            gap = GapRecord(
                gap_id=_new_gap_id(),
                category=GapCategory.missing_evidence,
                severity=GapSeverity.high,
                layer_id=layer_id,
                detection_time=_now_iso(),
                reason=(
                    f"Layer silent for {elapsed:.0f}s "
                    f"(deadline: {deadline_sec}s)"
                ),
                coverage_impact=CoverageImpact.degraded,
            )
            self._investigations[gap.gap_id] = gap
            return [gap]

        return []

    # ------------------------------------------------------------------
    # Investigation lifecycle
    # ------------------------------------------------------------------

    def get_investigation(self, gap_id: str) -> GapRecord | None:
        """Return open investigation by gap_id."""
        return self._investigations.get(gap_id)

    def get_all_open_investigations(self) -> list[GapRecord]:
        """Return all non-resolved investigations."""
        return [
            g for g in self._investigations.values()
            if g.investigation_status != InvestigationStatus.resolved
        ]

    def get_investigations_by_layer(self, layer_id: str) -> list[GapRecord]:
        """Return investigations for a specific layer."""
        return [
            g for g in self._investigations.values()
            if g.layer_id == layer_id
        ]

    def start_investigation(self, gap_id: str) -> GapRecord | None:
        """Move a gap to investigating status."""
        gap = self._investigations.get(gap_id)
        if gap is None:
            return None
        if gap.investigation_status == InvestigationStatus.open:
            object.__setattr__(gap, "investigation_status",
                               InvestigationStatus.investigating)
        return gap

    def resolve_investigation(
        self, gap_id: str, notes: str = "",
    ) -> GapRecord | None:
        """Resolve an investigation. Returns None if gap_id unknown."""
        gap = self._investigations.get(gap_id)
        if gap is None:
            return None
        object.__setattr__(gap, "investigation_status",
                           InvestigationStatus.resolved)
        object.__setattr__(gap, "resolved_at", _now_iso())
        object.__setattr__(gap, "resolution_notes", notes)
        # Move to closed
        self._closed_investigations[gap_id] = gap
        del self._investigations[gap_id]
        return gap

    def escalate_investigation(
        self, gap_id: str, reason: str = "",
    ) -> GapRecord | None:
        """Escalate an investigation. Raises severity to critical."""
        gap = self._investigations.get(gap_id)
        if gap is None:
            return None
        object.__setattr__(gap, "investigation_status",
                           InvestigationStatus.escalated)
        object.__setattr__(gap, "severity", GapSeverity.critical)
        object.__setattr__(gap, "coverage_impact", CoverageImpact.blocked)
        object.__setattr__(gap, "escalated_at", _now_iso())
        object.__setattr__(gap, "escalation_reason", reason or "Escalated to compliance officer")
        return gap

    def reclassify_severity(
        self, gap_id: str, new_severity: GapSeverity,
    ) -> GapRecord | None:
        """Update severity of an existing investigation."""
        gap = self._investigations.get(gap_id)
        if gap is None:
            return None
        object.__setattr__(gap, "severity", new_severity)
        return gap

    # ------------------------------------------------------------------
    # Coverage impact helpers
    # ------------------------------------------------------------------

    def coverage_impact_summary(self) -> dict[str, Any]:
        """Return summary of all open investigations and their coverage impact."""
        active = self.get_all_open_investigations()
        by_impact: dict[str, list[dict[str, Any]]] = {
            "none": [],
            "degraded": [],
            "blocked": [],
        }
        for g in active:
            key = g.coverage_impact.value if g.coverage_impact != CoverageImpact.none_ else "none"
            by_impact.setdefault(key, []).append({
                "gap_id": g.gap_id,
                "category": g.category.value,
                "severity": g.severity.value,
                "layer_id": g.layer_id,
                "reason": g.reason,
            })
        return {
            "total_open": len(active),
            "by_impact": {
                k: {"count": len(v), "gaps": v}
                for k, v in by_impact.items()
            },
            "has_blocked_gaps": len(by_impact.get("blocked", [])) > 0,
            "has_degraded_gaps": len(by_impact.get("degraded", [])) > 0,
        }

    # ------------------------------------------------------------------
    # Internal gap detection methods
    # ------------------------------------------------------------------

    def _detect_sequence_gap(
        self,
        key: tuple[str, str],
        layer_id: str,
        seq: Any,
        evidence_id: str,
    ) -> list[GapRecord]:
        """Check for sequence gaps. Returns new GapRecord list."""
        if not isinstance(seq, int):
            return []

        last_seq = self._last_sequence.get(key)

        if last_seq is None:
            # First evidence from this layer — no gap
            return []

        if seq <= last_seq:
            # Duplicate or out-of-order — not a gap but not expected either.
            # Actual duplicate detection is WQ-UNI-3325.
            return []

        gap_size = seq - last_seq - 1
        if gap_size <= 0:
            return []

        expected_start = last_seq + 1
        expected_end = seq - 1

        severity = self._seq_gap_severity(gap_size)

        gap = GapRecord(
            gap_id=_new_gap_id(),
            category=GapCategory.sequence_gap,
            severity=severity,
            layer_id=layer_id,
            detection_time=_now_iso(),
            reason=(
                f"Sequence gap: expected {expected_start}..{expected_end}, "
                f"got {seq} after {last_seq} ({gap_size} missing)"
            ),
            evidence_id=evidence_id,
            sequence_number=seq,
            expected_range_start=expected_start,
            expected_range_end=expected_end,
            coverage_impact=self._seq_gap_coverage_impact(severity),
        )
        self._investigations[gap.gap_id] = gap
        return [gap]

    def _detect_stale_evidence(
        self,
        layer_id: str,
        timestamp: str,
        evidence_id: str,
        evidence_type: str,
    ) -> list[GapRecord]:
        """Check if evidence timestamp exceeds staleness threshold."""
        # Skip gap_investigation records — they carry their own time
        if evidence_type == "gap_investigation":
            return []

        try:
            ts = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except (ValueError, TypeError):
            return []

        now = datetime.now(timezone.utc)
        age_sec = (now - ts).total_seconds()
        threshold = self._stale_threshold_for_layer(layer_id)

        if age_sec > threshold:
            gap = GapRecord(
                gap_id=_new_gap_id(),
                category=GapCategory.stale_evidence,
                severity=GapSeverity.medium,
                layer_id=layer_id,
                detection_time=_now_iso(),
                reason=(
                    f"Evidence age {age_sec:.0f}s exceeds "
                    f"staleness threshold {threshold}s"
                ),
                evidence_id=evidence_id,
                coverage_impact=CoverageImpact.degraded,
            )
            self._investigations[gap.gap_id] = gap
            return [gap]

        return []

    def _detect_disputed_time(
        self,
        layer_id: str,
        skew_ms: int | float,
        evidence_id: str,
        seq: Any,
    ) -> list[GapRecord]:
        """Check if clock skew exceeds dispute threshold."""
        threshold = self._config.clock_skew_dispute_threshold_ms
        if abs(skew_ms) <= threshold:
            # Within acceptable range — clear dispute count
            self._consecutive_disputes[layer_id] = 0
            return []

        # Skew exceeds threshold — disputed time
        dispute_key = layer_id
        self._consecutive_disputes[dispute_key] = (
            self._consecutive_disputes.get(dispute_key, 0) + 1
        )
        count = self._consecutive_disputes[dispute_key]

        severity = GapSeverity.medium
        impact = CoverageImpact.degraded
        reason = (
            f"Clock skew {skew_ms}ms exceeds dispute threshold {threshold}ms"
        )

        if count >= self._config.consecutive_dispute_threshold:
            severity = GapSeverity.high
            reason += (
                f" ({count} consecutive disputes — escalation recommended)"
            )

        gap = GapRecord(
            gap_id=_new_gap_id(),
            category=GapCategory.disputed_time,
            severity=severity,
            layer_id=layer_id,
            detection_time=_now_iso(),
            reason=reason,
            evidence_id=evidence_id,
            sequence_number=seq if isinstance(seq, int) else None,
            coverage_impact=impact,
            disputed_count=count,
        )
        self._investigations[gap.gap_id] = gap
        return [gap]

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _stale_threshold_for_layer(self, layer_id: str) -> int:
        """Return staleness threshold in seconds for a given layer."""
        if layer_id.startswith("local:"):
            return self._config.local_stale_threshold_sec
        if layer_id.startswith("lan:"):
            return self._config.lan_stale_threshold_sec
        # Enterprise or unknown
        return self._config.enterprise_stale_threshold_sec

    def _sync_deadline_for_layer(self, layer_id: str) -> int:
        """Return sync deadline in seconds for a given layer."""
        if layer_id.startswith("local:"):
            return self._config.local_sync_deadline_sec
        if layer_id.startswith("lan:"):
            return self._config.lan_sync_deadline_sec
        return self._config.enterprise_stale_threshold_sec

    def _seq_gap_severity(self, gap_size: int) -> GapSeverity:
        """Map gap size to severity per Section 9.4."""
        if gap_size > self._config.large_seq_gap_threshold:
            return GapSeverity.critical
        if gap_size >= self._config.contiguous_seq_gap_threshold:
            return GapSeverity.high
        return GapSeverity.medium

    @staticmethod
    def _seq_gap_coverage_impact(severity: GapSeverity) -> CoverageImpact:
        """Map gap severity to coverage impact."""
        if severity == GapSeverity.critical:
            return CoverageImpact.blocked
        return CoverageImpact.degraded

    # ------------------------------------------------------------------
    # Test helpers
    # ------------------------------------------------------------------

    def reset(self) -> None:
        """Clear all internal state. For testing only."""
        self._last_sequence.clear()
        self._last_sync_time.clear()
        self._consecutive_disputes.clear()
        self._last_discovery_advisory_time = None
        self._investigations.clear()
        self._closed_investigations.clear()
        self._seen_evidence_ids.clear()

    @property
    def config(self) -> GapDetectorConfig:
        """Return current configuration."""
        return self._config

    @property
    def open_investigation_count(self) -> int:
        """Number of non-resolved investigations."""
        return sum(
            1 for g in self._investigations.values()
            if g.investigation_status != InvestigationStatus.resolved
        )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _new_gap_id() -> str:
    """Generate a unique gap ID."""
    return f"gap-{uuid.uuid4().hex[:12]}"


def _now_iso() -> str:
    """Return current UTC timestamp in ISO 8601 nanosecond format."""
    return datetime.now(timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%S.%fZ"
    )
