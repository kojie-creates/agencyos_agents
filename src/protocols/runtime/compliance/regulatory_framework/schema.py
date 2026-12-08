# WQ-UNI-3545
"""
Regulatory Framework Schema — WQ-UNI-3545.

Defines frozen dataclasses and enumerations for the regulatory framework
ingestion pipeline covering framework versioning, control mapping, and
staleness detection.

Design constraints:
  1. All types are frozen — no mutation after construction.
  2. All enum values are explicit strings — no inference or defaults.
  3. All dataclasses expose to_dict() for serialization.
  4. All timestamps are ISO8601 UTC strings.
  5. No dependency on runtime/compliance/frameworks/.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class ControlCategory(str, enum.Enum):
    """Classification of a framework control."""
    PROHIBITED_PRACTICE = "prohibited_practice"
    RISK_MANAGEMENT = "risk_management"
    TRANSPARENCY = "transparency"
    DOCUMENTATION = "documentation"
    HUMAN_OVERSIGHT = "human_oversight"
    ACCURACY_ROBUSTNESS = "accuracy_robustness"
    DATA_GOVERNANCE = "data_governance"
    RECORD_KEEPING = "record_keeping"
    CONFORMITY = "conformity"
    PENALTIES = "penalties"
    OTHER = "other"


class MappingType(str, enum.Enum):
    """How a framework control maps to an internal rule."""
    DIRECT = "direct"
    PARTIAL = "partial"
    REFERENCE = "reference"
    NOT_MAPPED = "not_mapped"


class StalenessStatus(str, enum.Enum):
    """Staleness state of a mapping."""
    CURRENT = "current"
    STALE = "stale"
    UNDER_REVIEW = "under_review"
    SUPERSEDED = "superseded"


# ---------------------------------------------------------------------------
# Framework Data Model
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FrameworkDefinition:
    """
    Identifies a regulatory framework — jurisdiction-agnostic identifier.

    Example: framework_id="EU_AI_ACT", name="EU AI Act", jurisdiction="EU"
    """
    framework_id: str
    name: str
    jurisdiction: str
    authority: str
    description: str
    created_at: str
    updated_at: str

    def to_dict(self) -> dict:
        return {
            "framework_id": self.framework_id,
            "name": self.name,
            "jurisdiction": self.jurisdiction,
            "authority": self.authority,
            "description": self.description,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class Control:
    """
    A single requirement/control within a specific framework version.

    Example: control_id="EU_AI_ACT_v2024_Art5", control_ref="Article 5"
    """
    control_id: str
    framework_id: str
    version_id: str
    control_ref: str
    title: str
    description: str
    category: ControlCategory

    def to_dict(self) -> dict:
        return {
            "control_id": self.control_id,
            "framework_id": self.framework_id,
            "version_id": self.version_id,
            "control_ref": self.control_ref,
            "title": self.title,
            "description": self.description,
            "category": self.category.value,
        }


@dataclass(frozen=True)
class FrameworkVersion:
    """
    A specific published version of a regulatory framework.

    Multiple version records for the same framework_id create the
    version chain.  is_latest is auto-managed by IngestionEngine.
    """
    version_id: str
    framework_id: str
    version_label: str
    published_date: str
    effective_date: str
    controls: tuple[Control, ...]
    change_summary: str
    source_ref: str
    is_latest: bool
    ingested_at: str

    def to_dict(self) -> dict:
        return {
            "version_id": self.version_id,
            "framework_id": self.framework_id,
            "version_label": self.version_label,
            "published_date": self.published_date,
            "effective_date": self.effective_date,
            "controls": [c.to_dict() for c in self.controls],
            "change_summary": self.change_summary,
            "source_ref": self.source_ref,
            "is_latest": self.is_latest,
            "ingested_at": self.ingested_at,
        }


# ---------------------------------------------------------------------------
# Mapping Data Model
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ControlMapping:
    """
    Links a framework control to an internal governance rule.

    Mutability handled by creating new MappingVersion records on changes.
    """
    mapping_id: str
    framework_id: str
    version_id: str
    control_id: str
    internal_rule_id: str
    mapping_type: MappingType
    rationale: str
    mapped_by: str
    staleness: StalenessStatus
    created_at: str
    updated_at: str

    def to_dict(self) -> dict:
        return {
            "mapping_id": self.mapping_id,
            "framework_id": self.framework_id,
            "version_id": self.version_id,
            "control_id": self.control_id,
            "internal_rule_id": self.internal_rule_id,
            "mapping_type": self.mapping_type.value,
            "rationale": self.rationale,
            "mapped_by": self.mapped_by,
            "staleness": self.staleness.value,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class MappingVersion:
    """
    Immutable snapshot of a ControlMapping at a point in time.

    Created whenever a mapping is updated. The chain of MappingVersion
    records for a mapping_id forms the audit trail.
    """
    mapping_version_id: str
    mapping_id: str
    version_number: int
    change_description: str
    previous_snapshot: dict
    changed_by: str
    changed_at: str

    def to_dict(self) -> dict:
        return {
            "mapping_version_id": self.mapping_version_id,
            "mapping_id": self.mapping_id,
            "version_number": self.version_number,
            "change_description": self.change_description,
            "previous_snapshot": self.previous_snapshot,
            "changed_by": self.changed_by,
            "changed_at": self.changed_at,
        }


# ---------------------------------------------------------------------------
# Report Types
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class StalenessReport:
    """
    Output of StalenessDetector.check_staleness().
    """
    report_id: str
    generated_at: str
    framework_id: str | None
    total_mappings: int
    stale_count: int
    under_review_count: int
    superseded_count: int
    stale_mappings: tuple[ControlMapping, ...]

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "generated_at": self.generated_at,
            "framework_id": self.framework_id,
            "total_mappings": self.total_mappings,
            "stale_count": self.stale_count,
            "under_review_count": self.under_review_count,
            "superseded_count": self.superseded_count,
            "stale_mappings": [m.to_dict() for m in self.stale_mappings],
        }


@dataclass(frozen=True)
class VersionDiff:
    """
    Output of IngestionEngine.get_diff() — shows what changed
    between two versions.
    """
    framework_id: str
    version_id_a: str
    version_id_b: str
    controls_added: tuple[Control, ...]
    controls_removed: tuple[Control, ...]
    controls_modified: tuple[Control, ...]
    summary: str

    def to_dict(self) -> dict:
        return {
            "framework_id": self.framework_id,
            "version_id_a": self.version_id_a,
            "version_id_b": self.version_id_b,
            "controls_added": [c.to_dict() for c in self.controls_added],
            "controls_removed": [c.to_dict() for c in self.controls_removed],
            "controls_modified": [c.to_dict() for c in self.controls_modified],
            "summary": self.summary,
        }


@dataclass(frozen=True)
class IngestionReport:
    """
    Returned by IngestionEngine after ingesting a framework version.
    Summarizes what was ingested and its relationship to prior versions.
    """
    report_id: str
    generated_at: str
    framework_id: str
    version_id: str
    controls_ingested: int
    is_new_framework: bool
    is_new_version: bool
    prior_version_id: str | None
    diff_from_prior: VersionDiff | None

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "generated_at": self.generated_at,
            "framework_id": self.framework_id,
            "version_id": self.version_id,
            "controls_ingested": self.controls_ingested,
            "is_new_framework": self.is_new_framework,
            "is_new_version": self.is_new_version,
            "prior_version_id": self.prior_version_id,
            "diff_from_prior": self.diff_from_prior.to_dict() if self.diff_from_prior else None,
        }
