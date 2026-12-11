"""Evidence bundle packager — WQ-UNI-3236 (MOCK-BR-002 §1).

EvidenceBundleExporter orchestrates the assembly of audit-ready evidence
bundles from existing compliance data sources:

  1. EvidenceManifest (from ManifestEngine) — control attestations
  2. ComplianceMonitor — enforcement records
  3. ExecutiveSummaryGenerator — compliance snapshots (optional)

CBOM integration is supported via the optional `cbom_provider` callback.
When CBOM data is absent, bundles are produced without enrichment (graceful degradation).
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from src.protocols.runtime.compliance.evidence_manifest.manifest import ManifestEngine
from src.protocols.runtime.reporting.evidence_packager.bundle_schema import (
    EvidenceBundle,
    _compute_bundle_hash,
    _categorize_receipts_by_mode,
    build_integrity_posture,
    build_tca_summary,
    validate_mode_split,
)

try:
    from src.protocols.runtime.reporting.remediation.remediation_section_builder import (
        build_remediation_sections,
    )
    _REMEDIATION_AVAILABLE = True
except ImportError:
    build_remediation_sections = None  # type: ignore
    _REMEDIATION_AVAILABLE = False


class EvidenceBundleExporter:
    """Assembles audit-ready evidence bundles from runtime data sources.

    Usage::

        exporter = EvidenceBundleExporter(
            manifest_engine=ManifestEngine(),
            compliance_monitor=compliance_monitor,
            executive_summary_gen=executive_summary_generator,
        )
        bundle = exporter.export("SOC2_TSC", org_id="org-123")
        bundles = exporter.export_all()
        summary = exporter.export_summary(org_id="org-123")
    """

    def __init__(
        self,
        manifest_engine: ManifestEngine,
        compliance_monitor: Any,
        executive_summary_gen: Any | None = None,
        cbom_provider: Callable[[str, str], list[dict]] | None = None,
        risk_calculator: Any | None = None,
        trust_receipt_provider: Callable[[str, str], list[dict]] | None = None,
    ) -> None:
        """
        Parameters
        ----------
        manifest_engine:
            ManifestEngine for generating evidence manifests per framework.
        compliance_monitor:
            ComplianceMonitor instance for enforcement records and scores.
        executive_summary_gen:
            Optional ExecutiveSummaryGenerator for compliance snapshot.
            If None, bundles are produced without executive summary.
        cbom_provider:
            Optional callback ``(framework_id, org_id) -> list[dict]`` for CBOM
            enrichment. If None, bundles are produced without CBOM data.
            The callback signature matches the future MOCK-BR-001 CBOM API.
        risk_calculator:
            Optional ResidualRiskCalculator. When provided, risk scores are
            injected into the bundle as a ``risk_report`` section. When None,
            bundles are produced without risk data (graceful degradation).
        trust_receipt_provider:
            Optional callback ``(framework_id, org_id) -> list[dict]`` of trust
            receipt dicts (from ``TrustReceipt.for_export()``). Receipts are
            included as reviewable child evidence in the bundle. When None,
            bundles are produced without trust receipt data.
        """
        self._manifest_engine = manifest_engine
        self._compliance_monitor = compliance_monitor
        self._executive_summary_gen = executive_summary_gen
        self._cbom_provider = cbom_provider
        self._risk_calculator = risk_calculator
        self._trust_receipt_provider = trust_receipt_provider

    def export(
        self,
        framework_id: str,
        org_id: str,
        window_days: int = 90,
        remediation_rows: list | None = None,
    ) -> EvidenceBundle:
        """Produce an audit-ready evidence bundle for the given framework and org.

        Parameters
        ----------
        framework_id:
            Compliance framework identifier (e.g. "SOC2_TSC").
        org_id:
            Tenant organisation identifier.
        window_days:
            Reporting window in days (default 90).

        Returns
        -------
        EvidenceBundle
            Fully populated evidence bundle with hash chain.
        """
        bundle_id = str(uuid.uuid4())
        generated_at = datetime.now(timezone.utc).isoformat()
        window_end = datetime.now(timezone.utc).isoformat()
        window_start = (datetime.now(timezone.utc) - timedelta(days=window_days)).isoformat()

        audit_trail: list[dict] = []

        # 1. Evidence manifest (control attestations)
        manifest = self._manifest_engine.generate(framework_id)
        manifest_dict = manifest.to_export_dict()
        manifest_dict["framework_label"] = framework_id.replace("_", " ")
        audit_trail.append({
            "event": "manifest_included",
            "framework_id": framework_id,
            "requirements": len(manifest.requirements),
            "satisfied": manifest.satisfied_count,
            "timestamp": generated_at,
        })

        # 2. Enforcement records from compliance monitor
        violations = self._compliance_monitor.get_violations(org_id=org_id)
        enforcement_records = [v.to_dict() for v in violations]
        audit_trail.append({
            "event": "enforcement_records_included",
            "count": len(enforcement_records),
            "timestamp": generated_at,
        })

        # 3. Risk register (compliance scores)
        scores = self._compliance_monitor.get_all_scores()
        risk_register = [
            {
                "org_id": s.org_id,
                "procedure_id": s.procedure_id,
                "score": s.score,
                "level": s.level.value if hasattr(s.level, "value") else str(s.level),
                "violation_count": s.violation_count,
                "total_steps": s.total_steps,
                "last_updated_at": s.last_updated_at,
            }
            for s in scores
            if s.org_id == org_id
        ]
        audit_trail.append({
            "event": "risk_register_included",
            "procedure_count": len(risk_register),
            "timestamp": generated_at,
        })

        # 4. Executive summary (optional)
        executive_summary: dict | None = None
        if self._executive_summary_gen is not None:
            try:
                # ExecutiveSummaryGenerator requires scope + 4 report objects.
                # If the caller provided the generator, we attempt to produce
                # a summary from the generator's default path. If data is
                # unavailable, we gracefully degrade (summary stays None).
                scope_cls = _get_tenant_scope_class()
                if scope_cls:
                    scope = scope_cls(
                        org_id=org_id,
                        region="US",
                        jurisdiction="US",
                    )
                    # Check if the generator has a simpler path
                    if hasattr(self._executive_summary_gen, "generate_from_monitor"):
                        report = self._executive_summary_gen.generate_from_monitor(
                            scope=scope,
                            compliance_monitor=self._compliance_monitor,
                        )
                        executive_summary = _report_to_dict(report)
                    elif hasattr(self._executive_summary_gen, "report_id"):
                        # The generator is actually an ExecutiveSummaryReport already
                        executive_summary = _report_to_dict(self._executive_summary_gen)
                    # Otherwise, skip — we don't have the full WQ-UNI-222 data
            except Exception:
                pass

        if executive_summary:
            audit_trail.append({
                "event": "executive_summary_included",
                "timestamp": generated_at,
            })
        else:
            audit_trail.append({
                "event": "executive_summary_skipped",
                "reason": "data_unavailable",
                "timestamp": generated_at,
            })

        # 5. CBOM enrichment (optional, graceful degradation)
        cbom_data: list[dict] = []
        if self._cbom_provider is not None:
            try:
                cbom_data = self._cbom_provider(framework_id, org_id)
                audit_trail.append({
                    "event": "cbom_enrichment_included",
                    "count": len(cbom_data),
                    "timestamp": generated_at,
                })
            except Exception:
                audit_trail.append({
                    "event": "cbom_enrichment_skipped",
                    "reason": "provider_failed",
                    "timestamp": generated_at,
                })
        else:
            audit_trail.append({
                "event": "cbom_enrichment_skipped",
                "reason": "no_provider_configured",
                "timestamp": generated_at,
            })

        # 5b. Risk report injection (optional, graceful degradation)
        risk_report_data: list[dict] = []
        if self._risk_calculator is not None:
            try:
                risk_scores = self._risk_calculator.compute_by_framework(framework_id)
                risk_report_data = [s.to_dict() for s in risk_scores]
                audit_trail.append({
                    "event": "risk_report_included",
                    "score_count": len(risk_report_data),
                    "timestamp": generated_at,
                })
            except Exception:
                audit_trail.append({
                    "event": "risk_report_skipped",
                    "reason": "calculator_failed",
                    "timestamp": generated_at,
                })
        else:
            audit_trail.append({
                "event": "risk_report_skipped",
                "reason": "no_calculator_configured",
                "timestamp": generated_at,
            })

        # 5c. Trust receipt enrichment (optional, graceful degradation)
        trust_receipts: list[dict] = []
        if self._trust_receipt_provider is not None:
            try:
                trust_receipts = self._trust_receipt_provider(framework_id, org_id)
                audit_trail.append({
                    "event": "trust_receipts_included",
                    "count": len(trust_receipts),
                    "timestamp": generated_at,
                })
            except Exception:
                audit_trail.append({
                    "event": "trust_receipts_skipped",
                    "reason": "provider_failed",
                    "timestamp": generated_at,
                })
        else:
            audit_trail.append({
                "event": "trust_receipts_skipped",
                "reason": "no_provider_configured",
                "timestamp": generated_at,
            })

        # 5d. WQ-UNI-3340: validate mode split + categorize by mode
        evaluated_not_enforced: list[dict] = []
        warn_controls: list[dict] = []
        if trust_receipts:
            validate_mode_split(trust_receipts)
            observe_recs, warn_recs, _gate_recs = _categorize_receipts_by_mode(
                trust_receipts
            )
            evaluated_not_enforced = observe_recs
            warn_controls = warn_recs
            if evaluated_not_enforced:
                audit_trail.append({
                    "event": "evaluated_not_enforced_separated",
                    "count": len(evaluated_not_enforced),
                    "timestamp": generated_at,
                })
            if warn_controls:
                audit_trail.append({
                    "event": "warn_controls_separated",
                    "count": len(warn_controls),
                    "timestamp": generated_at,
                })

        # 5e. Integrity posture and T/C/A summary (WQ-UNI-3334)
        integrity_posture = build_integrity_posture(
            trust_receipts=trust_receipts,
            audit_trail=audit_trail,
        )
        tca_summary = build_tca_summary(
            trust_receipts=trust_receipts,
        )

        # 5f. Remediation section (WQ-VIO-101)
        remediation_section: list[dict] = []
        if remediation_rows is not None and _REMEDIATION_AVAILABLE:
            try:
                sections = build_remediation_sections(remediation_rows)
                remediation_section = [
                    {
                        "heading": s.heading,
                        "content": s.content,
                        "list_items": s.list_items if hasattr(s, "list_items") else None,
                    }
                    for s in sections
                ]
                audit_trail.append({
                    "event": "remediation_section_included",
                    "section_count": len(remediation_section),
                    "timestamp": generated_at,
                })
            except Exception:
                audit_trail.append({
                    "event": "remediation_section_failed",
                    "reason": "build_failed",
                    "timestamp": generated_at,
                })
        elif remediation_rows is not None and not _REMEDIATION_AVAILABLE:
            audit_trail.append({
                "event": "remediation_section_skipped",
                "reason": "remediation_module_unavailable",
                "timestamp": generated_at,
            })

        # 6. Assemble enforcement records with risk register, CBOM, and risk report
        enriched_records = enforcement_records
        if risk_register:
            enriched_records = enforcement_records + [
                {
                    "section": "risk_register",
                    "entries": risk_register,
                }
            ]
        if cbom_data:
            enriched_records.append({
                "section": "cbom_inventory",
                "entries": cbom_data,
            })
        if risk_report_data:
            enriched_records.append({
                "section": "risk_report",
                "entries": risk_report_data,
            })

        # 7. Compute hash chain (includes posture, remediation when present)
        hash_chain = _compute_bundle_hash(
            bundle_id=bundle_id,
            generated_at=generated_at,
            org_id=org_id,
            framework_id=framework_id,
            window_start=window_start,
            window_end=window_end,
            manifest=manifest_dict,
            enforcement_records=enriched_records,
            executive_summary=executive_summary,
            audit_trail=audit_trail,
            trust_receipts=trust_receipts,
            integrity_posture=integrity_posture,
            tca_summary=tca_summary,
            evaluated_not_enforced=evaluated_not_enforced,
            warn_controls=warn_controls,
            remediation_section=remediation_section,
        )

        return EvidenceBundle(
            bundle_id=bundle_id,
            generated_at=generated_at,
            org_id=org_id,
            framework_id=framework_id,
            window_start=window_start,
            window_end=window_end,
            manifest=manifest_dict,
            enforcement_records=enriched_records,
            executive_summary=executive_summary,
            audit_trail=audit_trail,
            trust_receipts=trust_receipts,
            integrity_posture=integrity_posture,
            tca_summary=tca_summary,
            evaluated_not_enforced=evaluated_not_enforced,
            warn_controls=warn_controls,
            remediation_section=remediation_section,
            hash_chain=hash_chain,
        )

    def export_all(self) -> list[EvidenceBundle]:
        """Export bundles for all supported frameworks.

        Returns
        -------
        list[EvidenceBundle]
            One bundle per supported framework, using a default org_id derived
            from the compliance monitor data if available.
        """
        frameworks = self._manifest_engine.supported_frameworks()
        # Derive org_id from compliance monitor scores
        org_id = "unknown"
        try:
            scores = self._compliance_monitor.get_all_scores()
            if scores:
                org_id = scores[0].org_id
        except Exception:
            pass

        return [self.export(fw, org_id=org_id) for fw in frameworks]

    def export_summary(self, org_id: str) -> EvidenceBundle:
        """Export an executive overview bundle.

        Produces a single bundle covering all frameworks, with emphasis on
        the compliance posture summary rather than per-requirement details.

        Parameters
        ----------
        org_id:
            Tenant organisation identifier.
        """
        frameworks = self._manifest_engine.supported_frameworks()
        bundle_id = str(uuid.uuid4())
        generated_at = datetime.now(timezone.utc).isoformat()
        window_end = datetime.now(timezone.utc).isoformat()
        window_start = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat()

        audit_trail: list[dict] = []

        # Collect manifests for all frameworks
        framework_manifests: list[dict] = []
        for fw in frameworks:
            try:
                manifest = self._manifest_engine.generate(fw)
                framework_manifests.append(manifest.to_export_dict())
            except Exception:
                continue

        audit_trail.append({
            "event": "summary_manifests_included",
            "framework_count": len(framework_manifests),
            "timestamp": generated_at,
        })

        # Aggregate scores
        scores = self._compliance_monitor.get_all_scores()
        org_scores = [s for s in scores if s.org_id == org_id]
        risk_summary = {
            "total_procedures": len(org_scores),
            "fully_compliant": sum(
                1 for s in org_scores
                if hasattr(s, "level") and str(s.level) == "full"
            ),
            "total_violations": sum(s.violation_count for s in org_scores),
        }

        audit_trail.append({
            "event": "summary_risk_included",
            "total_violations": risk_summary["total_violations"],
            "timestamp": generated_at,
        })

        # Build a consolidated manifest
        consolidated_manifest = {
            "summary_type": "cross_framework_overview",
            "generated_at": generated_at,
            "frameworks": framework_manifests,
            "risk_summary": risk_summary,
        }

        # Compute hash and posture
        summary_records: list[dict] = []
        integrity_posture = build_integrity_posture(
            trust_receipts=[],
            audit_trail=audit_trail,
        )
        tca_summary = build_tca_summary(trust_receipts=[])
        hash_chain = _compute_bundle_hash(
            bundle_id=bundle_id,
            generated_at=generated_at,
            org_id=org_id,
            framework_id="all",
            window_start=window_start,
            window_end=window_end,
            manifest=consolidated_manifest,
            enforcement_records=summary_records,
            executive_summary=None,
            audit_trail=audit_trail,
            integrity_posture=integrity_posture,
            tca_summary=tca_summary,
        )

        return EvidenceBundle(
            bundle_id=bundle_id,
            generated_at=generated_at,
            org_id=org_id,
            framework_id="all",
            window_start=window_start,
            window_end=window_end,
            manifest=consolidated_manifest,
            enforcement_records=summary_records,
            executive_summary=None,
            audit_trail=audit_trail,
            integrity_posture=integrity_posture,
            tca_summary=tca_summary,
            hash_chain=hash_chain,
        )


def _get_tenant_scope_class():
    """Lazy import of TenantReportScope to avoid circular imports."""
    try:
        from src.protocols.runtime.reporting.schemas import TenantReportScope
        return TenantReportScope
    except ImportError:
        return None


def _report_to_dict(report: Any) -> dict[str, Any] | None:
    """Convert a report dataclass to dict, or return None."""
    if report is None:
        return None
    if hasattr(report, "as_dict"):
        return report.as_dict()
    if hasattr(report, "__dataclass_fields__"):
        from dataclasses import asdict
        return asdict(report)
    if isinstance(report, dict):
        return report
    return None
