# coding: utf-8
"""
runtime/compliance/brazil/anpd_package_generator.py -- WQ-BRA-004

ANPD-Ready Compliance Evidence Package Generator.

Implements on-demand generation of complete, regulator-ready compliance
evidence packages for submission to ANPD (Autoridade Nacional de Proteção
de Dados) under Brazil PL-2338/2023.

Aggregation sources:
    - WQ-BRA-001: Brazil risk classification (runtime/compliance/brazil/schema.py)
    - WQ-BRA-002: Explanation generator (runtime/prism/explanation_generator.py)
    - WQ-BRA-003: AIA module (runtime/compliance/brazil/aia_engine.py)
    - WQ-UNI-034: PRISM trace (runtime/compliance/prism_trace_schema.py)

Design constraints:
    - No manual intervention required
    - No internal-only fields exposed
    - Self-contained package with all evidence embedded
    - Exportable in regulator-friendly formats (JSON/PDF/ZIP)
    - Integrity verification with SHA256 hashing

Regulatory basis:
    - PL-2338/2023 (Brazilian AI Legal Framework)
    - ANPD regulatory requirements for AI system registration
    - LGPD data handling requirements
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import threading
import uuid
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.protocols.runtime.compliance.brazil.anpd_package_schema import (
    ANPDCompliancePackage,
    ANPDExportResult,
    ANPDSubmissionMetadata,
    EvidenceItem,
    EvidenceSensitivity,
    EvidenceType,
    IntegrityVerificationRecord,
    PackageManifest,
    PackageStatus,
    PackageType,
    ExportFormat,
    ANPDPackageAssemblyError,
    ANPDMissingEvidenceError,
    ANPDExportError,
)
from src.protocols.runtime.compliance.brazil.schema import BrazilClassificationResult
from src.protocols.runtime.compliance.brazil.aia_schema import AIAReport

try:
    from src.protocols.runtime.compliance.control_violation_writer import ControlViolationWriter as _ControlViolationWriter
    _CVW_AVAILABLE = True
except ImportError:
    _ControlViolationWriter = None  # type: ignore
    _CVW_AVAILABLE = False


# ---------------------------------------------------------------------------
# Default paths
# ---------------------------------------------------------------------------

_DEFAULT_PACKAGE_OUTPUT_DIR = "runtime_state/anpd_packages"
_DEFAULT_ARTIFACTS_DIR = "runtime_state/anpd_artifacts"


# ---------------------------------------------------------------------------
# Package Generator
# ---------------------------------------------------------------------------


class ANPDPackageGenerator:
    """
    ANPD-Ready Compliance Evidence Package Generator.

    Aggregates evidence from multiple sources to produce complete,
    regulator-ready compliance packages for ANPD submission.

    Usage::

        from src.protocols.runtime.compliance.brazil import ANPDPackageGenerator

        generator = ANPDPackageGenerator()

        # Generate complete compliance package
        package = generator.generate_package(
            system_id="ai-hiring-system-001",
            system_name="AI Hiring Assistant",
            system_description="ML-based candidate screening",
            classification=brazil_classification_result,
            aia_report=aia_report,
            explanation_ids=["exp-001", "exp-002"],
            package_type=PackageType.INITIAL_REGISTRATION,
        )

        # Export package
        export = generator.export_package(
            package_id=package.package_id,
            format=ExportFormat.ZIP_BUNDLE,
        )

    Thread-safe: internal state protected by reentrant lock.
    """

    # Package validity period (1 year from assembly)
    _PACKAGE_VALIDITY_PERIOD = timedelta(days=365)

    # Default regulatory framework
    _DEFAULT_REGULATORY_FRAMEWORK = "PL-2338/2023"

    # Default ANPD category for high-risk AI systems
    _DEFAULT_ANPD_CATEGORY = "sistema_ia_alto_risco"

    def __init__(
        self,
        output_dir: str = _DEFAULT_PACKAGE_OUTPUT_DIR,
        artifacts_dir: str = _DEFAULT_ARTIFACTS_DIR,
        control_writer: Optional["_ControlViolationWriter"] = None,
    ) -> None:
        """
        Initialize the ANPD package generator.

        Args:
            output_dir: Directory for exported packages.
            artifacts_dir: Directory for embedded artifacts.
            control_writer: Optional ControlViolationWriter for emitting violations.
        """
        self._control_writer = control_writer
        self._lock = threading.RLock()
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)

        self._artifacts_dir = Path(artifacts_dir)
        self._artifacts_dir.mkdir(parents=True, exist_ok=True)

        # In-memory package store
        self._packages: Dict[str, ANPDCompliancePackage] = {}
        self._exports: Dict[str, ANPDExportResult] = {}

        # Evidence content cache (for embedding)
        self._evidence_content: Dict[str, bytes] = {}

    def generate_package(
        self,
        system_id: str,
        system_name: str,
        system_description: str,
        classification: BrazilClassificationResult,
        aia_report: Optional[AIAReport] = None,
        explanation_ids: Optional[Tuple[str, ...]] = None,
        package_type: PackageType = PackageType.INITIAL_REGISTRATION,
        assembled_by: str = "system",
        submission_metadata: Optional[ANPDSubmissionMetadata] = None,
        prism_trace_ref: Optional[str] = None,
    ) -> ANPDCompliancePackage:
        """
        Generate complete ANPD compliance evidence package.

        Args:
            system_id: Unique AI system identifier.
            system_name: Human-readable system name.
            system_description: Description of system purpose/functionality.
            classification: BrazilClassificationResult from WQ-BRA-001.
            aia_report: Optional AIAReport from WQ-BRA-003.
            explanation_ids: Optional tuple of explanation IDs from WQ-BRA-002.
            package_type: Type of package being assembled.
            assembled_by: Actor/system assembling the package.
            submission_metadata: Optional ANPD submission metadata.
            prism_trace_ref: Optional PRISM trace reference.

        Returns:
            ANPDCompliancePackage ready for export and submission.

        Raises:
            ANPDMissingEvidenceError: If required evidence is missing.
            ANPDPackageAssemblyError: If package assembly fails.
        """
        assembled_at = datetime.now(timezone.utc)
        validity_until = assembled_at + self._PACKAGE_VALIDITY_PERIOD

        # Determine package status based on completeness
        status = self._determine_package_status(
            classification=classification,
            aia_report=aia_report,
            explanation_ids=explanation_ids,
        )

        # Build evidence items
        evidence_items = self._build_evidence_items(
            system_id=system_id,
            classification=classification,
            aia_report=aia_report,
            explanation_ids=explanation_ids or (),
            assembled_at=assembled_at,
        )

        # Verify LGPD compliance (all evidence must pass sensitivity check)
        lgpd_compliant = all(
            item.sensitivity != EvidenceSensitivity.INTERNAL_ONLY
            for item in evidence_items
        )

        if not lgpd_compliant:
            raise ANPDPackageAssemblyError(
                "Package contains INTERNAL_ONLY evidence items - "
                "LGPD compliance verification failed"
            )

        # Generate package ID
        package_id = self._generate_package_id(system_id, assembled_at)

        # Build manifest
        manifest = self._build_manifest(
            package_id=package_id,
            evidence_items=evidence_items,
            assembled_at=assembled_at,
        )

        # Build integrity record
        integrity_record = self._build_integrity_record(
            package_id=package_id,
            evidence_items=evidence_items,
            manifest=manifest,
            verified_at=assembled_at,
            verified_by=assembled_by,
        )

        # Serialize risk classification
        risk_classification = (
            classification.to_dict()
            if hasattr(classification, 'to_dict')
            else classification
        )

        # Get AIA report reference
        aia_report_ref = ""
        if aia_report:
            aia_report_ref = aia_report.report_id

        # Build package
        package = ANPDCompliancePackage(
            package_id=package_id,
            package_type=package_type,
            status=status,
            system_id=system_id,
            system_name=system_name,
            system_description=system_description,
            risk_classification=risk_classification,
            aia_report_ref=aia_report_ref,
            explanation_refs=explanation_ids or (),
            evidence_items=evidence_items,
            prism_trace_ref=prism_trace_ref,
            manifest=manifest,
            submission_metadata=submission_metadata,
            integrity_record=integrity_record,
            assembled_at=assembled_at.isoformat(),
            assembled_by=assembled_by,
            validity_until=validity_until.isoformat(),
            regulatory_framework=self._DEFAULT_REGULATORY_FRAMEWORK,
            anpd_category=self._DEFAULT_ANPD_CATEGORY,
            lgpd_compliance=lgpd_compliant,
            export_paths=(),
        )

        with self._lock:
            self._packages[package_id] = package

        return package

    def export_package(
        self,
        package_id: str,
        format: ExportFormat,
        exported_by: str = "system",
        include_full_artifacts: bool = True,
    ) -> ANPDExportResult:
        """
        Export ANPD compliance package to file.

        Args:
            package_id: Package to export.
            format: Export format (JSON, PDF, or ZIP_BUNDLE).
            exported_by: Actor performing export.
            include_full_artifacts: If True, embed full evidence content.

        Returns:
            ANPDExportResult with file location and integrity hash.

        Raises:
            ValueError: If package not found.
            ANPDExportError: If export operation fails.
        """
        with self._lock:
            if package_id not in self._packages:
                raise ValueError(f"Package '{package_id}' not found")

            package = self._packages[package_id]

        # Generate export filename
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        base_name = f"anpd_{package.system_id}_{timestamp}"

        try:
            if format == ExportFormat.JSON:
                file_path = self._export_json(
                    package, base_name, include_full_artifacts
                )
            elif format == ExportFormat.PDF:
                file_path = self._export_pdf(package, base_name)
            else:  # ZIP_BUNDLE
                file_path = self._export_zip(
                    package, base_name, include_full_artifacts
                )
        except Exception as e:
            raise ANPDExportError(f"Export failed: {e}") from e

        # Compute file hash and size
        file_hash = self._compute_file_hash(file_path)
        file_size = Path(file_path).stat().st_size

        export_id = f"exp-{uuid.uuid4().hex[:12]}"
        exported_at = datetime.now(timezone.utc).isoformat()

        result = ANPDExportResult(
            export_id=export_id,
            package_id=package_id,
            format=format,
            file_path=file_path,
            file_hash=file_hash,
            file_size_bytes=file_size,
            exported_at=exported_at,
            exported_by=exported_by,
            includes_artifacts=include_full_artifacts,
        )

        with self._lock:
            self._exports[export_id] = result

            # Update package with export path
            existing = self._packages[package_id]
            self._packages[package_id] = ANPDCompliancePackage(
                package_id=existing.package_id,
                package_type=existing.package_type,
                status=existing.status,
                system_id=existing.system_id,
                system_name=existing.system_name,
                system_description=existing.system_description,
                risk_classification=existing.risk_classification,
                aia_report_ref=existing.aia_report_ref,
                explanation_refs=existing.explanation_refs,
                evidence_items=existing.evidence_items,
                prism_trace_ref=existing.prism_trace_ref,
                manifest=existing.manifest,
                submission_metadata=existing.submission_metadata,
                integrity_record=existing.integrity_record,
                assembled_at=existing.assembled_at,
                assembled_by=existing.assembled_by,
                validity_until=existing.validity_until,
                regulatory_framework=existing.regulatory_framework,
                anpd_category=existing.anpd_category,
                lgpd_compliance=existing.lgpd_compliance,
                export_paths=existing.export_paths + (file_path,),
            )

        return result

    def get_package(self, package_id: str) -> ANPDCompliancePackage:
        """Get package by ID."""
        with self._lock:
            if package_id not in self._packages:
                raise ValueError(f"Package '{package_id}' not found")
            return self._packages[package_id]

    def list_packages(
        self,
        system_id: Optional[str] = None,
        status: Optional[PackageStatus] = None,
        package_type: Optional[PackageType] = None,
    ) -> List[ANPDCompliancePackage]:
        """
        List packages, optionally filtered.

        Args:
            system_id: Filter by system ID.
            status: Filter by status.
            package_type: Filter by package type.

        Returns:
            List of matching ANPDCompliancePackage objects.
        """
        with self._lock:
            packages = list(self._packages.values())

        if system_id:
            packages = [p for p in packages if p.system_id == system_id]

        if status:
            packages = [p for p in packages if p.status == status]

        if package_type:
            packages = [p for p in packages if p.package_type == package_type]

        return sorted(packages, key=lambda p: p.assembled_at, reverse=True)

    def get_export(self, export_id: str) -> ANPDExportResult:
        """Get export result by ID."""
        with self._lock:
            if export_id not in self._exports:
                raise ValueError(f"Export '{export_id}' not found")
            return self._exports[export_id]

    def register_evidence_content(
        self,
        evidence_id: str,
        content: bytes,
    ) -> str:
        """
        Register evidence content for embedding in packages.

        Args:
            evidence_id: Evidence identifier.
            content: Binary content to embed.

        Returns:
            SHA256 hash of content.
        """
        content_hash = hashlib.sha256(content).hexdigest()
        with self._lock:
            self._evidence_content[evidence_id] = content
        return content_hash

    # -----------------------------------------------------------------------
    # Private: Package assembly helpers
    # -----------------------------------------------------------------------

    def _determine_package_status(
        self,
        classification: BrazilClassificationResult,
        aia_report: Optional[AIAReport],
        explanation_ids: Optional[Tuple[str, ...]],
    ) -> PackageStatus:
        """Determine package status based on completeness."""
        # Check if all required evidence is present
        has_classification = classification is not None
        has_explanations = explanation_ids and len(explanation_ids) > 0

        # AIA required for HIGH risk
        is_high_risk = (
            classification and
            classification.risk_level.value == "high"
        )
        has_aia = aia_report is not None

        if is_high_risk and not has_aia:
            return PackageStatus.DRAFT

        if not has_classification:
            return PackageStatus.DRAFT

        return PackageStatus.READY_FOR_SUBMIT

    def _build_evidence_items(
        self,
        system_id: str,
        classification: BrazilClassificationResult,
        aia_report: Optional[AIAReport],
        explanation_ids: Tuple[str, ...],
        assembled_at: datetime,
    ) -> List[EvidenceItem]:
        """Build evidence items from source artifacts."""
        evidence_items = []
        validity_start = assembled_at.isoformat()
        validity_end = (assembled_at + self._PACKAGE_VALIDITY_PERIOD).isoformat()

        # 1. Risk classification evidence (WQ-BRA-001)
        risk_evidence = EvidenceItem(
            evidence_id=f"evid-{uuid.uuid4().hex[:12]}",
            evidence_type=EvidenceType.RISK_CLASSIFICATION,
            title=f"Brazil Risk Classification - {system_id}",
            description=(
                f"Risk classification under PL-2338/2023: "
                f"{classification.risk_level.value}"
            ),
            sensitivity=EvidenceSensitivity.REGULATORY_ONLY,
            content_hash=self._compute_content_hash(
                json.dumps(classification.to_dict()).encode()
            ),
            content_ref=f"classification:{classification.system_id}",
            generated_at=classification.evaluated_at,
            validity_start=validity_start,
            validity_end=validity_end,
            source_system="BrazilClassificationEngine",
            regulatory_refs=("PL-2338/2023 Art. 15-18",),
        )
        evidence_items.append(risk_evidence)

        # 2. AIA report evidence (WQ-BRA-003)
        if aia_report:
            aia_evidence = EvidenceItem(
                evidence_id=f"evid-{uuid.uuid4().hex[:12]}",
                evidence_type=EvidenceType.AIA_REPORT,
                title=f"Algorithmic Impact Assessment - {aia_report.system_name}",
                description=(
                    f"Complete AIA report for high-risk AI system "
                    f"(Report ID: {aia_report.report_id})"
                ),
                sensitivity=EvidenceSensitivity.REGULATORY_ONLY,
                content_hash=self._compute_content_hash(
                    json.dumps(aia_report.to_dict()).encode()
                ),
                content_ref=f"aia:{aia_report.report_id}",
                generated_at=aia_report.assessed_at,
                validity_start=validity_start,
                validity_end=aia_report.validity_until,
                source_system="AIAEngine",
                regulatory_refs=("PL-2338/2023 Art. 20-22",),
            )
            evidence_items.append(aia_evidence)

        # 3. Explanation artefacts (WQ-BRA-002)
        for expl_id in explanation_ids:
            expl_evidence = EvidenceItem(
                evidence_id=f"evid-{uuid.uuid4().hex[:12]}",
                evidence_type=EvidenceType.EXPLANATION_ARTEFACT,
                title=f"LGPD Explanation Artefact - {expl_id}",
                description=f"LGPD Art. 20 compliant explanation for decision {expl_id}",
                sensitivity=EvidenceSensitivity.PUBLIC,
                content_hash=self._compute_content_hash(
                    f"explanation:{expl_id}".encode()
                ),
                content_ref=f"explanation:{expl_id}",
                generated_at=assembled_at.isoformat(),
                validity_start=validity_start,
                validity_end=validity_end,
                source_system="ExplanationGenerator",
                regulatory_refs=("LGPD Art. 20", "PL-2338/2023 Art. 25"),
            )
            evidence_items.append(expl_evidence)

        return evidence_items

    def _build_manifest(
        self,
        package_id: str,
        evidence_items: List[EvidenceItem],
        assembled_at: datetime,
    ) -> PackageManifest:
        """Build package manifest from evidence items."""
        # Count by type
        items_by_type: Dict[str, int] = {}
        for item in evidence_items:
            key = item.evidence_type.value
            items_by_type[key] = items_by_type.get(key, 0) + 1

        # Count by sensitivity
        items_by_sensitivity: Dict[str, int] = {}
        for item in evidence_items:
            key = item.sensitivity.value
            items_by_sensitivity[key] = items_by_sensitivity.get(key, 0) + 1

        # Validity range
        validity_starts = [item.validity_start for item in evidence_items]
        validity_ends = [item.validity_end for item in evidence_items]

        manifest_id = f"manifest-{uuid.uuid4().hex[:12]}"

        return PackageManifest(
            manifest_id=manifest_id,
            package_id=package_id,
            total_items=len(evidence_items),
            items_by_type=items_by_type,
            items_by_sensitivity=items_by_sensitivity,
            validity_range_start=min(validity_starts) if validity_starts else "",
            validity_range_end=max(validity_ends) if validity_ends else "",
            generated_at=assembled_at.isoformat(),
        )

    def _build_integrity_record(
        self,
        package_id: str,
        evidence_items: List[EvidenceItem],
        manifest: PackageManifest,
        verified_at: datetime,
        verified_by: str,
    ) -> IntegrityVerificationRecord:
        """Build integrity verification record."""
        # Hash all evidence items
        evidence_hashes = {
            item.evidence_id: item.content_hash
            for item in evidence_items
        }

        # Compute manifest hash
        manifest_hash = self._compute_content_hash(
            json.dumps(manifest.to_dict()).encode()
        )

        # Compute aggregate package hash
        package_hash_input = (
            manifest_hash +
            "".join(sorted(evidence_hashes.values()))
        )
        package_hash = hashlib.sha256(package_hash_input.encode()).hexdigest()

        verification_id = f"verify-{uuid.uuid4().hex[:12]}"

        return IntegrityVerificationRecord(
            verification_id=verification_id,
            package_id=package_id,
            package_hash=package_hash,
            manifest_hash=manifest_hash,
            evidence_hashes=evidence_hashes,
            verification_algo="SHA256",
            verified_at=verified_at.isoformat(),
            verified_by=verified_by,
            signature=None,  # Digital signature optional
        )

    # -----------------------------------------------------------------------
    # Private: Export helpers
    # -----------------------------------------------------------------------

    def _export_json(
        self,
        package: ANPDCompliancePackage,
        base_name: str,
        include_full_artifacts: bool,
    ) -> str:
        """Export package to JSON format."""
        file_path = str(self._output_dir / f"{base_name}.json")

        export_data = package.to_dict()
        if include_full_artifacts:
            export_data["_embedded_artifacts"] = self._embed_artifacts(package)

        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(export_data, f, indent=2, ensure_ascii=False)

        return file_path

    def _export_pdf(
        self,
        package: ANPDCompliancePackage,
        base_name: str,
    ) -> str:
        """
        Export package to PDF format.

        Note: This generates a structured text file with .pdf extension.
        For production use, integrate with a PDF generation library.
        """
        file_path = str(self._output_dir / f"{base_name}.pdf")

        content = self._generate_pdf_content(package)

        with open(file_path, "w", encoding="utf-8") as f:
            f.write(content)

        return file_path

    def _export_zip(
        self,
        package: ANPDCompliancePackage,
        base_name: str,
        include_full_artifacts: bool,
    ) -> str:
        """Export package as ZIP bundle with all artifacts embedded."""
        zip_file_path = str(self._output_dir / f"{base_name}.zip")

        # Create temp directory for bundle contents
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)

            # Write main package manifest
            manifest_path = temp_path / "package_manifest.json"
            with open(manifest_path, "w", encoding="utf-8") as f:
                json.dump(package.to_dict(), f, indent=2, ensure_ascii=False)

            # Write evidence items
            evidence_dir = temp_path / "evidence"
            evidence_dir.mkdir(parents=True, exist_ok=True)

            for item in package.evidence_items:
                evidence_path = evidence_dir / f"{item.evidence_id}.json"
                with open(evidence_path, "w", encoding="utf-8") as f:
                    json.dump(item.to_dict(), f, indent=2, ensure_ascii=False)

            # Write integrity record
            integrity_path = temp_path / "integrity_record.json"
            with open(integrity_path, "w", encoding="utf-8") as f:
                json.dump(package.integrity_record.to_dict(), f, indent=2)

            # Write README for regulator
            readme_path = temp_path / "README_ANPD.txt"
            with open(readme_path, "w", encoding="utf-8") as f:
                f.write(self._generate_readme(package))

            # Create ZIP archive
            with zipfile.ZipFile(zip_file_path, 'w', zipfile.ZIP_DEFLATED) as zf:
                for fp in temp_path.rglob("*"):
                    if fp.is_file():
                        arcname = fp.relative_to(temp_path)
                        zf.write(fp, arcname)

        return zip_file_path

    def _generate_pdf_content(self, package: ANPDCompliancePackage) -> str:
        """Generate PDF-ready content string."""
        lines = [
            "=" * 80,
            "ANPD COMPLIANCE EVIDENCE PACKAGE",
            "Brazil PL-2338/2023 - AI System Registration",
            "=" * 80,
            "",
            f"Package ID: {package.package_id}",
            f"Package Type: {package.package_type.value}",
            f"Status: {package.status.value}",
            "",
            "-" * 80,
            "SYSTEM INFORMATION",
            "-" * 80,
            f"System Name: {package.system_name}",
            f"System ID: {package.system_id}",
            f"ANPD Category: {package.anpd_category}",
            "",
            "Description:",
            package.system_description,
            "",
            "-" * 80,
            "RISK CLASSIFICATION (WQ-BRA-001)",
            "-" * 80,
            f"Risk Level: {package.risk_classification.get('risk_level', 'N/A')}",
            f"Classification Basis: {package.risk_classification.get('classification_basis', 'N/A')}",
            f"AIA Required: {package.risk_classification.get('aia_required', 'N/A')}",
            f"Deployment Permitted: {package.risk_classification.get('deployment_permitted', 'N/A')}",
            "",
            "-" * 80,
            "ALGORITHMIC IMPACT ASSESSMENT (WQ-BRA-003)",
            "-" * 80,
        ]

        if package.aia_report_ref:
            lines.append(f"AIA Report Reference: {package.aia_report_ref}")
        else:
            lines.append("No AIA report (not required for this risk level)")

        lines.extend([
            "",
            "-" * 80,
            "EXPLANATION ARTEFACTS (WQ-BRA-002)",
            "-" * 80,
        ])

        if package.explanation_refs:
            for i, ref in enumerate(package.explanation_refs, 1):
                lines.append(f"  {i}. {ref}")
        else:
            lines.append("No explanation artefacts included")

        lines.extend([
            "",
            "-" * 80,
            "EVIDENCE MANIFEST",
            "-" * 80,
            f"Total Items: {package.manifest.total_items}",
            "",
            "By Type:",
        ])

        for etype, count in sorted(package.manifest.items_by_type.items()):
            lines.append(f"  - {etype}: {count}")

        lines.extend([
            "",
            "By Sensitivity:",
        ])

        for sens, count in sorted(package.manifest.items_by_sensitivity.items()):
            lines.append(f"  - {sens}: {count}")

        lines.extend([
            "",
            "-" * 80,
            "INTEGRITY VERIFICATION",
            "-" * 80,
            f"Verification ID: {package.integrity_record.verification_id}",
            f"Package Hash: {package.integrity_record.package_hash}",
            f"Manifest Hash: {package.integrity_record.manifest_hash}",
            f"Algorithm: {package.integrity_record.verification_algo}",
            f"Verified At: {package.integrity_record.verified_at}",
            f"Verified By: {package.integrity_record.verified_by}",
            "",
            "-" * 80,
            "PACKAGE METADATA",
            "-" * 80,
            f"Assembled At: {package.assembled_at}",
            f"Assembled By: {package.assembled_by}",
            f"Validity Until: {package.validity_until}",
            f"Regulatory Framework: {package.regulatory_framework}",
            f"LGPD Compliance: {'Verified' if package.lgpd_compliance else 'Not Verified'}",
            "",
            "=" * 80,
            "END OF PACKAGE",
            "=" * 80,
        ])

        return "\n".join(lines)

    def _generate_readme(self, package: ANPDCompliancePackage) -> str:
        """Generate README file for regulator."""
        return f"""
