"""
Audit export assembler for cross-layer evidence — WQ-UNI-3328.

Assembles validated evidence, layer provenance, conflicts, gaps,
regulatory attention, sync history, and integrity metadata into
JSON-serialisable audit export.

Preserves Local/LAN/Enterprise layer views. Never omits unresolved
or unfavourable evidence. Never claims compliance or certification.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.evidence.conflict_detector import ConflictDetector, ConflictReport
from src.protocols.runtime.evidence.gap_detector import GapDetector, GapRecord
from src.protocols.runtime.evidence.idempotency import EnterpriseIdempotencyLayer
from src.protocols.runtime.evidence.regulatory_propagator import RegulatoryAttentionPropagator
from src.protocols.runtime.evidence.shared_envelope import SharedEvidenceEnvelope


# ---------------------------------------------------------------------------
# Audit export
# ---------------------------------------------------------------------------


@dataclass
class AuditExport:
    """Complete audit export for cross-layer evidence.

    All sections are JSON-serialisable dicts/lists.
    Never flattens layer views. Never omits unfavourable evidence.
    """

    metadata: dict[str, Any]
    evidence_inventory: dict[str, Any]
    accepted_evidence: list[dict[str, Any]]
    rejected_evidence_references: list[dict[str, Any]]
    conflict_reports: list[dict[str, Any]]
    gap_inventory: list[dict[str, Any]]
    regulatory_attention_flags: list[dict[str, Any]]
    sync_history: list[dict[str, Any]]
    layer_provenance: dict[str, Any]
    evidence_origin_breakdown: dict[str, Any]
    integrity_metadata: dict[str, Any]
    disclaimer: str
    # -- WQ-UNI-3368: Independent auditor sections --
    provenance_status: list[dict[str, Any]] = field(default_factory=list)
    ingestion_verification: list[dict[str, Any]] = field(default_factory=list)
    uncertainty_status: list[dict[str, Any]] = field(default_factory=list)
    limitations: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Return full export as a JSON-safe dict."""
        return {
            "metadata": self.metadata,
            "evidence_inventory": self.evidence_inventory,
            "accepted_evidence": self.accepted_evidence,
            "rejected_evidence_references": self.rejected_evidence_references,
            "conflict_reports": self.conflict_reports,
            "gap_inventory": self.gap_inventory,
            "regulatory_attention_flags": self.regulatory_attention_flags,
            "sync_history": self.sync_history,
            "layer_provenance": self.layer_provenance,
            "evidence_origin_breakdown": self.evidence_origin_breakdown,
            "integrity_metadata": self.integrity_metadata,
            "disclaimer": self.disclaimer,
            "provenance_status": self.provenance_status,
            "ingestion_verification": self.ingestion_verification,
            "uncertainty_status": self.uncertainty_status,
            "limitations": self.limitations,
        }


# ---------------------------------------------------------------------------
# Assembler
# ---------------------------------------------------------------------------


