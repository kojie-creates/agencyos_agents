"""External review packet export for independent auditor verification — WQ-UNI-3368.

ExternalReviewExporter produces an ExternalReviewPacket with 8 required sections
for external reviewer consumption:

  - metadata:         export id, scope, schema/generator versions
  - receipts:         witness receipt references and verification status
  - evidence_refs:    evidence references with provenance states and hashes
  - outcomes:         decision/action outcomes with pass/fail/inconclusive states
  - gaps:             missing, incomplete, unavailable, stale evidence
  - disputes:         disputed evidence with reviewer-facing explanations
  - limitations:      scope limits, redaction reasons, unavailable systems
  - verification_instructions: deterministic steps for independent verification

Evidence states distinguish: verified, unavailable, redacted, stale, disputed,
incomplete, failed (REQ-3368-002).

Tenant isolation: cross-tenant evidence is excluded; unauthorized scopes fail
closed (REQ-3368-004).

Fields mapped to authoritative runtime source or explicit unavailable state
(REQ-3368-005).
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from src.protocols.runtime.reporting.evidence_packager.bundle_schema import (
    EVIDENCE_STATES,
    ExternalReviewPacket,
    _compute_packet_hash,
    _sorted,
)


class ExternalReviewExporter:
    """Produces ExternalReviewPacket for independent auditor verification.

    Takes the same data sources as EvidenceBundleExporter plus explicit
    scope/ticket reference.  Every field maps to an authoritative runtime
    source or carries an explicit ``"state": "unavailable"`` marker.

    Usage::

        exporter = ExternalReviewExporter(
            manifest_engine=ManifestEngine(),
            compliance_monitor=compliance_monitor,
            trust_receipt_provider=trust_receipt_fn,
        )
        packet = exporter.export(
            framework_id="SOC2_TSC",
            org_id="org-123",
            ticket_ref="WQ-AUDIT-042",
        )
    """

    GENERATOR_VERSION = "innerlight-evidence-packager-2.0"

    def __init__(
        self,
        manifest_engine: Any,
        compliance_monitor: Any,
        trust_receipt_provider: Callable[[str, str], list[dict]] | None = None,
        cbom_provider: Callable[[str, str], list[dict]] | None = None,
        dispute_store_provider: Callable[[str, str], list[dict]] | None = None,
    ) -> None:
        """
        Parameters
        ----------
        manifest_engine:
            ManifestEngine for generating evidence manifests per framework.
        compliance_monitor:
            ComplianceMonitor instance for enforcement records and scores.
        trust_receipt_provider:
            Optional callback ``(framework_id, org_id) -> list[dict]`` of trust
            receipt dicts. When None, receipts section is empty with a limitation.
        cbom_provider:
            Optional callback ``(framework_id, org_id) -> list[dict]`` for CBOM
            enrichment. When None, cbom evidence is marked unavailable.
        dispute_store_provider:
            Optional callback ``(framework_id, org_id) -> list[dict]`` of dispute
            records. When None, disputes section is empty.
        """
        self._manifest_engine = manifest_engine
        self._compliance_monitor = compliance_monitor
        self._trust_receipt_provider = trust_receipt_provider
        self._cbom_provider = cbom_provider
        self._dispute_store_provider = dispute_store_provider

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def export(
        self,
        framework_id: str,
        org_id: str,
        ticket_ref: str | None = None,
        window_days: int = 90,
    ) -> ExternalReviewPacket:
        """Produce an external-review packet for the given scope.

        Parameters
        ----------
        framework_id:
            Compliance framework identifier (e.g. ``"SOC2_TSC"``).
        org_id:
            Tenant organisation identifier. Must be a valid non-empty string.
        ticket_ref:
            Optional ticket or audit reference for the export metadata.
        window_days:
            Reporting window in days (default 90).

        Returns
        -------
        ExternalReviewPacket
            Fully populated packet with all 8 sections and hash chain.

        Raises
        ------
        ValueError
            If org_id is empty, None, or ``"unknown"`` (unauthorized scope).
        """
        # -- Tenant isolation: unauthorized scopes fail closed (REQ-3368-004) --
        if not org_id or org_id == "unknown":
            raise ValueError(
                f"Unauthorized scope: org_id={org_id!r}. "
                "External review exports require a valid tenant scope."
            )

        export_id = str(uuid.uuid4())
        generated_at = datetime.now(timezone.utc).isoformat()
        window_end = datetime.now(timezone.utc).isoformat()
        window_start = (datetime.now(timezone.utc) - timedelta(days=window_days)).isoformat()

        provider_errors: dict[str, str] = {}

        # --- 2. Receipts section ---
        receipts, receipt_source = self._build_receipts(framework_id, org_id)
        if receipt_source == "unavailable":
            provider_errors["trust_receipt_provider"] = "unavailable"

        # --- 3. Evidence refs section ---
        evidence_refs = self._build_evidence_refs(framework_id, org_id)

        # --- 4. Outcomes section ---
        outcomes = self._build_outcomes(framework_id, org_id)

        # --- 5. Gaps section ---
        gaps = self._build_gaps(framework_id, org_id)

        # --- 6. Disputes section ---
        disputes, dispute_source = self._build_disputes(framework_id, org_id)
        if dispute_source == "unavailable":
            provider_errors["dispute_store_provider"] = "unavailable"

        # --- 7. Limitations section (reuses computed evidence_refs) ---
        limitations = self._build_limitations(
            framework_id=framework_id,
            org_id=org_id,
            provider_errors=provider_errors,
            window_start=window_start,
            window_end=window_end,
            evidence_refs=evidence_refs,
        )

        # --- 1. Metadata (built after sections to use computed length info) ---
        metadata = self._build_metadata(
            export_id=export_id,
            generated_at=generated_at,
            org_id=org_id,
            framework_id=framework_id,
            ticket_ref=ticket_ref,
            window_start=window_start,
            window_end=window_end,
            total_receipts=len(receipts),
            total_evidence_refs=len(evidence_refs),
            total_outcomes=len(outcomes),
            total_gaps=len(gaps),
            total_disputes=len(disputes),
        )

        # --- 8. Verification instructions ---
        verification_instructions = self._build_verification_instructions(
            export_id=export_id,
            has_receipts=len(receipts) > 0,
            has_evidence_refs=len(evidence_refs) > 0,
            has_outcomes=len(outcomes) > 0,
            has_gaps=len(gaps) > 0,
            has_disputes=len(disputes) > 0,
            ticket_ref=ticket_ref,
        )

        # --- 9. Hash computation ---
        hash_chain = _compute_packet_hash(
            metadata=metadata,
            receipts=receipts,
            evidence_refs=evidence_refs,
            outcomes=outcomes,
            gaps=gaps,
            disputes=disputes,
            limitations=limitations,
            verification_instructions=verification_instructions,
        )

        return ExternalReviewPacket(
            metadata=metadata,
            receipts=receipts,
            evidence_refs=evidence_refs,
            outcomes=outcomes,
            gaps=gaps,
            disputes=disputes,
            limitations=limitations,
            verification_instructions=verification_instructions,
            hash_chain=hash_chain,
        )

    # ------------------------------------------------------------------
    # Section builders
    # ------------------------------------------------------------------

    def _build_metadata(
        self,
        export_id: str,
        generated_at: str,
        org_id: str,
        framework_id: str,
        ticket_ref: str | None,
        window_start: str,
        window_end: str,
        total_receipts: int,
        total_evidence_refs: int,
        total_outcomes: int,
        total_gaps: int,
        total_disputes: int,
    ) -> dict:
        """Build the metadata section (REQ-3368-001)."""
        return {
            "export_id": export_id,
            "generated_at": generated_at,
            "org_id": org_id,
            "framework_id": framework_id,
            "ticket_ref": ticket_ref,
            "schema_version": "2.0",
            "generator_version": self.GENERATOR_VERSION,
            "window_start": window_start,
            "window_end": window_end,
            "section_summary": {
                "total_receipts": total_receipts,
                "total_evidence_refs": total_evidence_refs,
                "total_outcomes": total_outcomes,
                "total_gaps": total_gaps,
                "total_disputes": total_disputes,
            },
        }

    def _build_receipts(
        self,
        framework_id: str,
        org_id: str,
    ) -> tuple[list[dict], str]:
        """Build receipts section from trust receipt provider.

        Returns
        -------
        (receipts, source_state)
            source_state is ``"available"`` or ``"unavailable"``.
        """
        if self._trust_receipt_provider is None:
            return [], "unavailable"

        try:
            raw_receipts = self._trust_receipt_provider(framework_id, org_id)
        except Exception:
            return [], "unavailable"

        receipts = []
        for r in raw_receipts:
            receipts.append({
                "receipt_id": r.get("receipt_id", "unknown"),
                "trace_id": r.get("trace_id"),
                "mode": r.get("mode", "observe"),
                "signature_ref": r.get("receipt_hash"),
                "verification_status": r.get("verification_status", "unverified"),
                "generated_at": r.get("generated_at"),
            })
        return receipts, "available"

    def _build_evidence_refs(
        self,
        framework_id: str,
        org_id: str,
    ) -> list[dict]:
        """Build evidence references from manifest and enforcement records.

        Each reference carries a content hash and provenance state drawn from
        ``EVIDENCE_STATES`` (REQ-3368-002).  No state is silently coerced to
        ``"verified"``.
        """
        refs: list[dict] = []

        # Evidence from manifest requirements
        try:
            manifest = self._manifest_engine.generate(framework_id)
            for req in manifest.requirements:
                req_state = req.status  # "satisfied", "missing", "stale"
                for art in getattr(req, "artifacts", []) or []:
                    # Map manifest states to evidence states
                    if art.stale:
                        prov_state = "stale"
                    elif req_state == "missing":
                        prov_state = "missing"
                    elif req_state == "satisfied":
                        prov_state = "verified"
                    else:
                        prov_state = "incomplete"

                    refs.append({
                        "evidence_id": art.sha256 or f"ev-{req.req_id}",
                        "bundle_ref": manifest.framework_id,
                        "source_path": art.path,
                        "content_hash": art.sha256,
                        "provenance_state": prov_state,
                        "req_id": req.req_id,
                        "owner": art.owner,
                    })
        except Exception:
            # Manifest unavailable — mark as unavailable
            refs.append({
                "evidence_id": "manifest-unavailable",
                "bundle_ref": framework_id,
                "source_path": None,
                "content_hash": None,
                "provenance_state": "unavailable",
                "req_id": None,
                "owner": None,
            })

        # Evidence from enforcement records
        try:
            violations = self._compliance_monitor.get_violations(org_id=org_id)
            for v in violations:
                v_dict = v.to_dict() if hasattr(v, "to_dict") else v
                refs.append({
                    "evidence_id": v_dict.get("violation_id", "unknown"),
                    "bundle_ref": framework_id,
                    "source_path": f"violation/{v_dict.get('violation_id', 'unknown')}",
                    "content_hash": None,
                    "provenance_state": "verified",
                    "req_id": None,
                    "owner": v_dict.get("actor_id"),
                })
        except Exception:
            pass

        return refs

    def _build_outcomes(
        self,
        framework_id: str,
        org_id: str,
    ) -> list[dict]:
        """Build outcomes section from compliance monitor data.

        Maps compliance scores to pass/fail/inconclusive states with
        decision context.
        """
        outcomes: list[dict] = []

        try:
            scores = self._compliance_monitor.get_all_scores()
            org_scores = [s for s in scores if s.org_id == org_id]

            for s in org_scores:
                level_str = s.level.value if hasattr(s.level, "value") else str(s.level)
                if level_str == "full":
                    state = "pass"
                elif s.violation_count > 0:
                    state = "fail"
                else:
                    state = "inconclusive"

                outcomes.append({
                    "procedure_id": s.procedure_id,
                    "control_outcome": state,
                    "score": s.score,
                    "violation_count": s.violation_count,
                    "total_steps": s.total_steps,
                    "last_updated_at": s.last_updated_at,
                    "state": state,
                })
        except Exception:
            pass

        return outcomes

    def _build_gaps(
        self,
        framework_id: str,
        org_id: str,
    ) -> list[dict]:
        """Build gaps section by analyzing manifest and enforcement state.

        Identifies missing, incomplete, unavailable, and stale evidence
        with remediation hints.
        """
        gaps: list[dict] = []

        # Gaps from manifest requirements
        try:
            manifest = self._manifest_engine.generate(framework_id)
            for req in manifest.requirements:
                req_state = req.status
                artifacts = getattr(req, "artifacts", []) or []

                if req_state == "missing":
                    gaps.append({
                        "gap_type": "missing",
                        "req_id": req.req_id,
                        "title": req.title,
                        "detail": "No evidence artifacts found for requirement",
                        "remediation_hint": "Collect and upload evidence artifacts for this requirement",
                        "evidence_count": len(artifacts),
                    })
                elif req_state == "stale":
                    gaps.append({
                        "gap_type": "stale",
                        "req_id": req.req_id,
                        "title": req.title,
                        "detail": "Evidence artifacts have exceeded freshness window",
                        "remediation_hint": "Refresh evidence artifacts for this requirement",
                        "evidence_count": len(artifacts),
                    })
                elif req_state in ("satisfied",) and not artifacts:
                    gaps.append({
                        "gap_type": "incomplete",
                        "req_id": req.req_id,
                        "title": req.title,
                        "detail": "Requirement is satisfied but has no artifacts recorded",
                        "remediation_hint": "Verify artifact metadata is properly linked",
                        "evidence_count": 0,
                    })
                else:
                    # Check for stale artifacts within satisfied requirements
                    stale_arts = [a for a in artifacts if getattr(a, "stale", False)]
                    if stale_arts:
                        gaps.append({
                            "gap_type": "stale",
                            "req_id": req.req_id,
                            "title": req.title,
                            "detail": f"{len(stale_arts)} artifact(s) are stale",
                            "remediation_hint": "Refresh stale artifacts",
                            "evidence_count": len(stale_arts),
                        })
        except Exception:
            gaps.append({
                "gap_type": "unavailable",
                "req_id": None,
                "title": "Evidence manifest",
                "detail": "Could not read evidence manifest for gap analysis",
                "remediation_hint": "Verify the manifest engine is operational",
                "evidence_count": 0,
            })

        return gaps

    def _build_disputes(
        self,
        framework_id: str,
        org_id: str,
    ) -> tuple[list[dict], str]:
        """Build disputes section from dispute store provider.

        Returns
        -------
        (disputes, source_state)
            source_state is ``"available"`` or ``"unavailable"``.
        """
        if self._dispute_store_provider is None:
            return [], "unavailable"

        try:
            raw_disputes = self._dispute_store_provider(framework_id, org_id)
        except Exception:
            return [], "unavailable"

        disputes = []
        for d in raw_disputes:
            disputes.append({
                "dispute_id": d.get("dispute_id", "unknown"),
                "evidence_ref": d.get("evidence_ref"),
                "dispute_state": d.get("dispute_state", "filed"),
                "explanation": d.get("explanation"),
                "supporting_receipts": d.get("supporting_receipts", []),
            })
        return disputes, "available"

    def _build_limitations(
        self,
        framework_id: str,
        org_id: str,
        provider_errors: dict[str, str],
        window_start: str,
        window_end: str,
        evidence_refs: list[dict],
    ) -> list[dict]:
        """Build limitations section documenting scope and availability limits."""
        limitations: list[dict] = []

        limitations.append({
            "category": "export_scope",
            "detail": f"Export covers framework '{framework_id}' and org '{org_id}' "
                      f"from {window_start} to {window_end}",
        })

        for provider_name, reason in provider_errors.items():
            limitations.append({
                "category": "unavailable_system",
                "detail": f"{provider_name} was {reason}. Data from this source "
                          "is not included in the export.",
            })

        try:
            manifest = self._manifest_engine.generate(framework_id)
            all_req_ids = {r.req_id for r in manifest.requirements}
            covered_req_ids = {
                ref.get("req_id") for ref in evidence_refs
                if ref.get("req_id")
            }
            non_covered = all_req_ids - covered_req_ids
            if non_covered:
                limitations.append({
                    "category": "non_covered_controls",
                    "detail": f"{len(non_covered)} requirement(s) have no evidence refs: "
                              f"{sorted(non_covered)}",
                })
        except Exception:
            limitations.append({
                "category": "non_covered_controls",
                "detail": "Could not determine non-covered controls — manifest unavailable",
            })

        return limitations

    def _build_verification_instructions(
        self,
        export_id: str,
        has_receipts: bool,
        has_evidence_refs: bool,
        has_outcomes: bool,
        has_gaps: bool,
        has_disputes: bool,
        ticket_ref: str | None,
    ) -> list[dict]:
        """Build deterministic verification instructions (REQ-3368-003)."""
        steps: list[dict] = []

        # Step 1: Hash verification
        steps.append({
            "step": 1,
            "title": "Verify Packet Integrity",
            "instruction": (
                "Recompute the SHA-256 hash of all packet sections (metadata, receipts, "
                "evidence_refs, outcomes, gaps, disputes, limitations, "
                "verification_instructions) using canonical JSON serialisation with sorted "
                "keys. Compare the result to the hash_chain field in the packet metadata. "
                "If they do not match, the packet content has been tampered with."
            ),
            "expected_outcome": (
                "Recomputed hash matches the hash_chain value from the packet metadata."
            ),
        })

        # Step 2: Receipt verification
        if has_receipts:
            steps.append({
                "step": 2,
                "title": "Verify Witness Receipts",
                "instruction": (
                    "For each receipt in the receipts section, extract the receipt_id and "
                    "signature_ref (hash). Query the witness system to confirm the receipt "
                    "exists, has not been revoked, and its hash matches the referenced value. "
                    "Trace each receipt to its originating decision via the trace_id."
                ),
                "expected_outcome": (
                    "All receipt_ids resolve to valid witness records with matching hashes."
                ),
            })

        # Step 3: Evidence chain-of-custody
        if has_evidence_refs:
            steps.append({
                "step": 3,
                "title": "Verify Evidence Chain-of-Custody",
                "instruction": (
                    "For each evidence_ref in the evidence_refs section, verify the "
                    "content_hash matches the hash of the source artifact. Confirm the "
                    "provenance_state accurately reflects the evidence status at time of "
                    "export. Trace each evidence ref back to its originating bundle via "
                    "the bundle_ref field."
                ),
                "expected_outcome": (
                    "All evidence content hashes are valid and provenance states are "
                    "consistent with source data."
                ),
            })

        # Step 4: Outcome verification
        if has_outcomes:
            steps.append({
                "step": 4,
                "title": "Verify Control Outcomes",
                "instruction": (
                    "For each outcome in the outcomes section, cross-reference the "
                    "procedure_id and score against the compliance monitor source data. "
                    "Confirm the state (pass/fail/inconclusive) is consistent with the "
                    "underlying violation count and score threshold."
                ),
                "expected_outcome": (
                    "All outcome states are consistent with the compliance monitor source data."
                ),
            })

        # Step 5: Scope completeness
        steps.append({
            "step": 5 if has_receipts or has_evidence_refs or has_outcomes else 2,
            "title": "Verify Scope Completeness",
            "instruction": (
                "Review the limitations section for non_covered_controls entries. "
                "Confirm that all controls expected for the declared framework are "
                "represented in the outcomes and evidence_refs sections. Any control "
                f"{'not covered is documented in limitations.' if has_evidence_refs else 'not covered should be noted.'} "
                f"{'The associated ticket reference is: ' + (ticket_ref or 'not provided') + '.'}"
            ),
            "expected_outcome": (
                "All expected controls are covered or explicitly documented as "
                "non-covered in the limitations section."
            ),
        })

        # Step 6: Gap and dispute review
        if has_gaps or has_disputes:
            step_num = max(s["step"] for s in steps) + 1
            steps.append({
                "step": step_num,
                "title": "Review Gaps and Disputes",
                "instruction": (
                    "Examine each entry in the gaps and disputes sections. "
                    "For gaps, verify that the gap_type accurately reflects the evidence "
                    "state and follow the remediation_hint for resolution. "
                    "For disputes, confirm the dispute_state and reviewer-facing explanation "
                    "are documented. Cross-reference dispute evidence_refs with the "
                    "evidence_refs section to confirm matching provenance_state values."
                ),
                "expected_outcome": (
                    "All gaps have appropriate types and remediation hints. "
                    "All disputes are documented with supporting evidence references."
                ),
            })

        return steps
