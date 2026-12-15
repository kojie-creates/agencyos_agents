# WQ-UNI-087
"""
EU AI Act Article 11 — Technical Documentation Package.

Implements the technical documentation package required by EU AI Act Article 11
and Annex IV for high-risk AI systems. Providers must draw up comprehensive
technical documentation before placing a high-risk AI system on the market or
putting it into service.

Annex IV required documentation structure:
  1. General description of the AI system
  2. Detailed description of elements, development process, and design choices
  3. Monitoring, functioning, and control of the AI system
  4. Logging capabilities
  5. Human oversight measures
  6. Accuracy, robustness, and cybersecurity specifications (accuracy metrics)
  7. Cybersecurity measures
  8. Risk management documentation

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in outputs.
  4. All required Annex IV sections must be explicitly present and marked
     complete before a package is considered complete.
  5. All records carry last_updated ISO8601 timestamp.
  6. Generated package carries generated_at ISO8601 UTC timestamp.
  7. No downstream system may rely on an incomplete package.

Integration:
  - Depends on: WQ-UNI-011 (EU AI Act compliance layer — closed)
  - Resolves gap GAP-011-002 (ART-11 EU AI Act technical documentation)
  - Framework reference: EU AI Act Regulation (EU) 2024/1689, Article 11 + Annex IV
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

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
# Annex IV Section Registry
# ---------------------------------------------------------------------------

class DocumentationSection(str, enum.Enum):
    """
    Enumeration of required Annex IV documentation sections under EU AI Act
    Article 11 and Annex IV.

    Each value corresponds to a distinct Annex IV structural requirement that
    must be satisfied for a complete technical documentation package.
    """
    GENERAL_DESCRIPTION = "general_description"
    DETAILED_DESCRIPTION = "detailed_description"
    MONITORING = "monitoring"
    LOGGING = "logging"
    HUMAN_OVERSIGHT = "human_oversight"
    ACCURACY_METRICS = "accuracy_metrics"
    CYBERSECURITY = "cybersecurity"
    RISK_MANAGEMENT = "risk_management"


_ALL_REQUIRED_SECTIONS: frozenset[DocumentationSection] = frozenset(
    DocumentationSection
)


# ---------------------------------------------------------------------------
# Core types — all frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TechnicalDocumentRecord:
    """
    Immutable record representing a single Annex IV documentation section.

    Fields:
        section:         The DocumentationSection this record satisfies.
        content_summary: Non-empty summary of the documentation content for
                         this section. Must be a factual description derived
                         from validated system artifacts.
        last_updated:    ISO8601 timestamp of the last update to this record.
        complete:        True if this section's documentation is complete and
                         ready for the technical documentation package.
        article_ref:     The specific Annex IV reference this satisfies
                         (e.g. "Annex IV, Section 1").
    """
    section: DocumentationSection
    content_summary: str
    last_updated: str
    complete: bool
    article_ref: str

    def to_dict(self) -> dict:
        return {
            "section": self.section.value,
            "content_summary": self.content_summary,
            "last_updated": self.last_updated,
            "complete": self.complete,
            "article_ref": self.article_ref,
        }


@dataclass(frozen=True)
class ART11TechnicalDocPackage:
    """
    Immutable, Annex IV-compliant technical documentation package.

    Represents the complete assembled technical documentation for a high-risk
    AI system as required by EU AI Act Article 11. Only generated when all
    required Annex IV sections are present and marked complete.

    Fields:
        system_id:        Identifier for the high-risk AI system this package
                          documents.
        records:          List of TechnicalDocumentRecord — one per Annex IV
                          section. All sections must be complete.
        package_complete: True only if all required Annex IV sections are
                          present and each record has complete=True.
        generated_at:     ISO8601 UTC timestamp of package generation.
    """
    system_id: str
    records: list[TechnicalDocumentRecord]
    package_complete: bool
    generated_at: str

    def get_record(
        self, section: DocumentationSection
    ) -> TechnicalDocumentRecord | None:
        """Return the record for the given section, or None if absent."""
        for r in self.records:
            if r.section == section:
                return r
        return None

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "records": [r.to_dict() for r in self.records],
            "package_complete": self.package_complete,
            "generated_at": self.generated_at,
        }


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class ART11TechnicalDocEngine:
    """
    Assembles and validates the Annex IV technical documentation package
    required by EU AI Act Article 11 for high-risk AI systems.

    Responsibilities:
      - add_section():       Register a TechnicalDocumentRecord for a section.
      - check_completeness(): Return True if all Annex IV sections are present
                              and each has complete=True.
      - generate_package():  Produce an ART11TechnicalDocPackage snapshot.
      - missing_sections():  Return sections not yet registered or not complete.

    Thread-safe: internal state is protected by a reentrant lock.

    Admissibility rules:
      - A section added a second time replaces the previous record for that
        section (last-write-wins — callers must supply validated records).
      - generate_package() always reflects the current state at call time.
      - package_complete is derived strictly from record state — never asserted
        or assumed by the caller.
    """

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._lock = threading.RLock()
        self._records: dict[DocumentationSection, TechnicalDocumentRecord] = {}
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

    def _emit_violation(
        self,
        system_id: str,
        missing_sections: List[DocumentationSection],
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for ART-11 documentation gaps."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-015",
            rule_id="art11-documentation-gap",
            actor_id=system_id,
            violation_type="art11_documentation_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; ART-11 engine emission",
        )
        trace_id = f"art11-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def add_section(self, record: TechnicalDocumentRecord) -> None:
        """
        Register or replace the TechnicalDocumentRecord for a section.

        Args:
            record: A TechnicalDocumentRecord for the section to add.
                    If a record for record.section already exists, it is
                    replaced with the new record.
        """
        with self._lock:
            self._records[record.section] = record

    def check_completeness(self) -> bool:
        """
        Return True if all required Annex IV sections are registered and each
        has complete=True; False otherwise.

        A package is complete only when:
          - All DocumentationSection values are present.
          - Each registered record has complete=True.
        """
        with self._lock:
            for section in _ALL_REQUIRED_SECTIONS:
                record = self._records.get(section)
                if record is None or not record.complete:
                    return False
            return True

    def missing_sections(self) -> List[DocumentationSection]:
        """
        Return the list of DocumentationSection values that are either:
          - Not yet registered, or
          - Registered but with complete=False.

        Returns an empty list when check_completeness() would return True.
        """
        with self._lock:
            missing: List[DocumentationSection] = []
            for section in _ALL_REQUIRED_SECTIONS:
                record = self._records.get(section)
                if record is None or not record.complete:
                    missing.append(section)
            return missing

    def generate_package(self, system_id: str) -> ART11TechnicalDocPackage:
        """
        Generate a snapshot ART11TechnicalDocPackage for the given system.

        The package reflects all currently registered records. package_complete
        is derived from check_completeness() — callers must not assume it is
        True.

        Args:
            system_id: Identifier for the high-risk AI system being documented.

        Returns:
            An ART11TechnicalDocPackage with:
              - records: All currently registered TechnicalDocumentRecord items.
              - package_complete: True only if all sections are complete.
              - generated_at: ISO8601 UTC timestamp at the moment of generation.
        """
        with self._lock:
            records_snapshot = list(self._records.values())
            complete = self.check_completeness()
            generated_at = datetime.now(timezone.utc).isoformat()

        package = ART11TechnicalDocPackage(
            system_id=system_id,
            records=records_snapshot,
            package_complete=complete,
            generated_at=generated_at,
        )

        # Emit control violation when package is incomplete
        if not complete and self._control_writer:
            missing = self.missing_sections()
            self._emit_violation(system_id, missing, generated_at)

        return package
