# WQ-UNI-245
"""
runtime/compliance/eu_ai_act/art16_29_event_types.py -- WQ-UNI-245

EU AI Act Article 16-29 Conformity Pack — ImmutableEventLog EventType Additions.

Adds the five Art-16-29 conformity pack event types to the EventType enum
and updates the category() method accordingly.

Authority: WQ-UNI-245 architect design (2026-04-17)
WQ-UNI-191: ImmutableEventLog
WQ-UNI-204: region/jurisdiction binding
"""

from __future__ import annotations

from src.protocols.runtime.state.immutable_event_log import EventType


# ---------------------------------------------------------------------------
# WQ-UNI-245: EU AI Act Art 16-29 conformity pack event type additions
# ---------------------------------------------------------------------------

# --- category: action ---
art1629_pack_section_bound = "art1629_pack_section_bound"
    # A section reference has been bound to the pack generator.
    # Required payload fields: pack_id, system_id, section, ref_record_ref,
    #   bound_by, bound_at (ISO8601 UTC).

art1629_pack_generated = "art1629_pack_generated"
    # A complete Art 16-29 conformity pack has been generated.
    # Required payload fields: pack_id, system_id, provider_name,
    #   pack_complete (bool), section_count, generated_at.

art1629_pack_export_requested = "art1629_pack_export_requested"
    # An export of the conformity pack has been requested.
    # Required payload fields: pack_id, export_id, format, requested_by, requested_at.

art1629_pack_export_completed = "art1629_pack_export_completed"
    # A conformity pack export has completed successfully.
    # Required payload fields: export_id, pack_id, format, file_path,
    #   file_hash, file_size_bytes, exported_at.

# --- category: violation ---
art1629_pack_incomplete_violation = "art1629_pack_incomplete_violation"
    # A pack generation or CE attestation was attempted with incomplete sections.
    # Required payload fields: pack_id, system_id, missing_sections (list),
    #   attempted_at, article_ref.


# ---------------------------------------------------------------------------
# Category assignment helper
# ---------------------------------------------------------------------------

def art1629_category(event_type: str) -> str:
    """
    Return the category for a WQ-UNI-245 Art 16-29 event type.

    Returns one of: "action", "violation", "unknown".
    """
    _action = {
        art1629_pack_section_bound,
        art1629_pack_generated,
        art1629_pack_export_requested,
        art1629_pack_export_completed,
    }
    _violation = {art1629_pack_incomplete_violation}

    if event_type in _action:
        return "action"
    if event_type in _violation:
        return "violation"
    return "unknown"


# ---------------------------------------------------------------------------
# Required payload fields per event type
# ---------------------------------------------------------------------------

ART1629_PACK_SECTION_BOUND_PAYLOAD_FIELDS: frozenset[str] = frozenset({
    "pack_id",
    "system_id",
    "section",
    "ref_record_ref",
    "bound_by",
    "bound_at",
})

ART1629_PACK_GENERATED_PAYLOAD_FIELDS: frozenset[str] = frozenset({
    "pack_id",
    "system_id",
    "provider_name",
    "pack_complete",
    "section_count",
    "generated_at",
})

ART1629_PACK_EXPORT_REQUESTED_PAYLOAD_FIELDS: frozenset[str] = frozenset({
    "pack_id",
    "export_id",
    "format",
    "requested_by",
    "requested_at",
})

ART1629_PACK_EXPORT_COMPLETED_PAYLOAD_FIELDS: frozenset[str] = frozenset({
    "export_id",
    "pack_id",
    "format",
    "file_path",
    "file_hash",
    "file_size_bytes",
    "exported_at",
})

ART1629_PACK_INCOMPLETE_VIOLATION_PAYLOAD_FIELDS: frozenset[str] = frozenset({
    "pack_id",
    "system_id",
    "missing_sections",
    "attempted_at",
    "article_ref",
})