"""
Synthetic Niti EVF Intake Instrument DOCX fixture generator — WQ-UNI-3093.

Generates valid DOCX ZIP bytes in memory using zipfile + string templates.
No python-docx dependency.

The generated DOCX structure mirrors what `parse_evf_docx` expects:
  - docProps/custom.xml  carries instrument_id + instrument_version
  - word/document.xml    carries a two-column table of field_id → value rows
    (this is the layout confirmed by inspection of the canonical reference doc)

Public API:
  build_synthetic_niti_docx(field_values, instrument_id, instrument_version,
                             include_sdt_tags) -> bytes
  build_untagged_niti_docx(instrument_id) -> bytes
  build_full_niti_docx_field_values() -> dict[str, str]
  build_v1_assessment_type_docx(assessment_type_raw) -> bytes
"""

from __future__ import annotations

import io
import zipfile

from src.protocols.runtime.evf._evf_domain_meta import (
    DOMAINS,
    DOMAIN_META,
    NITI_INSTRUMENT_ID,
    NITI_INSTRUMENT_VERSION,
    SESSION_FIELDS,
    all_expected_field_ids,
)

# ---------------------------------------------------------------------------
# DOCX skeleton templates (minimal valid OOXML)
# ---------------------------------------------------------------------------

_CONTENT_TYPES_XML = """\
<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml"
    ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/docProps/custom.xml"
    ContentType="application/vnd.openxmlformats-officedocument.custom-properties+xml"/>
</Types>
"""

_RELS_XML = """\
<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1"
    Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
    Target="word/document.xml"/>
  <Relationship Id="rId2"
    Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/custom-properties"
    Target="docProps/custom.xml"/>
</Relationships>
"""

_WORD_RELS_XML = """\
<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>
"""

_CUSTOM_PROPS_TEMPLATE = """\
<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"
            xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">
  <property fmtid="{{D5CDD505-2E9C-101B-9397-08002B2CF9AE}}" pid="2" name="instrument_id">
    <vt:lpwstr>{instrument_id}</vt:lpwstr>
  </property>
  <property fmtid="{{D5CDD505-2E9C-101B-9397-08002B2CF9AE}}" pid="3" name="instrument_version">
    <vt:lpwstr>{instrument_version}</vt:lpwstr>
  </property>
</Properties>
"""


def _build_table_rows_xml(field_values: dict[str, str]) -> str:
    """Render two-column table rows for each field_id present in field_values."""
    W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    rows: list[str] = []
    for fid, val in field_values.items():
        # Escape XML special chars in the value.
        safe_val = (
            val.replace("&", "&amp;")
               .replace("<", "&lt;")
               .replace(">", "&gt;")
               .replace('"', "&quot;")
        )
        rows.append(
            f'<w:tr xmlns:w="{W}">'
            f'<w:tc><w:p><w:r><w:t xml:space="preserve">{fid}</w:t></w:r></w:p></w:tc>'
            f'<w:tc><w:p><w:r><w:t xml:space="preserve">{safe_val}</w:t></w:r></w:p></w:tc>'
            f'</w:tr>'
        )
    return "\n".join(rows)


def _build_sdt_fields_xml(field_values: dict[str, str]) -> str:
    """Render <w:sdt> content-control blocks for each field_id."""
    W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    sdts: list[str] = []
    for fid, val in field_values.items():
        safe_val = (
            val.replace("&", "&amp;")
               .replace("<", "&lt;")
               .replace(">", "&gt;")
               .replace('"', "&quot;")
        )
        sdts.append(
            f'<w:sdt xmlns:w="{W}">'
            f'<w:sdtPr><w:tag w:val="{fid}"/></w:sdtPr>'
            f'<w:sdtContent><w:p><w:r><w:t xml:space="preserve">{safe_val}</w:t></w:r></w:p></w:sdtContent>'
            f'</w:sdt>'
        )
    return "\n".join(sdts)


def _build_document_xml(
    field_values: dict[str, str],
    include_sdt_tags: bool = False,
) -> str:
    """
    Build word/document.xml content.

    When include_sdt_tags=True: embeds <w:sdt> blocks (future SDT path).
    When include_sdt_tags=False: embeds a two-column <w:tbl> (table path,
    matches EVF_DOCX_form_canonical_field_IDs_v2.docx layout).
    """
    W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    if include_sdt_tags:
        body_content = _build_sdt_fields_xml(field_values)
    else:
        rows = _build_table_rows_xml(field_values)
        body_content = (
            f'<w:tbl xmlns:w="{W}">\n{rows}\n</w:tbl>'
        )
    return (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{W}">'
        f'<w:body>{body_content}<w:sectPr/></w:body>'
        f'</w:document>'
    )


# ---------------------------------------------------------------------------
# Public builders
# ---------------------------------------------------------------------------


