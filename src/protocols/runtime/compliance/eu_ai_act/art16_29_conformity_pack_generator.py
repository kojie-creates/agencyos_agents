# WQ-UNI-245
"""
runtime/compliance/eu_ai_act/art16_29_conformity_pack_generator.py -- WQ-UNI-245

EU AI Act Article 16-29 Conformity Pack Assembly Engine.

Assembles the complete EU AI Act conformity pack covering Articles 16 through 29
obligations for high-risk AI system providers. Aggregates all required sub-packages:
Art 11 technical documentation, Art 9 risk management, Art 10 data governance,
Art 13 transparency, Art 14 human oversight, Art 15 accuracy/robustness, CE marking
attestation, EU declaration of conformity, and EU database registration payload.

Produces regulator-ready export artifacts (JSON, PDF, ZIP bundle) with SHA256
integrity verification. Emits ImmutableEventLog events for all assembly state
transitions and completions.

Design constraints:
    - All outputs strictly derived from validated inputs only (no inference)
    - All outputs deterministic and reproducible under identical conditions
    - All timestamps ISO8601 UTC
    - All dataclasses frozen (immutable once constructed)
    - ImmutableEventLog is the system of record for all pack assembly events
    - WQ-UNI-191 cryptographic integrity fields required on all event emissions
    - WQ-UNI-204 region/jurisdiction binding required on all event emissions
    - Generator is thread-safe (RLock protection)
    - Closed taxonomy: ConformitySection enum must not be extended

Regulatory basis:
    - Regulation (EU) 2024/1689 (EU AI Act), Articles 16-29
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
from typing import Dict, List, Optional, Tuple

from src.protocols.runtime.compliance.eu_ai_act.art16_29_conformity_pack_schema import (
    Art1629ConformityPack,
    ConformityPackSection,
    ConformitySection,
    TechnicalDocRef,
    RiskMgmtRef,
    DataGovRef,
    TransparencyRef,
    HumanOversightRef,
    AccuracyRef,
    CEMarkingAttestation,
    EUDeclarationOfConformity,
    EUDatabaseRegistrationPayload,
    ConformityPackExportResult,
    ExportFormat,
    PackAssemblyIncompleteError,
    PackExportError,
    PackNotFoundError,
    _ALL_REQUIRED_SECTIONS,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

# Import control violation writer from WQ-UNI-169
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore


# ---------------------------------------------------------------------------
# Generator Version
# ---------------------------------------------------------------------------

CONFORMITY_PACK_GENERATOR_VERSION = "1.0"

# Default output directory
_DEFAULT_OUTPUT_DIR = "runtime_state/art16_29_packages"


# ---------------------------------------------------------------------------
# Art 16-29 Conformity Pack Generator
# ---------------------------------------------------------------------------

class Art1629ConformityPackGenerator:
    """
    Art 16-29 Conformity Pack Assembly Engine.

    Thread-safe; internal state protected by threading.RLock.

    Responsibilities:
        - bind_art{9,10,11,13,14,15}_package/record/surface():
              Register sub-package reference records.
        - add_ce_marking_attestation(): Set CE marking attestation.
        - add_eu_declaration(): Set EU declaration of conformity.
        - add_eu_database_payload(): Set EU database registration payload.
        - check_completeness(): Return True if all required sections are complete.
        - missing_sections(): Return sections that are incomplete or not registered.
        - generate_pack(): Produce a complete Art1629ConformityPack snapshot.
        - export_pack(): Export pack to JSON, PDF, or ZIP bundle format.
        - get_pack(): Retrieve pack by ID.
        - list_packs(): List packs, optionally filtered.

    Admissibility rules:
        - bind_*() methods replace any prior binding for that article.
        - generate_pack() always reflects current state at call time.
        - pack_complete is derived strictly from check_completeness().
        - CE marking attestation may only be added when check_completeness() is True.
        - EU database payload requires valid 2-letter EU member state code.
        - Art 9 and Art 11 package refs are mandatory in EU declaration.
    """

    # Package validity period (1 year from assembly)
    _PACKAGE_VALIDITY_PERIOD = timedelta(days=365)

    def __init__(
        self,
        output_dir: str = _DEFAULT_OUTPUT_DIR,
        event_log: Optional[ImmutableEventLog] = None,
        *,
        region: str = "EU",
        jurisdiction: str = "EU",
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        """
        Initialize the Art 16-29 conformity pack generator.

        Args:
            output_dir: Directory for exported packages.
            event_log: Optional ImmutableEventLog for event emission.
            region: WQ-UNI-204 region binding for event emissions.
            jurisdiction: WQ-UNI-204 jurisdiction binding for event emissions.
            control_writer: Optional ControlViolationWriter for emitting violations.
            incident_engine: Optional IncidentResponseEngine for canonical V110
                             incident promotion.
        """
        self._lock = threading.RLock()
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)
        self._event_log = event_log

        # WQ-UNI-204 region/jurisdiction binding
        self._region = region
        self._jurisdiction = jurisdiction
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

        # In-memory package store
        self._packages: Dict[str, Art1629ConformityPack] = {}
        self._exports: Dict[str, ConformityPackExportResult] = {}

        # Sub-package reference bindings
        self._art11_ref: Optional[TechnicalDocRef] = None
        self._art9_ref: Optional[RiskMgmtRef] = None
        self._art10_ref: Optional[DataGovRef] = None
        self._art13_ref: Optional[TransparencyRef] = None
        self._art14_ref: Optional[HumanOversightRef] = None
        self._art15_ref: Optional[AccuracyRef] = None

        # CE marking, EU declaration, EU database payload
        self._ce_attestation: Optional[CEMarkingAttestation] = None
        self._eu_declaration: Optional[EUDeclarationOfConformity] = None
        self._eu_db_payload: Optional[EUDatabaseRegistrationPayload] = None

        # Section-to-bindings mapping for lookup
        self._section_bindings: Dict[ConformitySection, Tuple[Optional[str], Optional[str]]] = {}

    def _emit_event(
        self,
        event_type: str,
        payload: dict,
        trace_id: str,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> None:
        """Emit an ImmutableEventLog event if event_log is configured."""
        if self._event_log is None:
            return
        self._event_log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=event_type,
            payload=payload,
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id="obexgate",
        )

    def _emit_violation(
        self,
        pack_id: str,
        system_id: str,
        missing_sections: list[str],
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for incomplete Art 16-29 conformity pack."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-029",
            rule_id="art16-29-pack-incomplete",
            actor_id=system_id,
            violation_type="art16_29_conformity_pack_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; ART-16-29 engine emission",
        )
        trace_id = f"art16-29-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def bind_art11_package(self, ref: TechnicalDocRef) -> None:
        """
        Register an Art 11 technical documentation package reference.

        Replaces any prior binding for Art 11.
        """
        with self._lock:
            self._art11_ref = ref
            self._section_bindings[ConformitySection.TECHNICAL_DOCUMENTATION] = (
                ref.package_ref,
                ref.system_id,
            )

    def bind_art9_package(self, ref: RiskMgmtRef) -> None:
        """
        Register an Art 9 risk management package reference.
        """
        with self._lock:
            self._art9_ref = ref
            self._section_bindings[ConformitySection.RISK_MANAGEMENT] = (
                ref.package_ref,
                ref.system_id,
            )

    def bind_art10_record(self, ref: DataGovRef) -> None:
        """
        Register an Art 10 data governance record reference.
        """
        with self._lock:
            self._art10_ref = ref
            self._section_bindings[ConformitySection.DATA_GOVERNANCE] = (
                ref.record_ref,
                ref.system_id,
            )

    def bind_art13_record(self, ref: TransparencyRef) -> None:
        """
        Register an Art 13 transparency record reference.
        """
        with self._lock:
            self._art13_ref = ref
            self._section_bindings[ConformitySection.TRANSPARENCY] = (
                ref.record_ref,
                ref.system_id,
            )

    def bind_art14_surface(self, ref: HumanOversightRef) -> None:
        """
        Register an Art 14 human oversight surface reference.
        """
        with self._lock:
            self._art14_ref = ref
            self._section_bindings[ConformitySection.HUMAN_OVERSIGHT] = (
                ref.surface_ref,
                ref.system_id,
            )

    def bind_art15_record(self, ref: AccuracyRef) -> None:
        """
        Register an Art 15 accuracy/robustness record reference.
        """
        with self._lock:
            self._art15_ref = ref
            self._section_bindings[ConformitySection.ACCURACY_ROBUSTNESS] = (
                ref.record_ref,
                ref.system_id,
            )

    def add_ce_marking_attestation(self, attestation: CEMarkingAttestation) -> None:
        """
        Set the CE marking attestation for this pack.

        Only one attestation per pack; replacing updates it.
        Raises PackAssemblyIncompleteError if check_completeness() is False.
        """
        with self._lock:
            if not self.check_completeness():
                missing = self.missing_sections()
                raise PackAssemblyIncompleteError([s.value for s in missing])
            self._ce_attestation = attestation
            self._section_bindings[ConformitySection.CE_MARKING_ATTESTATION] = (
                attestation.attestation_id,
                attestation.system_id,
            )

    def add_eu_declaration(self, declaration: EUDeclarationOfConformity) -> None:
        """
        Set the EU declaration of conformity for this pack.
        """
        with self._lock:
            self._eu_declaration = declaration
            self._section_bindings[ConformitySection.EU_DECLARATION] = (
                declaration.declaration_id,
                declaration.system_id,
            )

    def add_eu_database_payload(self, payload: EUDatabaseRegistrationPayload) -> None:
        """
        Set the EU database registration payload for this pack.
        """
        with self._lock:
            self._eu_db_payload = payload
            self._section_bindings[ConformitySection.EU_DATABASE_REGISTRATION] = (
                payload.registration_id,
                payload.system_id,
            )

    def check_completeness(self) -> bool:
        """
        Return True if all required sections are "complete".

        A section with no bound reference is "incomplete".
        Sections bound but with ref_record.complete=False are "incomplete".
        """
        with self._lock:
            for section in _ALL_REQUIRED_SECTIONS:
                ref_tuple = self._section_bindings.get(section)
                if ref_tuple is None:
                    return False
                # Check completeness based on section type
                if section == ConformitySection.TECHNICAL_DOCUMENTATION:
                    if self._art11_ref is None or not self._art11_ref.complete:
                        return False
                elif section == ConformitySection.RISK_MANAGEMENT:
                    if self._art9_ref is None or not self._art9_ref.complete:
                        return False
                elif section == ConformitySection.HUMAN_OVERSIGHT:
                    if self._art14_ref is None or not self._art14_ref.complete:
                        return False
                # Sections with no completeness flag are considered complete if bound
            return True

    def missing_sections(self) -> List[ConformitySection]:
        """
        Return sections that are incomplete or not yet registered.
        """
        with self._lock:
            missing: List[ConformitySection] = []
            for section in _ALL_REQUIRED_SECTIONS:
                ref_tuple = self._section_bindings.get(section)
                if ref_tuple is None:
                    missing.append(section)
                    continue
                # Check completeness based on section type
                if section == ConformitySection.TECHNICAL_DOCUMENTATION:
                    if self._art11_ref is None or not self._art11_ref.complete:
                        missing.append(section)
                elif section == ConformitySection.RISK_MANAGEMENT:
                    if self._art9_ref is None or not self._art9_ref.complete:
                        missing.append(section)
                elif section == ConformitySection.HUMAN_OVERSIGHT:
                    if self._art14_ref is None or not self._art14_ref.complete:
                        missing.append(section)
            return missing

    def generate_pack(
        self,
        system_id: str,
        provider_name: str,
        trace_id: Optional[str] = None,
        turn_number: int = 1,
    ) -> Art1629ConformityPack:
        """
        Produce a complete Art1629ConformityPack snapshot.

        pack_complete reflects check_completeness() at generation time.
        Emits ImmutableEventLog events for each section bound.
        Does NOT raise on incomplete sections — pack_complete will be False.

        Args:
            system_id: AI system identifier.
            provider_name: Legal name of the provider.
            trace_id: Optional trace ID for event emission.
            turn_number: Turn number for event emission.

        Returns:
            Art1629ConformityPack snapshot.
        """
        with self._lock:
            complete = self.check_completeness()
            if not complete:
                missing = self.missing_sections()
                if self._event_log and trace_id:
                    self._emit_event(
                        event_type="art1629_pack_incomplete_violation",
                        payload={
                            "pack_id": "",
                            "system_id": system_id,
                            "missing_sections": [s.value for s in missing],
                            "attempted_at": datetime.now(timezone.utc).isoformat(),
                            "article_ref": "Art 16-29",
                        },
                        trace_id=trace_id,
                        turn_number=turn_number,
                        sequence=1,
                    )
                # Emit ControlViolationRecord for incomplete pack
                if self._control_writer:
                    self._emit_violation(
                        pack_id="",
                        system_id=system_id,
                        missing_sections=[s.value for s in missing],
                        detected_at=datetime.now(timezone.utc).isoformat(),
                    )

            generated_at = datetime.now(timezone.utc).isoformat()
            valid_until = (
                datetime.now(timezone.utc) + self._PACKAGE_VALIDITY_PERIOD
            ).isoformat()

            # Build section records
            sections: List[ConformityPackSection] = []

            # TECHNICAL_DOCUMENTATION (Art 11)
            if self._art11_ref:
                sections.append(ConformityPackSection(
                    section=ConformitySection.TECHNICAL_DOCUMENTATION,
                    status="complete" if self._art11_ref.complete else "incomplete",
                    ref_record=self._art11_ref,
                    article_ref=self._art11_ref.article_ref,
                    last_updated=generated_at,
                ))

            # RISK_MANAGEMENT (Art 9)
            if self._art9_ref:
                sections.append(ConformityPackSection(
                    section=ConformitySection.RISK_MANAGEMENT,
                    status="complete" if self._art9_ref.complete else "incomplete",
                    ref_record=self._art9_ref,
                    article_ref=self._art9_ref.article_ref,
                    last_updated=generated_at,
                ))

            # DATA_GOVERNANCE (Art 10)
            if self._art10_ref:
                sections.append(ConformityPackSection(
                    section=ConformitySection.DATA_GOVERNANCE,
                    status="complete" if self._art10_ref.complete else "incomplete",
                    ref_record=self._art10_ref,
                    article_ref=self._art10_ref.article_ref,
                    last_updated=generated_at,
                ))

            # TRANSPARENCY (Art 13)
            if self._art13_ref:
                sections.append(ConformityPackSection(
                    section=ConformitySection.TRANSPARENCY,
                    status="complete" if self._art13_ref.complete else "incomplete",
                    ref_record=self._art13_ref,
                    article_ref=self._art13_ref.article_ref,
                    last_updated=generated_at,
                ))

            # HUMAN_OVERSIGHT (Art 14)
            if self._art14_ref:
                sections.append(ConformityPackSection(
                    section=ConformitySection.HUMAN_OVERSIGHT,
                    status="complete" if self._art14_ref.complete else "incomplete",
                    ref_record=self._art14_ref,
                    article_ref=self._art14_ref.article_ref,
                    last_updated=generated_at,
                ))

            # ACCURACY_ROBUSTNESS (Art 15)
            if self._art15_ref:
                sections.append(ConformityPackSection(
                    section=ConformitySection.ACCURACY_ROBUSTNESS,
                    status="complete" if self._art15_ref.complete else "incomplete",
                    ref_record=self._art15_ref,
                    article_ref=self._art15_ref.article_ref,
                    last_updated=generated_at,
                ))

            # CE_MARKING_ATTESTATION (Art 19)
            if self._ce_attestation:
                sections.append(ConformityPackSection(
                    section=ConformitySection.CE_MARKING_ATTESTATION,
                    status="complete",
                    ref_record=self._ce_attestation,
                    article_ref=self._ce_attestation.article_ref,
                    last_updated=generated_at,
                ))

            # EU_DECLARATION (Art 18)
            if self._eu_declaration:
                sections.append(ConformityPackSection(
                    section=ConformitySection.EU_DECLARATION,
                    status="complete",
                    ref_record=self._eu_declaration,
                    article_ref=self._eu_declaration.article_ref,
                    last_updated=generated_at,
                ))

            # EU_DATABASE_REGISTRATION (Art 20/23)
            if self._eu_db_payload:
                sections.append(ConformityPackSection(
                    section=ConformitySection.EU_DATABASE_REGISTRATION,
                    status="complete",
                    ref_record=self._eu_db_payload,
                    article_ref=self._eu_db_payload.article_ref,
                    last_updated=generated_at,
                ))

            # Generate pack ID
            pack_id = f"art16-29-{uuid.uuid4().hex[:12]}"

            # Build article refs tuple
            article_refs = tuple(sorted(set(
                s.article_ref for s in sections
            )))

            # Create pack
            pack = Art1629ConformityPack(
                pack_id=pack_id,
                system_id=system_id,
                provider_name=provider_name,
                sections=tuple(sections),
                pack_complete=complete,
                generated_at=generated_at,
                valid_until=valid_until,
                regulatory_framework="EU AI Act (EU) 2024/1689",
                pack_hash="",  # Will be computed after creation
                article_refs=article_refs,
            )

            # Compute hash
            pack_hash = pack.compute_hash()
            # Rebuild pack with hash ( dataclass is frozen, use object.__setattr__)
            pack = Art1629ConformityPack(
                pack_id=pack.pack_id,
                system_id=pack.system_id,
                provider_name=pack.provider_name,
                sections=pack.sections,
                pack_complete=pack.pack_complete,
                generated_at=pack.generated_at,
                valid_until=pack.valid_until,
                regulatory_framework=pack.regulatory_framework,
                pack_hash=pack_hash,
                article_refs=pack.article_refs,
            )

            # Store pack
            self._packages[pack_id] = pack

            # Emit events
            if trace_id:
                for section in sections:
                    self._emit_event(
                        event_type="art1629_pack_section_bound",
                        payload={
                            "pack_id": pack_id,
                            "system_id": system_id,
                            "section": section.section.value,
                            "ref_record_ref": str(section.ref_record),
                            "bound_by": "system",
                            "bound_at": generated_at,
                        },
                        trace_id=trace_id,
                        turn_number=turn_number,
                        sequence=1,
                    )

                self._emit_event(
                    event_type="art1629_pack_generated",
                    payload={
                        "pack_id": pack_id,
                        "system_id": system_id,
                        "provider_name": provider_name,
                        "pack_complete": True,
                        "section_count": len(sections),
                        "generated_at": generated_at,
                    },
                    trace_id=trace_id,
                    turn_number=turn_number,
                    sequence=2,
                )

            return pack

    def export_pack(
        self,
        pack_id: str,
        format: ExportFormat,
        exported_by: str = "system",
        trace_id: Optional[str] = None,
        turn_number: int = 1,
    ) -> ConformityPackExportResult:
        """
        Export the pack to file.

        Raises ValueError if pack not found.
        Raises PackExportError if export fails.

        Args:
            pack_id: Pack to export.
            format: Export format (JSON, PDF, or ZIP_BUNDLE).
            exported_by: Actor/system performing the export.
            trace_id: Optional trace ID for event emission.
            turn_number: Turn number for event emission.

        Returns:
            ConformityPackExportResult with file location and integrity hash.
        """
        with self._lock:
            if pack_id not in self._packages:
                raise PackNotFoundError(f"Pack '{pack_id}' not found")

            pack = self._packages[pack_id]

        if trace_id:
            export_id = f"exp-{uuid.uuid4().hex[:12]}"
            self._emit_event(
                event_type="art1629_pack_export_requested",
                payload={
                    "pack_id": pack_id,
                    "export_id": export_id,
                    "format": format.value,
                    "requested_by": exported_by,
                    "requested_at": datetime.now(timezone.utc).isoformat(),
                },
                trace_id=trace_id,
                turn_number=turn_number,
                sequence=1,
            )

        try:
            timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            base_name = f"art16-29_{pack.system_id}_{timestamp}"

            if format == ExportFormat.JSON:
                file_path = self._export_json(pack, base_name)
            elif format == ExportFormat.PDF:
                file_path = self._export_pdf(pack, base_name)
            else:  # ZIP_BUNDLE
                file_path = self._export_zip(pack, base_name)
        except Exception as e:
            raise PackExportError(f"Export failed: {e}") from e

        # Compute file hash and size
        file_hash = self._compute_file_hash(file_path)
        file_size = Path(file_path).stat().st_size

        exported_at = datetime.now(timezone.utc).isoformat()

        result = ConformityPackExportResult(
            export_id=export_id,
            pack_id=pack_id,
            format=format,
            file_path=file_path,
            file_hash=file_hash,
            file_size_bytes=file_size,
            exported_at=exported_at,
            exported_by=exported_by,
            includes_artifacts=True,
        )

        with self._lock:
            self._exports[export_id] = result

        if trace_id:
            self._emit_event(
                event_type="art1629_pack_export_completed",
                payload={
                    "export_id": export_id,
                    "pack_id": pack_id,
                    "format": format.value,
                    "file_path": file_path,
                    "file_hash": file_hash,
                    "file_size_bytes": file_size,
                    "exported_at": exported_at,
                },
                trace_id=trace_id,
                turn_number=turn_number,
                sequence=2,
            )

        return result

    def get_pack(self, pack_id: str) -> Art1629ConformityPack:
        """
        Retrieve pack by ID.

        Raises PackNotFoundError if pack not found.
        """
        with self._lock:
            if pack_id not in self._packages:
                raise PackNotFoundError(f"Pack '{pack_id}' not found")
            return self._packages[pack_id]

    def list_packs(
        self,
        system_id: Optional[str] = None,
        pack_complete: Optional[bool] = None,
    ) -> List[Art1629ConformityPack]:
        """
        List packs, optionally filtered.

        Args:
            system_id: Filter by system ID.
            pack_complete: Filter by completion status.

        Returns:
            List of matching Art1629ConformityPack objects.
        """
        with self._lock:
            packs = list(self._packages.values())

        if system_id:
            packs = [p for p in packs if p.system_id == system_id]

        if pack_complete is not None:
            packs = [p for p in packs if p.pack_complete == pack_complete]

        return sorted(packs, key=lambda p: p.generated_at, reverse=True)

    # -----------------------------------------------------------------------
    # Private: Export helpers
    # -----------------------------------------------------------------------

    def _export_json(
        self,
        pack: Art1629ConformityPack,
        base_name: str,
    ) -> str:
        """Export pack to JSON format."""
        file_path = str(self._output_dir / f"{base_name}.json")

        export_data = pack.to_dict()

        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(export_data, f, indent=2, ensure_ascii=False)

        return file_path

    def _export_pdf(
        self,
        pack: Art1629ConformityPack,
        base_name: str,
    ) -> str:
        """
        Export pack to PDF format.

        Note: This generates a structured text file with .pdf extension.
        For production use, integrate with a PDF generation library.
        """
        file_path = str(self._output_dir / f"{base_name}.pdf")

        content = self._generate_pdf_content(pack)

        with open(file_path, "w", encoding="utf-8") as f:
            f.write(content)

        return file_path

    def _export_zip(
        self,
        pack: Art1629ConformityPack,
        base_name: str,
    ) -> str:
        """Export pack as ZIP bundle with all artifacts embedded."""
        zip_file_path = str(self._output_dir / f"{base_name}.zip")

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)

            # Write main pack manifest
            manifest_path = temp_path / "pack_manifest.json"
            with open(manifest_path, "w", encoding="utf-8") as f:
                json.dump(pack.to_dict(), f, indent=2, ensure_ascii=False)

            # Write sections
            sections_dir = temp_path / "sections"
            sections_dir.mkdir(parents=True, exist_ok=True)

            for section in pack.sections:
                section_path = sections_dir / f"{section.section.value}.json"
                with open(section_path, "w", encoding="utf-8") as f:
                    json.dump(section.to_dict(), f, indent=2, ensure_ascii=False)

            # Write README for regulator
            readme_path = temp_path / "README_ART16-29.txt"
            with open(readme_path, "w", encoding="utf-8") as f:
                f.write(self._generate_readme(pack))

            # Create ZIP archive
            with zipfile.ZipFile(zip_file_path, 'w', zipfile.ZIP_DEFLATED) as zf:
                for fp in temp_path.rglob("*"):
                    if fp.is_file():
                        arcname = fp.relative_to(temp_path)
                        zf.write(fp, arcname)

        return zip_file_path

    def _generate_pdf_content(self, pack: Art1629ConformityPack) -> str:
        """Generate PDF-ready content string."""
        lines = [
            "=" * 80,
            "EU AI ACT ARTICLE 16-29 CONFORMITY PACK",
            "Regulation (EU) 2024/1689 - High-Risk AI System Compliance",
            "=" * 80,
            "",
            f"Pack ID: {pack.pack_id}",
            f"System ID: {pack.system_id}",
            f"Provider: {pack.provider_name}",
            "",
            "-" * 80,
            "PACKAGE STATUS",
            "-" * 80,
            f"Complete: {pack.pack_complete}",
            f"Generated At: {pack.generated_at}",
            f"Valid Until: {pack.valid_until}",
            "",
            "-" * 80,
            "SECTIONS",
            "-" * 80,
        ]

        for section in pack.sections:
            lines.append(f"  {section.section.value}: {section.status} ({section.article_ref})")

        lines.extend([
            "",
            "-" * 80,
            "INTEGRITY VERIFICATION",
            "-" * 80,
            f"Pack Hash (SHA256): {pack.pack_hash}",
            f"Regulatory Framework: {pack.regulatory_framework}",
            "",
            "-" * 80,
            "ARTICLE REFERENCES",
            "-" * 80,
        ])

        for ref in pack.article_refs:
            lines.append(f"  - {ref}")

        lines.extend([
            "",
            "=" * 80,
            "END OF PACKAGE",
            "=" * 80,
        ])

        return "\n".join(lines)

    def _generate_readme(self, pack: Art1629ConformityPack) -> str:
        """Generate README file for regulator."""
        return f"""