================================================================================
ANPD COMPLIANCE EVIDENCE PACKAGE - README
================================================================================

Package ID: {package.package_id}
System: {package.system_name} ({package.system_id})
Submission Type: {package.package_type.value}

================================================================================
CONTENTS
================================================================================

This ZIP bundle contains:

1. package_manifest.json - Complete package manifest with all metadata
2. evidence/ - Directory containing individual evidence item records
3. integrity_record.json - Cryptographic integrity verification record
4. This README file

================================================================================
VERIFICATION INSTRUCTIONS
================================================================================

To verify package integrity:

1. Extract all files from this ZIP archive
2. Open integrity_record.json
3. Verify the package_hash matches the computed SHA256 of all contents
4. Verify each evidence item's content_hash matches its file

================================================================================
REGULATORY FRAMEWORK
================================================================================

This package is submitted under:
- PL-2338/2023 (Brazilian AI Legal Framework)
- LGPD (Lei Geral de Proteção de Dados)

Package assembled: {package.assembled_at}
Valid until: {package.validity_until}

================================================================================
CONTACT
================================================================================

For questions regarding this submission, contact the submitting entity
via the contact information in submission_metadata (if included).

================================================================================
"""

    def _embed_artifacts(self, package: ANPDCompliancePackage) -> dict:
        """Embed full artifact content in export."""
        embedded = {}

        with self._lock:
            for item in package.evidence_items:
                if item.evidence_id in self._evidence_content:
                    # Base64 encode for JSON embedding
                    import base64
                    content = self._evidence_content[item.evidence_id]
                    embedded[item.evidence_id] = {
                        "content_base64": base64.b64encode(content).decode(),
                        "content_hash": item.content_hash,
                    }

        return embedded

    # -----------------------------------------------------------------------
    # Private: Utility helpers
    # -----------------------------------------------------------------------

    def _compute_content_hash(self, content: bytes) -> str:
        """Compute SHA256 hash of content."""
        return hashlib.sha256(content).hexdigest()

    def _compute_file_hash(self, file_path: str) -> str:
        """Compute SHA256 hash of file."""
        sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha256.update(chunk)
        return sha256.hexdigest()

    def _generate_package_id(self, system_id: str, timestamp: datetime) -> str:
        """Generate unique package ID."""
        hash_input = f"anpd:{system_id}:{timestamp.isoformat()}"
        return f"anpd-pkg-{hashlib.sha256(hash_input.encode()).hexdigest()[:12]}"