def build_full_niti_docx_field_values() -> dict[str, str]:
    """
    Compose a field_values map with every expected field_id populated with a
    deterministic non-empty value.
    """
    out: dict[str, str] = {}
    # Session
    out["session_organisation"] = "Niti Logic LLC"
    out["session_primary_contact"] = "A. Kingsbury"
    out["session_role_title"] = "Lead"
    out["session_date_of_intake"] = "2026-04-28"
    out["session_completed_by"] = "Practitioner"
    out["session_reference"] = "EVF-2026-0001"
    out["instrument_id"] = NITI_INSTRUMENT_ID
    out["instrument_version"] = NITI_INSTRUMENT_VERSION
    out["assessment_type"] = "initial"
    out["prequal_gate_passed"] = "yes"
    out["prequal_id"] = "PREQUAL-EVF-2026-04-28T00:00:00Z"
    out["practitioner_name"] = "Test Practitioner"
    out["practitioner_email"] = "practitioner@example.com"
    out["sys_count"] = "6"
    out["sys_classification_assessment_documented"] = "yes"
    out["sys_name_1"] = "System 1"
    out["sys_vendor_1"] = "Vendor A"
    out["sys_high_risk_classified_1"] = "yes"
    out["sys_intended_purpose_1"] = "Customer triage"
    out["sys_name_2"] = "System 2"
    out["sys_vendor_2"] = "Vendor B"
    out["sys_high_risk_classified_2"] = "no"
    out["sys_intended_purpose_2"] = "Document review"
    out["sys_name_3"] = "System 3"
    out["sys_vendor_3"] = "Vendor C"
    out["sys_high_risk_classified_3"] = "yes"
    out["sys_intended_purpose_3"] = "Fraud detection"
    out["sys_name_4"] = "System 4"
    out["sys_vendor_4"] = "Vendor D"
    out["sys_high_risk_classified_4"] = "no"
    out["sys_intended_purpose_4"] = "Data analytics"
    out["sys_name_5"] = "System 5"
    out["sys_vendor_5"] = "Vendor E"
    out["sys_high_risk_classified_5"] = "yes"
    out["sys_intended_purpose_5"] = "Identity verification"
    out["sys_name_6"] = "System 6"
    out["sys_vendor_6"] = "Vendor F"
    out["sys_high_risk_classified_6"] = "no"
    out["sys_intended_purpose_6"] = "Reporting dashboard"
    # Per-domain (17 domains: 10 v2 + 7 EU AI Act addendum)
    _EUAIA_DOMAINS = {"tdg", "tdo", "lca", "pdt", "trc", "ail", "fria"}
    _EUAIA_PER_SYSTEM = {"tdg", "tdo", "lca", "pdt", "trc"}
    for d in DOMAINS:
        meta = DOMAIN_META[d]
        # For per-system domains, emit indexed question and risk signal fields.
        if d in _EUAIA_PER_SYSTEM:
            for i in range(1, meta["max_systems"] + 1):
                for q in meta["questions"]:
                    out[f"{q}_{i}"] = f"answer for {q} sys {i}"
                if meta["riskSignalField"]:
                    out[f"{meta['riskSignalField']}_{i}"] = "indicator_present"
        else:
            for q in meta["questions"]:
                out[q] = f"answer for {q}"
            if meta["riskSignalField"]:
                out[meta["riskSignalField"]] = "indicator_present"
        if meta.get("is_per_system"):
            for i in range(1, meta["max_systems"] + 1):
                out[meta["notesField"].format(n=i)] = f"notes for {d} sys {i}"
        elif meta["notesField"]:
            out[meta["notesField"]] = f"notes for {d}"
    # Diagnostic summary — flat prefix for domains 1-10, euaia_ for EU AI Act
    for d in DOMAINS:
        notes = DOMAIN_META[d]["notesField"]
        if not notes:
            continue
        prefix = notes.split("_")[0]
        if d in _EUAIA_PER_SYSTEM:
            for i in range(1, DOMAIN_META[d]["max_systems"] + 1):
                out[f"diagnostic_euaia_priority_action_{prefix}_{i}"] = f"priority action {prefix} sys {i}"
        elif d in _EUAIA_DOMAINS:
            out[f"diagnostic_euaia_priority_action_{prefix}"] = f"priority action {prefix}"
        else:
            out[f"diagnostic_priority_action_{prefix}"] = f"priority action {prefix}"
    out["diagnostic_euaia_practitioner_notes"] = "euaia practitioner notes"
    out["diagnostic_practitioner_notes"] = "practitioner notes"
    out["diagnostic_recommended_next_steps"] = "recommended next steps"
    return out


def build_synthetic_niti_docx(
    field_values: dict[str, str] | None = None,
    instrument_id: str = NITI_INSTRUMENT_ID,
    instrument_version: str = NITI_INSTRUMENT_VERSION,
    include_sdt_tags: bool = False,
) -> bytes:
    """
    Generate a synthetic Niti template DOCX in memory.

    Args:
        field_values: field_id → value map.  Missing keys render empty cells.
        instrument_id: value stored in docProps/custom.xml.
        instrument_version: value stored in docProps/custom.xml.
        include_sdt_tags: when True, embed <w:sdt> blocks instead of a table.

    Returns:
        DOCX bytes (valid ZIP / OOXML).
    """
    field_values = field_values or {}

    custom_xml = _CUSTOM_PROPS_TEMPLATE.format(
        instrument_id=instrument_id,
        instrument_version=instrument_version,
    )
    document_xml = _build_document_xml(field_values, include_sdt_tags=include_sdt_tags)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _CONTENT_TYPES_XML)
        zf.writestr("_rels/.rels", _RELS_XML)
        zf.writestr("word/_rels/document.xml.rels", _WORD_RELS_XML)
        zf.writestr("word/document.xml", document_xml)
        zf.writestr("docProps/custom.xml", custom_xml)
    return buf.getvalue()


def build_untagged_niti_docx(
    instrument_id: str = NITI_INSTRUMENT_ID,
) -> bytes:
    """
    Generate a DOCX with valid instrument_id but no field data.

    Every expected field will be unmapped — confidence="partial" or "failed"
    depending on what the parser decides.
    """
    return build_synthetic_niti_docx(
        field_values={},
        instrument_id=instrument_id,
    )


def build_v1_assessment_type_docx(assessment_type_raw: str) -> bytes:
    """
    Generate a full DOCX with the given raw assessment_type value, for
    testing _coerce_assessment_type paths.
    """
    vals = build_full_niti_docx_field_values()
    vals["assessment_type"] = assessment_type_raw
    return build_synthetic_niti_docx(field_values=vals)