class AuditExportAssembler:
    """Assembles audit exports from cross-layer evidence components.

    Takes optional dependencies for conflicts, gaps, regulatory state,
    and idempotency data. Every section is built independently — missing
    dependencies produce empty sections, never errors.

    Produces JSON-serialisable ``AuditExport``. Does not claim compliance.
    Does not flatten per-layer views.
    """

    def __init__(
        self,
        conflict_detector: ConflictDetector | None = None,
        gap_detector: GapDetector | None = None,
        regulatory_propagator: RegulatoryAttentionPropagator | None = None,
        idempotency_layer: EnterpriseIdempotencyLayer | None = None,
    ) -> None:
        self._conflict_detector = conflict_detector
        self._gap_detector = gap_detector
        self._regulatory_propagator = regulatory_propagator
        self._idempotency_layer = idempotency_layer

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def assemble(
        self,
        evidence_list: list[dict[str, Any]],
        sync_acknowledgements: list[dict[str, Any]] | None = None,
        audit_window_start: str | None = None,
        audit_window_end: str | None = None,
    ) -> AuditExport:
        """Assemble a complete audit export from evidence and optional sources.

        Parameters
        ----------
        evidence_list:
            All evidence envelopes (dicts) in the audit window.
        sync_acknowledgements:
            Optional batch acknowledgements for sync history.
        audit_window_start, audit_window_end:
            ISO timestamps bounding the audit window.

        Returns a fully populated ``AuditExport``.
        """
        now = _now_iso()
        metadata = self._build_metadata(
            now, audit_window_start, audit_window_end, evidence_list,
        )
        inventory = self._build_evidence_inventory(evidence_list)
        accepted = self._build_accepted_evidence(evidence_list)
        rejected = self._build_rejected_references(evidence_list)
        conflicts = self._build_conflict_reports()
        gaps = self._build_gap_inventory()
        reg_flags = self._build_regulatory_attention_flags(evidence_list)
        sync = self._build_sync_history(
            sync_acknowledgements, evidence_list,
        )
        provenance = self._build_layer_provenance(evidence_list)
        origin = self._build_evidence_origin_breakdown(evidence_list)
        integrity = self._build_integrity_metadata(evidence_list)
        prov_status = self._build_provenance_status(evidence_list)
        ingest_ver = self._build_ingestion_verification(evidence_list)
        uncert = self._build_uncertainty_status(evidence_list)
        limits = self._build_limitations(evidence_list)

        return AuditExport(
            metadata=metadata,
            evidence_inventory=inventory,
            accepted_evidence=accepted,
            rejected_evidence_references=rejected,
            conflict_reports=conflicts,
            gap_inventory=gaps,
            regulatory_attention_flags=reg_flags,
            sync_history=sync,
            layer_provenance=provenance,
            evidence_origin_breakdown=origin,
            integrity_metadata=integrity,
            provenance_status=prov_status,
            ingestion_verification=ingest_ver,
            uncertainty_status=uncert,
            limitations=limits,
            disclaimer=(
                "This audit export reflects governance activity observable "
                "through OBEXGATE layers. It does not constitute legal "
                "certification, regulatory compliance, or a guarantee of "
                "complete evidence capture. Unresolved conflicts, gaps, and "
                "unfavourable evidence are included and must not be omitted "
                "from compliance assessments. Provenance, ingestion, and "
                "uncertainty statuses are per-evidence and must not be "
                "aggregated into a single compliant state."
            ),
        )

    # ------------------------------------------------------------------
    # Section builders
    # ------------------------------------------------------------------

    @staticmethod
    def _build_metadata(
        now: str,
        window_start: str | None,
        window_end: str | None,
        evidence_list: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Section: export metadata (time, window, counts)."""
        return {
            "exported_at": now,
            "audit_window_start": window_start,
            "audit_window_end": window_end,
            "total_evidence_count": len(evidence_list),
            "assembler_version": "1.0.0",
            "generated_by": "AuditExportAssembler",
        }

    @staticmethod
    def _build_evidence_inventory(
        evidence_list: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Section: evidence inventory — counts per layer, type, status."""
        per_layer: dict[str, int] = {}
        per_type: dict[str, int] = {}
        per_status: dict[str, int] = {}
        per_origin: dict[str, int] = {}

        timestamps: list[str] = []

        for env in evidence_list:
            layer = env.get("layer_id", "unknown")
            per_layer[layer] = per_layer.get(layer, 0) + 1

            etype = env.get("evidence_type", "unknown")
            per_type[etype] = per_type.get(etype, 0) + 1

            status = env.get("sync_status", "unknown")
            per_status[status] = per_status.get(status, 0) + 1

            origin = env.get("evidence_origin", "unknown")
            per_origin[origin] = per_origin.get(origin, 0) + 1

            ts = env.get("timestamp", "")
            if ts:
                timestamps.append(ts)

        time_range: dict[str, str | None] = {
            "earliest": min(timestamps) if timestamps else None,
            "latest": max(timestamps) if timestamps else None,
        }

        return {
            "total_count": len(evidence_list),
            "per_layer": per_layer,
            "per_type": per_type,
            "per_sync_status": per_status,
            "per_evidence_origin": per_origin,
            "time_range": time_range,
        }

    @staticmethod
    def _build_accepted_evidence(
        evidence_list: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Section: accepted evidence — all evidence as-is, never filtered."""
        return [dict(env) for env in evidence_list]

    @staticmethod
    def _build_rejected_references(
        evidence_list: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Section: rejected evidence — evidence with status=permanent_failure
        or evidence rejected during validation."""
        rejected: list[dict[str, Any]] = []
        for env in evidence_list:
            status = env.get("sync_status", "")
            if status == "permanent_failure":
                rejected.append({
                    "evidence_id": env.get("evidence_id", ""),
                    "layer_id": env.get("layer_id", ""),
                    "sync_status": status,
                    "timestamp": env.get("timestamp", ""),
                    "evidence_type": env.get("evidence_type", ""),
                    "reason": env.get("layer_payload", {}).get(
                        "failure_reason", "permanent_failure without detail",
                    ) if isinstance(env.get("layer_payload"), dict) else "permanent_failure without detail",
                })

            # Also flag schema validation failures detected at sync time
            evidence_type = env.get("evidence_type", "")
            if evidence_type == "integrity_check_failure":
                rejected.append({
                    "evidence_id": env.get("evidence_id", ""),
                    "layer_id": env.get("layer_id", ""),
                    "sync_status": status,
                    "timestamp": env.get("timestamp", ""),
                    "evidence_type": evidence_type,
                    "reason": "integrity_check_failure",
                })

        return rejected

    def _build_conflict_reports(self) -> list[dict[str, Any]]:
        """Section: conflict log — all conflict reports (incl. unresolved)."""
        if self._conflict_detector is None:
            return []

        all_conflicts: list[ConflictReport] = (
            self._conflict_detector.get_all_conflicts()
            + self._conflict_detector.get_all_resolved_conflicts()
        )

        return [
            c.to_dict() for c in all_conflicts
        ]

    def _build_gap_inventory(self) -> list[dict[str, Any]]:
        """Section: gap inventory — all gap investigations (incl. open)."""
        if self._gap_detector is None:
            return []

        open_gaps = self._gap_detector.get_all_open_investigations()
        # Also include closed/resolved investigations
        all_gaps = list(open_gaps)

        # Access closed investigations via internal dict for completeness
        if hasattr(self._gap_detector, "_closed_investigations"):
            closed = self._gap_detector._closed_investigations  # type: ignore[attr-defined]
            all_gaps.extend(closed.values())

        return [g.to_dict() for g in all_gaps]

    def _build_regulatory_attention_flags(
        self,
        evidence_list: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Section: regulatory attention flags — per-evidence, per-layer."""
        flags: list[dict[str, Any]] = []
        seen: set[str] = set()

        for env in evidence_list:
            ra = env.get("regulatory_attention")
            if ra is True:
                eid = env.get("evidence_id", "")
                if eid and eid not in seen:
                    seen.add(eid)
                entry: dict[str, Any] = {
                    "evidence_id": eid,
                    "layer_id": env.get("layer_id", ""),
                    "evidence_type": env.get("evidence_type", ""),
                    "timestamp": env.get("timestamp", ""),
                    "regulatory_attention": ra,
                    "regulatory_domains": list(
                        env.get("regulatory_domains") or []
                    ),
                    "jurisdiction": list(
                        env.get("jurisdiction") or []
                    ),
                }
                # Include advisory_only from layer_payload when present
                lp = env.get("layer_payload")
                if isinstance(lp, dict):
                    if lp.get("advisory_only") is not None:
                        entry["advisory_only"] = lp["advisory_only"]
                    if lp.get("regulatory_classification") is not None:
                        entry["regulatory_classification"] = lp["regulatory_classification"]

                flags.append(entry)

        # Include propagator state summary if available
        if self._regulatory_propagator is not None:
            propagator_state = self._regulatory_propagator.to_dict()
            flags.append({
                "evidence_id": "<regulatory_propagator_state>",
                "layer_id": "discovery:gate",
                "evidence_type": "regulatory_discovery",
                "timestamp": self._regulatory_propagator.last_updated,
                "regulatory_attention": self._regulatory_propagator.current_regulatory_attention(),
                "regulatory_domains": list(
                    self._regulatory_propagator.last_advisory.triggered_domains
                    if self._regulatory_propagator.last_advisory
                    else []
                ),
                "propagator_state": propagator_state,
            })

        return flags

    @staticmethod
    def _build_sync_history(
        acknowledgements: list[dict[str, Any]] | None,
        evidence_list: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Section: sync history — acknowledgements and per-evidence sync status."""
        history: list[dict[str, Any]] = []

        # Include acknowledgements when available
        if acknowledgements:
            for ack in acknowledgements:
                history.append({
                    "source": "batch_acknowledgement",
                    "batch_id": ack.get("batch_id", ""),
                    "enterprise_received_at": ack.get("enterprise_received_at", ""),
                    "status": ack.get("status", ""),
                    "accepted_count": len(ack.get("accepted_evidence_ids", [])),
                    "rejected_count": len(ack.get("rejected_evidence_ids", [])),
                    "next_expected_sequence": ack.get("next_expected_sequence", 0),
                })

        # Per-evidence sync status summary
        sync_statuses: dict[str, list[str]] = {}
        for env in evidence_list:
            layer = env.get("layer_id", "unknown")
            status = env.get("sync_status", "unknown")
            sync_statuses.setdefault(layer, []).append(status)

        history.append({
            "source": "evidence_sync_status_summary",
            "per_layer": {
                layer: _count_values(statuses)
                for layer, statuses in sync_statuses.items()
            },
        })

        return history

    @staticmethod
    def _build_layer_provenance(
        evidence_list: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Section: layer-specific provenance — per-layer evidence detail.

        Preserves Local/LAN/Enterprise layer views separately.
        Never collapses into single state.
        """
        layers: dict[str, list[dict[str, Any]]] = {}

        for env in evidence_list:
            layer_id = env.get("layer_id", "unknown")
            # Determine layer category
            category = "unknown"
            if layer_id.startswith("local:"):
                category = "local"
            elif layer_id.startswith("lan:"):
                category = "lan"
            elif layer_id.startswith("enterprise:"):
                category = "enterprise"

            layers.setdefault(category, []).append({
                "evidence_id": env.get("evidence_id", ""),
                "evidence_type": env.get("evidence_type", ""),
                "evidence_origin": env.get("evidence_origin", ""),
                "timestamp": env.get("timestamp", ""),
                "sync_status": env.get("sync_status", ""),
                "sequence_number": env.get("sequence_number"),
                "policy_version": env.get("policy_version"),
                "action_hash": env.get("action_hash", ""),
            })

        summary: dict[str, Any] = {}
        for category, ev_list in sorted(layers.items()):
            summary[category] = {
                "evidence_count": len(ev_list),
                "evidence_types": _count_values(
                    e["evidence_type"] for e in ev_list
                ),
                "evidence_origins": _count_values(
                    e["evidence_origin"] for e in ev_list
                ),
                "sync_statuses": _count_values(
                    e["sync_status"] for e in ev_list
                ),
                "items": ev_list,
            }

        return {
            "per_layer": summary,
            "note": (
                "Layer views are preserved separately. "
                "Local evidence is provisional until Enterprise reconciliation. "
                "Enterprise evidence is canonical. "
                "Do not collapse these views into a single green state."
            ),
        }

    @staticmethod
    def _build_evidence_origin_breakdown(
        evidence_list: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Section: evidence origin — breakdown by origin per layer."""
        per_layer_origin: dict[str, dict[str, int]] = {}
        total: dict[str, int] = {}

        for env in evidence_list:
            layer = env.get("layer_id", "unknown")
            origin = env.get("evidence_origin", "unknown")

            category = "unknown"
            if layer.startswith("local:"):
                category = "local"
            elif layer.startswith("lan:"):
                category = "lan"
            elif layer.startswith("enterprise:"):
                category = "enterprise"

            per_layer_origin.setdefault(category, {})
            per_layer_origin[category][origin] = (
                per_layer_origin[category].get(origin, 0) + 1
            )
            total[origin] = total.get(origin, 0) + 1

        return {
            "total_breakdown": total,
            "per_layer": per_layer_origin,
        }

    def _build_integrity_metadata(
        self,
        evidence_list: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Section: integrity metadata — hash chain, idempotency, disputes."""
        integrity: dict[str, Any] = {}

        # Hash chain status per evidence
        hash_issues: list[dict[str, Any]] = []
        for env in evidence_list:
            ih = env.get("integrity_hash", "")
            ph = env.get("previous_evidence_hash", "")
            etype = env.get("evidence_type", "")

            if not ih and etype not in ("", "sync_acknowledgement"):
                hash_issues.append({
                    "evidence_id": env.get("evidence_id", ""),
                    "issue": "missing_integrity_hash",
                })
            if etype == "integrity_check_failure":
                hash_issues.append({
                    "evidence_id": env.get("evidence_id", ""),
                    "issue": "integrity_check_failure",
                    "layer_id": env.get("layer_id", ""),
                })
            if etype == "clock_skew_dispute":
                hash_issues.append({
                    "evidence_id": env.get("evidence_id", ""),
                    "issue": "clock_skew_dispute",
                    "layer_id": env.get("layer_id", ""),
                })

        integrity["hash_chain_issues"] = hash_issues
        integrity["hash_chain_issue_count"] = len(hash_issues)

        # Idempotency / duplicate audit signals
        dedup: dict[str, Any] = {
            "evidence_id_count": 0,
            "duplicate_attempts": [],
        }
        if self._idempotency_layer is not None:
            audit_log = self._idempotency_layer.get_audit_log()
            dedup["duplicate_attempts"] = audit_log
            dedup["evidence_id_count"] = len(audit_log)

        integrity["idempotency"] = dedup

        # Evidence with empty / missing hashes
        empty_hash_count = sum(
            1 for env in evidence_list if not env.get("integrity_hash", "")
        )
        integrity["empty_hash_count"] = empty_hash_count

        # Clock skew disputes count
        dispute_count = sum(
            1 for env in evidence_list
            if env.get("evidence_type") == "clock_skew_dispute"
        )
        integrity["clock_skew_dispute_count"] = dispute_count

        return integrity

    # ------------------------------------------------------------------
    # WQ-UNI-3368: Independent auditor sections
    # ------------------------------------------------------------------

    @staticmethod
    def _build_provenance_status(
        evidence_list: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Section: per-evidence provenance status.

        Includes evidence_origin, generation_provenance, and sync_status
        so an auditor can assess provenance without trusting model self-report.
        """
        statuses: list[dict[str, Any]] = []
        for env in evidence_list:
            eid = env.get("evidence_id", "")
            if not eid:
                continue
            statuses.append({
                "evidence_id": eid,
                "layer_id": env.get("layer_id", ""),
                "evidence_origin": env.get("evidence_origin", "unknown"),
                "generation_provenance": env.get("generation_provenance", "unknown"),
                "sync_status": env.get("sync_status", ""),
                "timestamp": env.get("timestamp", ""),
            })
        return statuses

    @staticmethod
    def _build_ingestion_verification(
        evidence_list: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Section: per-evidence ingestion verification status.

        Model self-attestation is never accepted as ingestion proof.
        Each entry shows the IngestionVerificationState value.
        """
        statuses: list[dict[str, Any]] = []
        for env in evidence_list:
            eid = env.get("evidence_id", "")
            if not eid:
                continue
            statuses.append({
                "evidence_id": eid,
                "layer_id": env.get("layer_id", ""),
                "ingestion_verification": env.get("ingestion_verification", "not_ingested"),
                "timestamp": env.get("timestamp", ""),
            })
        return statuses

    @staticmethod
    def _build_uncertainty_status(
        evidence_list: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Section: per-evidence uncertainty state.

        Ensures unknown/disputed/stale/degraded states remain visible
        and cannot be laundered into a green/compliant state.
        """
        statuses: list[dict[str, Any]] = []
        for env in evidence_list:
            eid = env.get("evidence_id", "")
            if not eid:
                continue
            statuses.append({
                "evidence_id": eid,
                "layer_id": env.get("layer_id", ""),
                "uncertainty_state": env.get("uncertainty_state", "unknown"),
                "evidence_origin": env.get("evidence_origin", "unknown"),
                "timestamp": env.get("timestamp", ""),
            })
        return statuses

    @staticmethod
    def _build_limitations(
        evidence_list: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Section: known limitations of evidence provenance and coverage.

        Captures systematic limitations an auditor must consider when
        evaluating the evidence set. Never claims completeness.
        """
        limits: list[dict[str, Any]] = []

        # Count non-verified ingestion states
        non_verified_count = sum(
            1 for env in evidence_list
            if env.get("ingestion_verification", "") != "verified"
        )
        if non_verified_count:
            limits.append({
                "category": "ingestion_not_verified",
                "evidence_count": non_verified_count,
                "detail": (
                    f"{non_verified_count} evidence items have non-verified ingestion. "
                    "Model self-attestation is not accepted as ingestion proof. "
                    "These items may cite or rely on source material that was not "
                    "independently verified as ingested."
                ),
            })

        # Count non-trivial uncertainty states
        uncertain_count = sum(
            1 for env in evidence_list
            if env.get("uncertainty_state", "unknown") in (
                "unknown", "disputed", "stale", "degraded",
            )
        )
        if uncertain_count:
            limits.append({
                "category": "evidence_uncertainty",
                "evidence_count": uncertain_count,
                "detail": (
                    f"{uncertain_count} evidence items have non-trivial uncertainty "
                    "states (unknown, disputed, stale, or degraded). These items "
                    "may not provide reliable support for compliance claims."
                ),
            })

        # Count unknown/disputed origins
        weak_origin_count = sum(
            1 for env in evidence_list
            if env.get("evidence_origin", "") in ("unknown", "disputed")
        )
        if weak_origin_count:
            limits.append({
                "category": "weak_evidence_origin",
                "evidence_count": weak_origin_count,
                "detail": (
                    f"{weak_origin_count} evidence items have unknown or disputed "
                    "origin. These cannot satisfy high-risk proof requirements "
                    "without independent corroboration."
                ),
            })

        # Count non-trivial generation provenance
        gen_unknown_count = sum(
            1 for env in evidence_list
            if env.get("generation_provenance", "") in ("unknown", "unsupported", "disputed")
        )
        if gen_unknown_count:
            limits.append({
                "category": "generation_provenance_unknown",
                "evidence_count": gen_unknown_count,
                "detail": (
                    f"{gen_unknown_count} evidence items have unknown, unsupported, "
                    "or disputed generation provenance. The provenance of these "
                    "items cannot be independently verified."
                ),
            })

        # WQ-UNI-3374: Count source-backed evidence with blocked ingestion
        blocked_ingestion_count = sum(
            1 for env in evidence_list
            if env.get("ingestion_verification", "") in (
                "not_ingested", "partially_ingested", "stale", "invalid",
            )
            and env.get("evidence_origin", "") in (
                "evidence", "human_attested", "system_observed", "external_signed",
            )
        )
        if blocked_ingestion_count:
            limits.append({
                "category": "ingestion_gate_blocked",
                "evidence_count": blocked_ingestion_count,
                "detail": (
                    f"{blocked_ingestion_count} source-backed evidence items have "
                    "ingestion states that block claim support (not_ingested, "
                    "partially_ingested, stale, or invalid). Claims relying on "
                    "these items cannot be marked supported without independent "
                    "ingestion verification via checkpointed, human_adjudicated, "
                    "or verified gate."
                ),
            })

        if not limits:
            limits.append({
                "category": "no_known_limitations",
                "evidence_count": 0,
                "detail": (
                    "No systematic provenance, ingestion, or uncertainty "
                    "limitations detected in this audit window. This does not "
                    "constitute a guarantee of complete evidence integrity."
                ),
            })

        return limits


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    """Return current UTC timestamp in ISO 8601 nanosecond format."""
    return datetime.now(timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%S.%fZ"
    )


def _count_values(items: list[str]) -> dict[str, int]:
    """Return dict of value -> count for a list."""
    counts: dict[str, int] = {}
    for item in items:
        counts[item] = counts.get(item, 0) + 1
    return counts
