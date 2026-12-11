# coding: utf-8
"""
runtime/compliance/brazil/ripd_package_builder.py -- WQ-UNI-213

ANPD-Ready RIPD Package Builder.

Implements on-demand generation of complete, regulator-ready RIPD evidence
packages for submission to ANPD under LGPD Art 38 + ANPD Res 19/2024.

Reuses existing ANPD package infrastructure from anpd_package_builder.py
additively — does not modify AIA modules.

Co-packaging support: A single ANPD package can contain both AIA and RIPD
evidence items for systems that are both high-risk AI (PL-2338/2023) and
LGPD high-risk processing.

Design constraints:
    - Reuse ANPD package infrastructure (evidence_items + manifest + integrity_record)
    - Support co-containment of AIA + RIPD in single package
    - Export JSON and PDF formats
    - SHA256 package integrity record

Regulatory basis:
    - LGPD Art 38 (RIPD mandatory)
    - ANPD Resolution 19/2024 (RIPD content and format)
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
import uuid
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.protocols.runtime.compliance.brazil.ripd_schema import (
    RIPDReport,
    RIPDPackage,
)


# ---------------------------------------------------------------------------
# Default paths
# ---------------------------------------------------------------------------

_DEFAULT_PACKAGE_OUTPUT_DIR = "runtime_state/anpd_packages"
_DEFAULT_RIPD_ARTIFACTS_DIR = "runtime_state/ripd_artifacts"


# ---------------------------------------------------------------------------
# Package Builder
# ---------------------------------------------------------------------------


class RIPDPackageBuilder:
    """
    ANPD-Ready RIPD Package Builder.

    Assembles RIPD reports into ANPD-submission-ready packages following
    the same pattern as the AIA package builder.

    Usage::

        from src.protocols.runtime.compliance.brazil.ripd_package_builder import RIPDPackageBuilder
        from src.protocols.runtime.compliance.brazil.ripd_engine import RIPDWorkflowEngine

        engine = RIPDWorkflowEngine(
            system_id="hr-system-001",
            system_name="HR Analytics System",
            dpo_name="Maria Santos",
            dpo_contact="dpo@example.com",
        )
        # ... populate engine with data flows, risks, mitigations ...

        builder = RIPDPackageBuilder()
        report = engine.get_report()
        package = builder.assemble(
            ripd_report=report,
            assembled_by="system",
        )

        # Export package
        json_path = builder.export_json(report, "/tmp")
        pdf_path = builder.export_pdf(report, "/tmp")

    Co-packaging with AIA::

        builder = RIPDPackageBuilder()
        package = builder.assemble(
            ripd_report=ripd_report,
            aia_report_ref="aia-hr-system-001-2026",
            assembled_by="system",
        )

    Thread-safe: internal state protected by reentrant lock.
    """

    # Package validity period (1 year from assembly)
    _PACKAGE_VALIDITY_PERIOD = timedelta(days=365)

    # Default regulatory framework
    _DEFAULT_REGULATORY_FRAMEWORK = "LGPD"

    def __init__(
        self,
        output_dir: str = _DEFAULT_PACKAGE_OUTPUT_DIR,
        artifacts_dir: str = _DEFAULT_RIPD_ARTIFACTS_DIR,
    ) -> None:
        """
        Initialize the RIPD package builder.

        Args:
            output_dir: Directory for exported packages.
            artifacts_dir: Directory for embedded artifacts.
        """
        self._lock = threading.RLock()
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)

        self._artifacts_dir = Path(artifacts_dir)
        self._artifacts_dir.mkdir(parents=True, exist_ok=True)

        # In-memory package store
        self._packages: Dict[str, RIPDPackage] = {}

    def assemble(
        self,
        ripd_report: RIPDReport,
        aia_report_ref: Optional[str] = None,
        assembled_by: str = "system",
    ) -> RIPDPackage:
        """
        Assemble RIPD report into ANPD package.

        Args:
            ripd_report: The RIPDReport to package.
            aia_report_ref: Optional AIA report reference for co-packaging.
            assembled_by: Actor/system assembling the package.

        Returns:
            RIPDPackage ready for export and submission.
        """
        assembled_at = datetime.now(timezone.utc)
        validity_until = assembled_at + self._PACKAGE_VALIDITY_PERIOD

        # Generate package ID
        package_id = self._generate_package_id(ripd_report.ripd_id, assembled_at)

        # Determine package type
        package_type = self._determine_package_type(ripd_report.report_type)

        # Build evidence items
        evidence_items = self._build_evidence_items(
            ripd_report=ripd_report,
            assembled_at=assembled_at,
        )

        # Build manifest
        manifest = self._build_manifest(
            package_id=package_id,
            evidence_items=evidence_items,
            assembled_at=assembled_at,
        )

        # Build integrity record
        integrity_record = self._build_integrity_record(
            package_id=package_id,
            ripd_report=ripd_report,
            evidence_items=evidence_items,
            manifest=manifest,
            verified_at=assembled_at,
            verified_by=assembled_by,
        )

        # Compute risk classification summary
        risk_classification = self._compute_risk_classification(ripd_report)

        # Determine status
        status = "ready_for_submit" if ripd_report.dpo_approved else "draft"

        package = RIPDPackage(
            package_id=package_id,
            ripd_id=ripd_report.ripd_id,
            package_type=package_type,
            status=status,
            system_id=ripd_report.system_id,
            system_name=ripd_report.system_name,
            regulatory_framework=self._DEFAULT_REGULATORY_FRAMEWORK,
            lgpd_compliance=True,
            risk_classification=risk_classification,
            aia_report_ref=aia_report_ref,
            evidence_items=tuple(evidence_items),
            manifest=manifest,
            integrity_record=integrity_record,
            assembled_at=assembled_at.isoformat(),
            assembled_by=assembled_by,
            validity_until=validity_until.isoformat(),
            export_paths=(),
        )

        with self._lock:
            self._packages[package_id] = package

        return package

    def export_json(
        self,
        ripd_report: RIPDReport,
        output_dir: Optional[str] = None,
        assembled_by: str = "system",
    ) -> str:
        """
        Export RIPD report to JSON format.

        Args:
            ripd_report: The RIPDReport to export.
            output_dir: Output directory (defaults to configured output_dir).
            assembled_by: Actor performing export.

        Returns:
            Path to exported JSON file.
        """
        if output_dir is None:
            output_dir = str(self._output_dir)
        else:
            output_dir = str(Path(output_dir))
            Path(output_dir).mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        base_name = f"ripd_{ripd_report.system_id}_{timestamp}"
        file_path = os.path.join(output_dir, f"{base_name}.json")

        # Assemble the package
        package = self.assemble(ripd_report, assembled_by=assembled_by)

        # Serialize
        export_data = package.to_dict()
        export_data["ripd_report"] = ripd_report.to_dict()

        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(export_data, f, indent=2, ensure_ascii=False)

        # Update package with export path
        with self._lock:
            self._packages[package.package_id] = RIPDPackage(
                package_id=package.package_id,
                ripd_id=package.ripd_id,
                package_type=package.package_type,
                status=package.status,
                system_id=package.system_id,
                system_name=package.system_name,
                regulatory_framework=package.regulatory_framework,
                lgpd_compliance=package.lgpd_compliance,
                risk_classification=package.risk_classification,
                aia_report_ref=package.aia_report_ref,
                evidence_items=package.evidence_items,
                manifest=package.manifest,
                integrity_record=package.integrity_record,
                assembled_at=package.assembled_at,
                assembled_by=package.assembled_by,
                validity_until=package.validity_until,
                export_paths=package.export_paths + (file_path,),
            )

        return file_path

    def export_pdf(
        self,
        ripd_report: RIPDReport,
        output_dir: Optional[str] = None,
        assembled_by: str = "system",
    ) -> str:
        """
        Export RIPD report to PDF format.

        Note: This generates a structured text file with .pdf extension.
        For production use, integrate with a PDF generation library.

        Args:
            ripd_report: The RIPDReport to export.
            output_dir: Output directory (defaults to configured output_dir).
            assembled_by: Actor performing export.

        Returns:
            Path to exported PDF file.
        """
        if output_dir is None:
            output_dir = str(self._output_dir)
        else:
            output_dir = str(Path(output_dir))
            Path(output_dir).mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        base_name = f"ripd_{ripd_report.system_id}_{timestamp}"
        file_path = os.path.join(output_dir, f"{base_name}.pdf")

        content = self._generate_pdf_content(ripd_report)

        with open(file_path, "w", encoding="utf-8") as f:
            f.write(content)

        return file_path

    def get_package(self, package_id: str) -> Optional[RIPDPackage]:
        """Get package by ID."""
        with self._lock:
            return self._packages.get(package_id)

    def list_packages(
        self,
        system_id: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[RIPDPackage]:
        """
        List packages, optionally filtered.

        Args:
            system_id: Filter by system ID.
            status: Filter by status.

        Returns:
            List of matching RIPDPackage objects.
        """
        with self._lock:
            packages = list(self._packages.values())

        if system_id:
            packages = [p for p in packages if p.system_id == system_id]

        if status:
            packages = [p for p in packages if p.status == status]

        return sorted(packages, key=lambda p: p.assembled_at, reverse=True)

    # -------------------------------------------------------------------------
    # Private: Package assembly helpers
    # -------------------------------------------------------------------------

    def _determine_package_type(self, report_type) -> str:
        """Determine package type from report type."""
        type_map = {
            "initial": "ripd_initial",
            "annual_review": "ripd_annual",
            "material_change": "ripd_material_change",
            "anpd_requested": "ripd_anpd_requested",
        }
        return type_map.get(report_type.value, "ripd_initial")

    def _build_evidence_items(
        self,
        ripd_report: RIPDReport,
        assembled_at: datetime,
    ) -> List[dict]:
        """Build evidence items from RIPD report."""
        evidence_items = []
        validity_start = assembled_at.isoformat()
        validity_end = (assembled_at + self._PACKAGE_VALIDITY_PERIOD).isoformat()

        # 1. RIPD Report evidence
        ripd_content = json.dumps(ripd_report.to_dict()).encode()
        ripd_hash = hashlib.sha256(ripd_content).hexdigest()

        ripd_evidence = {
            "evidence_id": f"evid-{uuid.uuid4().hex[:12]}",
            "evidence_type": "ripd_report",
            "title": f"LGPD RIPD - {ripd_report.system_name}",
            "description": (
                f"Relatório de Impacto à Proteção de Dados Pessoais "
                f"(RIPD ID: {ripd_report.ripd_id})"
            ),
            "sensitivity": "regulatory_only",
            "content_hash": ripd_hash,
            "content_ref": f"ripd:{ripd_report.ripd_id}",
            "generated_at": ripd_report.assessed_at,
            "validity_start": validity_start,
            "validity_end": validity_end,
            "source_system": "RIPDWorkflowEngine",
            "regulatory_refs": list(ripd_report.lgpd_articles_applicable),
        }
        evidence_items.append(ripd_evidence)

        # 2. Risk Register evidence
        if ripd_report.risks:
            risk_content = json.dumps([r.to_dict() for r in ripd_report.risks]).encode()
            risk_hash = hashlib.sha256(risk_content).hexdigest()

            risk_evidence = {
                "evidence_id": f"evid-{uuid.uuid4().hex[:12]}",
                "evidence_type": "risk_register",
                "title": f"Risk Register - {ripd_report.system_name}",
                "description": (
                    f"LGPD Art 38 III risk register with "
                    f"{len(ripd_report.risks)} identified risks"
                ),
                "sensitivity": "regulatory_only",
                "content_hash": risk_hash,
                "content_ref": f"risks:{ripd_report.ripd_id}",
                "generated_at": assembled_at.isoformat(),
                "validity_start": validity_start,
                "validity_end": validity_end,
                "source_system": "RIPDWorkflowEngine",
                "regulatory_refs": ["LGPD Art. 38", "ANPD Res 19/2024"],
            }
            evidence_items.append(risk_evidence)

        # 3. Data Flow evidence
        if ripd_report.data_flows:
            flow_content = json.dumps([df.to_dict() for df in ripd_report.data_flows]).encode()
            flow_hash = hashlib.sha256(flow_content).hexdigest()

            flow_evidence = {
                "evidence_id": f"evid-{uuid.uuid4().hex[:12]}",
                "evidence_type": "data_flow_diagram",
                "title": f"Data Flow Mapping - {ripd_report.system_name}",
                "description": (
                    f"LGPD Art 38 I–II data flow mapping with "
                    f"{len(ripd_report.data_flows)} operations"
                ),
                "sensitivity": "regulatory_only",
                "content_hash": flow_hash,
                "content_ref": f"flows:{ripd_report.ripd_id}",
                "generated_at": assembled_at.isoformat(),
                "validity_start": validity_start,
                "validity_end": validity_end,
                "source_system": "RIPDWorkflowEngine",
                "regulatory_refs": ["LGPD Art. 38", "LGPD Art. 7"],
            }
            evidence_items.append(flow_evidence)

        # 4. DPO Sign-off evidence
        if ripd_report.dpo_reviewed_at:
            signoff_content = json.dumps({
                "dpo_reviewed_at": ripd_report.dpo_reviewed_at,
                "dpo_approved": ripd_report.dpo_approved,
                "dpo_statement": ripd_report.dpo_statement,
            }).encode()
            signoff_hash = hashlib.sha256(signoff_content).hexdigest()

            signoff_evidence = {
                "evidence_id": f"evid-{uuid.uuid4().hex[:12]}",
                "evidence_type": "dpo_signoff",
                "title": f"DPO Sign-off - {ripd_report.system_name}",
                "description": (
                    f"Data Protection Officer approval record "
                    f"(reviewed: {ripd_report.dpo_reviewed_at})"
                ),
                "sensitivity": "confidential",
                "content_hash": signoff_hash,
                "content_ref": f"signoff:{ripd_report.ripd_id}",
                "generated_at": ripd_report.dpo_reviewed_at,
                "validity_start": validity_start,
                "validity_end": validity_end,
                "source_system": "RIPDWorkflowEngine",
                "regulatory_refs": ["LGPD Art. 38", "ANPD Res 19/2024"],
            }
            evidence_items.append(signoff_evidence)

        # 5. LGPD Article Citations compilation
        lgpd_refs = list(ripd_report.lgpd_articles_applicable)
        for risk in ripd_report.risks:
            lgpd_refs.extend(risk.lgpd_articles_cited)
        for measure in ripd_report.standalone_measures:
            if measure.lgpd_legal_basis:
                lgpd_refs.append(measure.lgpd_legal_basis)

        lgpd_refs = list(dict.fromkeys(lgpd_refs))  # Deduplicate while preserving order

        citations_content = json.dumps({"lgpd_citations": lgpd_refs}).encode()
        citations_hash = hashlib.sha256(citations_content).hexdigest()

        citations_evidence = {
            "evidence_id": f"evid-{uuid.uuid4().hex[:12]}",
            "evidence_type": "lgpd_article_citations",
            "title": f"LGPD Article Citations - {ripd_report.system_name}",
            "description": "Compilation of all LGPD article citations in RIPD",
            "sensitivity": "regulatory_only",
            "content_hash": citations_hash,
            "content_ref": f"citations:{ripd_report.ripd_id}",
            "generated_at": assembled_at.isoformat(),
            "validity_start": validity_start,
            "validity_end": validity_end,
            "source_system": "RIPDWorkflowEngine",
            "regulatory_refs": lgpd_refs[:10],  # Limit to first 10 citations
        }
        evidence_items.append(citations_evidence)

        return evidence_items

    def _build_manifest(
        self,
        package_id: str,
        evidence_items: List[dict],
        assembled_at: datetime,
    ) -> dict:
        """Build package manifest from evidence items."""
        # Count by type
        items_by_type: Dict[str, int] = {}
        for item in evidence_items:
            key = item["evidence_type"]
            items_by_type[key] = items_by_type.get(key, 0) + 1

        # Count by sensitivity
        items_by_sensitivity: Dict[str, int] = {}
        for item in evidence_items:
            key = item["sensitivity"]
            items_by_sensitivity[key] = items_by_sensitivity.get(key, 0) + 1

        manifest_id = f"manifest-{uuid.uuid4().hex[:12]}"

        return {
            "manifest_id": manifest_id,
            "package_id": package_id,
            "total_items": len(evidence_items),
            "items_by_type": items_by_type,
            "items_by_sensitivity": items_by_sensitivity,
            "validity_range_start": assembled_at.isoformat(),
            "validity_range_end": (
                assembled_at + self._PACKAGE_VALIDITY_PERIOD
            ).isoformat(),
            "generated_at": assembled_at.isoformat(),
        }

    def _build_integrity_record(
        self,
        package_id: str,
        ripd_report: RIPDReport,
        evidence_items: List[dict],
        manifest: dict,
        verified_at: datetime,
        verified_by: str,
    ) -> dict:
        """Build integrity verification record."""
        # Hash all evidence items
        evidence_hashes = {
            item["evidence_id"]: item["content_hash"]
            for item in evidence_items
        }

        # Compute manifest hash
        manifest_hash = hashlib.sha256(
            json.dumps(manifest).encode()
        ).hexdigest()

        # Compute aggregate package hash
        package_hash_input = manifest_hash + "".join(sorted(evidence_hashes.values()))
        package_hash = hashlib.sha256(package_hash_input.encode()).hexdigest()

        verification_id = f"verify-{uuid.uuid4().hex[:12]}"

        return {
            "verification_id": verification_id,
            "package_id": package_id,
            "package_hash": package_hash,
            "manifest_hash": manifest_hash,
            "evidence_hashes": evidence_hashes,
            "verification_algo": "SHA256",
            "verified_at": verified_at.isoformat(),
            "verified_by": verified_by,
            "signature": None,
        }

    def _compute_risk_classification(self, ripd_report: RIPDReport) -> dict:
        """Compute risk classification summary from RIPD."""
        if not ripd_report.risks:
            return {"overall_risk_level": "unknown", "total_risks": 0}

        # Count risks by level
        level_counts = {"low": 0, "medium": 0, "high": 0, "critical": 0}
        for risk in ripd_report.risks:
            level = risk.residual_risk_level.value
            level_counts[level] = level_counts.get(level, 0) + 1

        # Determine overall risk level (worst case)
        if level_counts["critical"] > 0:
            overall = "critical"
        elif level_counts["high"] > 0:
            overall = "high"
        elif level_counts["medium"] > 0:
            overall = "medium"
        else:
            overall = "low"

        return {
            "overall_risk_level": overall,
            "total_risks": len(ripd_report.risks),
            "by_level": level_counts,
            "anpd_category": "alto_risco" if overall in ("high", "critical") else "baixo_risco",
        }

    # -------------------------------------------------------------------------
    # Private: PDF content generation
    # -------------------------------------------------------------------------

    def _generate_pdf_content(self, ripd_report: RIPDReport) -> str:
        """Generate PDF-ready content string."""
        lines = [
            "=" * 80,
            "RELATÓRIO DE IMPACTO À PROTEÇÃO DE DADOS PESSOAIS (RIPD)",
            "LGPD Art. 38 + ANPD Resolução 19/2024",
            "=" * 80,
            "",
            f"RIPD ID: {ripd_report.ripd_id}",
            f"System: {ripd_report.system_name} ({ripd_report.system_id})",
            f"Report Type: {ripd_report.report_type.value}",
            f"Status: {ripd_report.status.value}",
            f"Assessment Period: {ripd_report.assessment_period_start} to {ripd_report.assessment_period_end}",
            "",
            "-" * 80,
            "I. CONTROLADOR E DPO",
            "-" * 80,
            f"Controller: {ripd_report.controller_name}",
            f"Controller Contact: {ripd_report.controller_contact}",
            f"DPO: {ripd_report.dpo_name}",
            f"DPO Contact: {ripd_report.dpo_contact}",
            "",
            "-" * 80,
            "II. FLUXOS DE DADOS (LGPD Art. 38 I–II)",
            "-" * 80,
        ]

        for i, flow in enumerate(ripd_report.data_flows, 1):
            lines.extend([
                f"\n  {i}. {flow.operation_description}",
                f"     Purpose: {flow.purpose}",
                f"     Data Subjects: {', '.join(flow.data_subjects)}",
                f"     Input Categories: {', '.join(flow.input_data_categories)}",
                f"     Output Categories: {', '.join(flow.output_data_categories)}",
                f"     Third Parties: {', '.join(flow.third_party_recipients)}",
                f"     Retention: {flow.retention_period} ({flow.retention_lgpd_basis})",
                f"     Automated Decision: {'Yes' if flow.involves_automated_decision else 'No'}",
            ])

        lines.extend([
            "",
            "-" * 80,
            "III. RISK REGISTER (LGPD Art. 38 III)",
            "-" * 80,
            f"Total Risks: {len(ripd_report.risks)}",
        ])

        for i, risk in enumerate(ripd_report.risks, 1):
            lines.extend([
                f"\n  {i}. {risk.description}",
                f"     Category: {risk.category.value}",
                f"     LGPD Articles: {', '.join(risk.lgpd_articles_cited)}",
                f"     Inherent Risk: {risk.inherent_risk_level.value} "
                f"(P={risk.inherent_risk_probability:.2f}, I={risk.inherent_risk_impact:.2f})",
                f"     Residual Risk: {risk.residual_risk_level.value} "
                f"(P={risk.residual_risk_probability:.2f}, I={risk.residual_risk_impact:.2f})",
                f"     Mitigations: {len(risk.mitigations)}",
            ])
            for m in risk.mitigations:
                lines.append(
                    f"       - {m.description} [{m.status.value}] "
                    f"(legal basis: {m.lgpd_legal_basis})"
                )

        lines.extend([
            "",
            "-" * 80,
            "IV. MITIGATION MEASURES (LGPD Art. 38 IV)",
            "-" * 80,
        ])

        for i, measure in enumerate(ripd_report.standalone_measures, 1):
            lines.extend([
                f"\n  {i}. {measure.description}",
                f"     Type: {measure.measure_type}",
                f"     Status: {measure.status.value}",
                f"     Legal Basis: {measure.lgpd_legal_basis}",
            ])

        if ripd_report.automated_decision_impacts:
            lines.extend([
                "",
                "-" * 80,
                "V. AUTOMATED DECISION IMPACTS (LGPD Art. 20)",
                "-" * 80,
            ])
            for i, impact in enumerate(ripd_report.automated_decision_impacts, 1):
                lines.extend([
                    f"\n  {i}. Decision: {impact.decision_logic_summary}",
                    f"     Explains Decision: {'Yes' if impact.explains_decision else 'No'}",
                    f"     Human Review Available: {'Yes' if impact.human_review_available else 'No'}",
                    f"     Subject Can Contest: {'Yes' if impact.subject_can_contest else 'No'}",
                    f"     Sensitive Data: {'Yes' if impact.sensitive_data_in_decision else 'No'}",
                    f"     Discrimination Test: {'Yes' if impact.discrimination_test_performed else 'No'}",
                ])

        lines.extend([
            "",
            "-" * 80,
            "VI. DPO SIGN-OFF",
            "-" * 80,
            f"DPO Approved: {'Yes' if ripd_report.dpo_approved else 'No'}",
        ])

        if ripd_report.dpo_reviewed_at:
            lines.append(f"Reviewed At: {ripd_report.dpo_reviewed_at}")

        if ripd_report.dpo_statement:
            lines.append(f"Statement: {ripd_report.dpo_statement}")

        lines.extend([
            "",
            "-" * 80,
            "VII. REGULATORY METADATA",
            "-" * 80,
            f"Framework: {ripd_report.regulatory_framework}",
            f"ANPD Category: {ripd_report.anpd_category}",
            f"Assessed At: {ripd_report.assessed_at}",
            f"Assessed By: {ripd_report.assessed_by}",
            f"Validity Until: {ripd_report.validity_until}",
            "",
            "=" * 80,
            "END OF RIPD",
            "=" * 80,
        ])

        return "\n".join(lines)

    # -------------------------------------------------------------------------
    # Private: Utility helpers
    # -------------------------------------------------------------------------

    def _generate_package_id(self, ripd_id: str, timestamp: datetime) -> str:
        """Generate unique package ID."""
        hash_input = f"ripd:{ripd_id}:{timestamp.isoformat()}"
        return f"ripd-pkg-{hashlib.sha256(hash_input.encode()).hexdigest()[:12]}"