================================================================================
EU AI ACT ARTICLE 16-29 CONFORMITY PACK - README
================================================================================

Pack ID: {pack.pack_id}
System: {pack.system_id}
Provider: {pack.provider_name}

================================================================================
CONTENTS
================================================================================

This ZIP bundle contains:

1. pack_manifest.json - Complete pack manifest with all metadata
2. sections/ - Directory containing individual section records
3. README_ANPD.txt - This README file

================================================================================
VERIFICATION INSTRUCTIONS
================================================================================

To verify package integrity:

1. Extract all files from this ZIP archive
2. Open pack_manifest.json
3. Verify the pack_hash matches the computed SHA256 of pack contents
4. Verify each section's ref_record matches the referenced compliance artifacts

================================================================================
REGULATORY FRAMEWORK
================================================================================

This package is submitted under:
- EU AI Act Regulation (EU) 2024/1689, Articles 16-29
- Covers: Technical Documentation (Art 11), Risk Management (Art 9),
  Data Governance (Art 10), Transparency (Art 13), Human Oversight (Art 14),
  Accuracy/Robustness (Art 15), CE Marking (Art 19), EU Declaration (Art 18),
  EU Database Registration (Art 20/23)

Package assembled: {pack.generated_at}
Valid until: {pack.valid_until}

================================================================================
"""

    # -----------------------------------------------------------------------
    # Private: Utility helpers
    # -----------------------------------------------------------------------

    def _compute_file_hash(self, file_path: str) -> str:
        """Compute SHA256 hash of file."""
        sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha256.update(chunk)
        return sha256.hexdigest()