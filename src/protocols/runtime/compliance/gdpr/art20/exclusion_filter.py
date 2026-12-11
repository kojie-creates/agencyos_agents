"""
GDPR Art 20(3) Exclusion Filter — WQ-UNI-401.

Deterministic filter algorithm implementing Art 20(3) exclusion decision table:

| Condition | Exclusion Type | Legal Basis | Action |
|-----------|---------------|-------------|--------|
| `processing_basis == LEGAL_OBLIGATION` | `legal_obligation` | Art 20(3)(b) | Flag + exclude + document reference |
| `processing_basis == OFFICIAL_AUTHORITY` | `official_authority` | Art 20(3)(b) | Flag + exclude + document reference |
| `subject_id != data_record.owner_subject_id` | `other_subject_data` | Art 20(3)(a) | Filter out; log count only (NOT content) |
| `processing_method == "manual"` AND `filing_system == "paper"` | `non_automated` | Art 20(2) qualifier | Confirm inapplicability |

Constraints:
  1. No silent omissions — every filtered field must appear in exclusion_log
  2. Deterministic — same input always produces same exclusion result
  3. Other subject data — only count logged, never content (prevents re-identification)

Regulatory basis: GDPR Art 20(3)(a)-(b)
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Tuple

from src.protocols.runtime.compliance.gdpr.art20.schema import ExclusionRecord, ExclusionType


class OtherSubjectDataExclusionError(ValueError):
    """Raised when cross-subject data is detected during filtering."""
    pass


# ---------------------------------------------------------------------------
# Data Record Structure (input to exclusion filter)
# ---------------------------------------------------------------------------

@dataclass
class DataRecord:
    """
    A data record passed to the exclusion filter.

    Fields:
      record_id: Unique identifier for this record.
      owner_subject_id: Subject ID who provided this data.
      category: Data category (e.g. "profile", "preferences").
      fields: Dictionary of field names to values.
      processing_basis: basis under which this data is processed.
      legal_basis_reference: Legal reference (e.g. court order) if applicable.
      processing_method: "automated" or "manual".
      filing_system: "digital" or "paper".
    """
    record_id: str
    owner_subject_id: str
    category: str
    fields: dict
    processing_basis: str    # "consent" | "contract" | "legal_obligation" | "official_authority"
    legal_basis_reference: str | None
    processing_method: str   # "automated" | "manual"
    filing_system: str       # "digital" | "paper"

    def to_dict(self) -> dict:
        return {
            "record_id": self.record_id,
            "owner_subject_id": self.owner_subject_id,
            "category": self.category,
            "fields": self.fields,
            "processing_basis": self.processing_basis,
            "legal_basis_reference": self.legal_basis_reference,
            "processing_method": self.processing_method,
            "filing_system": self.filing_system,
        }


# ---------------------------------------------------------------------------
# Exclusion Filter Result
# ---------------------------------------------------------------------------

@dataclass
class ExclusionFilterResult:
    """
    Result of applying Art 20(3) exclusions.

    Fields:
      included_records: Records that passed the exclusion filter (Art 20-eligible).
      exclusion_log: All exclusion events that were applied.
    """
    included_records: List[dict]
    exclusion_log: List[ExclusionRecord]


# ---------------------------------------------------------------------------
# Exclusion Filter Algorithm
# ---------------------------------------------------------------------------

def apply_art20_3_exclusions(
    request_id: uuid.UUID,
    subject_id: str,
    raw_data_records: List[dict],
) -> Tuple[List[dict], List[ExclusionRecord]]:
    """
    Apply Art 20(3) exclusion decision table to raw data records.

    This function is deterministic: the same input will always produce the same output.

    Parameters
    ----------
    request_id: The portability request this exclusion applies to.
    subject_id: The subject who made the portability request.
    raw_data_records: List of data record dictionaries to filter.

    Returns
    -------
    Tuple of (included_records, exclusion_log)

    Exclusion decision table:

    1. Art 20(3)(b) exclusions (applied BEFORE extraction):
       - LEGAL_OBLIGATION basis → exclude, document reference
       - OFFICIAL_AUTHORITY basis → exclude, document reference

    2. Art 20(3)(a) exclusion:
       - Owner subject ID != requesting subject ID → exclude, log count only (NOT content)

    3. Art 20(2) qualifier:
       - Manual processing + paper filing system → confirm inapplicability (no action needed)

    Constraints enforced:
      - No silent omissions: every filtered field appears in exclusion_log
      - Other subject data: only count logged, never content
      - Deterministic: same input → same output

    Usage::

        included, exclusion_log = apply_art20_3_exclusions(
            request_id=uuid.uuid4(),
            subject_id="subject_abc",
            raw_data_records=[
                {"record_id": "rec_001", "owner_subject_id": "subject_abc", ...},
                {"record_id": "rec_002", "owner_subject_id": "other_subject", ...},
            ],
        )
    """
    exclusion_log: List[ExclusionRecord] = []
    included_records: List[dict] = []

    for record in raw_data_records:
        # Normalize record to dict if DataRecord object
        record_dict = record.to_dict() if hasattr(record, 'to_dict') else record

        # Check Art 20(3)(b) exclusions FIRST (before any data access)
        processing_basis = record_dict.get("processing_basis", "")
        if processing_basis == "legal_obligation":
            exclusion_log.append(
                ExclusionRecord(
                    request_id=request_id,
                    record_id=record_dict.get("record_id", "unknown"),
                    field_or_tag=record_dict.get("category", "unknown"),
                    exclusion_type=ExclusionType.LEGAL_OBLIGATION,
                    legal_basis="Art 20(3)(b)",
                    obligation_reference=record_dict.get("legal_basis_reference"),
                    attribution_rule="processing_basis == legal_obligation",
                    excluded_at=datetime.now(timezone.utc),
                    excluded_by="exclusion_filter",
                )
            )
            continue  # Excluded, don't add to included_records

        if processing_basis == "official_authority":
            exclusion_log.append(
                ExclusionRecord(
                    request_id=request_id,
                    record_id=record_dict.get("record_id", "unknown"),
                    field_or_tag=record_dict.get("category", "unknown"),
                    exclusion_type=ExclusionType.OFFICIAL_AUTHORITY,
                    legal_basis="Art 20(3)(b)",
                    obligation_reference=record_dict.get("legal_basis_reference"),
                    attribution_rule="processing_basis == official_authority",
                    excluded_at=datetime.now(timezone.utc),
                    excluded_by="exclusion_filter",
                )
            )
            continue  # Excluded, don't add to included_records

        # Check Art 20(3)(a) exclusion: other subject's data
        owner_subject_id = record_dict.get("owner_subject_id", "")
        if owner_subject_id != subject_id:
            # Other subject data: only count logged, never content
            exclusion_log.append(
                ExclusionRecord(
                    request_id=request_id,
                    record_id=record_dict.get("record_id", "unknown"),
                    # field_or_tag is the category, NOT the content
                    field_or_tag=record_dict.get("category", "unknown"),
                    exclusion_type=ExclusionType.OTHER_SUBJECT_DATA,
                    legal_basis="Art 20(3)(a)",
                    obligation_reference=None,
                    attribution_rule="owner_subject_id != subject_id",
                    excluded_at=datetime.now(timezone.utc),
                    excluded_by="exclusion_filter",
                )
            )
            continue  # Excluded, don't add to included_records

        # Check Art 20(2) qualifier: manual processing with paper filing system
        processing_method = record_dict.get("processing_method", "")
        filing_system = record_dict.get("filing_system", "")
        if processing_method == "manual" and filing_system == "paper":
            # Non-automated processing: confirm inapplicability, no export action needed
            # Still log it for audit purposes
            exclusion_log.append(
                ExclusionRecord(
                    request_id=request_id,
                    record_id=record_dict.get("record_id", "unknown"),
                    field_or_tag=record_dict.get("category", "unknown"),
                    exclusion_type=ExclusionType.NON_AUTOMATED,
                    legal_basis="Art 20(2)",
                    obligation_reference=None,
                    attribution_rule="processing_method == manual AND filing_system == paper",
                    excluded_at=datetime.now(timezone.utc),
                    excluded_by="exclusion_filter",
                )
            )
            continue  # Inapplicable, don't include

        # All exclusions passed — include this record
        included_records.append(record_dict)

    return included_records, exclusion_log


def compute_exclusion_summary(exclusion_log: List[ExclusionRecord]) -> dict:
    """
    Compute a summary of exclusions from the exclusion log.

    Parameters
    ----------
    exclusion_log: List of ExclusionRecord from apply_art20_3_exclusions.

    Returns
    -------
    Dict with:
      - total_excluded: total records excluded
      - by_type: {exclusion_type: count}
      - by_legal_basis: {legal_basis: count}
    """
    summary: dict = {
        "total_excluded": len(exclusion_log),
        "by_type": {},
        "by_legal_basis": {},
    }

    for record in exclusion_log:
        # By type
        exclusion_type = record.exclusion_type.value
        summary["by_type"][exclusion_type] = summary["by_type"].get(exclusion_type, 0) + 1

        # By legal basis
        legal_basis = record.legal_basis
        summary["by_legal_basis"][legal_basis] = summary["by_legal_basis"].get(legal_basis, 0) + 1

    return summary
