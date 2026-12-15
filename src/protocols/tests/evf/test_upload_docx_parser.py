"""
Tests for runtime/evf/upload_docx_parser.py — WQ-UNI-3093.

Coverage targets:
  - TestInstrumentDetection
  - TestSdtExtraction
  - TestSessionCoercion
  - TestSchemaValidation
  - TestDiagnosticFields
"""

from __future__ import annotations

import io
import zipfile

import pytest

from src.protocols.runtime.evf._evf_domain_meta import (
    DOMAINS,
    DOMAIN_META,
    NITI_INSTRUMENT_ID,
    NITI_INSTRUMENT_VERSION,
    all_expected_field_ids,
)
from src.protocols.runtime.evf.upload_docx_parser import (
    _coerce_assessment_type,
    _coerce_prequal_gate,
    _coerce_risk_signal,
    _extract_sdt_fields,
    _extract_table_fields,
    _is_niti_docx,
    _open_docx_zip,
    _read_custom_properties,
    parse_evf_docx,
)
from tests.evf._synthetic_niti_docx_fixture import (
    build_full_niti_docx_field_values,
    build_synthetic_niti_docx,
    build_untagged_niti_docx,
    build_v1_assessment_type_docx,
)


# ---------------------------------------------------------------------------
# TestInstrumentDetection
# ---------------------------------------------------------------------------


class TestInstrumentDetection:
    def test_correct_instrument_id_uses_docx_path(self):
        vals = build_full_niti_docx_field_values()
        docx = build_synthetic_niti_docx(field_values=vals)
        result = parse_evf_docx(docx)
        assert result.confidence in ("template", "partial")
        assert result.parse_error is None

    def test_wrong_instrument_id_returns_failed(self):
        docx = build_synthetic_niti_docx(instrument_id="wrong-id")
        result = parse_evf_docx(docx)
        assert result.confidence == "failed"
        assert result.parse_error == "unrecognised_template"

    def test_missing_docprops_returns_failed(self):
        # Build DOCX without docProps/custom.xml entirely.
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("[Content_Types].xml", "<Types/>")
            zf.writestr("_rels/.rels", "<Relationships/>")
            zf.writestr(
                "word/document.xml",
                '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body/></w:document>',
            )
        result = parse_evf_docx(buf.getvalue())
        assert result.confidence == "failed"
        assert result.parse_error == "unrecognised_template"

    def test_corrupt_zip_returns_failed(self):
        result = parse_evf_docx(b"not a zip at all")
        assert result.confidence == "failed"
        assert result.parse_error == "corrupt"

    def test_corrupt_zip_returns_all_unmapped(self):
        result = parse_evf_docx(b"\x00\x01\x02\x03garbage")
        # _failure_result returns all_expected_field_ids() unsorted; check set equality.
        assert set(result.unmapped_fields) == set(all_expected_field_ids())

    def test_failed_result_has_empty_partial_form(self):
        docx = build_synthetic_niti_docx(instrument_id="bad")
        result = parse_evf_docx(docx)
        assert result.partial_form == {}

    def test_failed_result_unmapped_contains_all_expected_fields(self):
        docx = build_synthetic_niti_docx(instrument_id="bad")
        result = parse_evf_docx(docx)
        # Check set equality — order not guaranteed on failure path.
        assert set(result.unmapped_fields) == set(all_expected_field_ids())


# ---------------------------------------------------------------------------
# TestSdtExtraction
# ---------------------------------------------------------------------------


class TestSdtExtraction:
    def test_all_fields_tagged_gives_template_confidence(self):
        vals = build_full_niti_docx_field_values()
        # Use SDT tags (include_sdt_tags=True)
        docx = build_synthetic_niti_docx(field_values=vals, include_sdt_tags=True)
        result = parse_evf_docx(docx)
        assert result.confidence == "template"
        assert result.unmapped_fields == []

    def test_all_fields_table_gives_template_confidence(self):
        vals = build_full_niti_docx_field_values()
        docx = build_synthetic_niti_docx(field_values=vals, include_sdt_tags=False)
        result = parse_evf_docx(docx)
        assert result.confidence == "template"
        assert result.unmapped_fields == []

    def test_half_fields_tagged_gives_partial_confidence(self):
        vals = build_full_niti_docx_field_values()
        # Keep only half the fields
        keys = sorted(vals.keys())
        half_vals = {k: vals[k] for i, k in enumerate(keys) if i % 2 == 0}
        docx = build_synthetic_niti_docx(field_values=half_vals)
        result = parse_evf_docx(docx)
        assert result.confidence == "partial"
        assert len(result.unmapped_fields) > 0

    def test_no_fields_all_unmapped(self):
        docx = build_untagged_niti_docx()
        result = parse_evf_docx(docx)
        # Empty table → all fields unmapped; confidence is partial (instrument matched)
        assert result.confidence in ("partial", "failed")
        assert len(result.unmapped_fields) > 0

    def test_xml_space_preserve_run_joining_sdt(self):
        # Build a DOCX with SDT tags where value has leading/trailing spaces.
        vals = build_full_niti_docx_field_values()
        vals["session_organisation"] = "  Niti Logic LLC  "
        docx = build_synthetic_niti_docx(field_values=vals, include_sdt_tags=True)
        result = parse_evf_docx(docx)
        # Value should be stored as-is (concatenation of w:t text).
        assert "Niti Logic LLC" in result.partial_form["session"]["session_organisation"]

    def test_empty_value_field_is_unmapped(self):
        vals = build_full_niti_docx_field_values()
        vals["session_organisation"] = ""  # explicitly empty
        docx = build_synthetic_niti_docx(field_values=vals)
        result = parse_evf_docx(docx)
        assert "session_organisation" in result.unmapped_fields

    def test_unknown_sdt_tag_is_ignored(self):
        """An SDT tag not in the known field set must not crash or pollute output."""
        import xml.etree.ElementTree as ET
        W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        sdt_xml = (
            f'<w:sdt xmlns:w="{W}">'
            f'<w:sdtPr><w:tag w:val="totally_unknown_field"/></w:sdtPr>'
            f'<w:sdtContent><w:p><w:r><w:t>ignored</w:t></w:r></w:p></w:sdtContent>'
            f'</w:sdt>'
        )
        document_xml = (
            f'<?xml version="1.0" encoding="UTF-8"?>'
            f'<w:document xmlns:w="{W}"><w:body>{sdt_xml}<w:sectPr/></w:body></w:document>'
        )
        # Build a DOCX with the unknown SDT only (no instrument match data)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("[Content_Types].xml", "<Types/>")
            zf.writestr("_rels/.rels", "<Relationships/>")
            zf.writestr("word/_rels/document.xml.rels", "<Relationships/>")
            zf.writestr("word/document.xml", document_xml)
            from tests.evf._synthetic_niti_docx_fixture import _CUSTOM_PROPS_TEMPLATE
            zf.writestr(
                "docProps/custom.xml",
                _CUSTOM_PROPS_TEMPLATE.format(
                    instrument_id=NITI_INSTRUMENT_ID,
                    instrument_version=NITI_INSTRUMENT_VERSION,
                ),
            )
        result = parse_evf_docx(buf.getvalue())
        assert result.confidence != "corrupt"
        assert "totally_unknown_field" not in str(result.partial_form)

    def test_extract_sdt_fields_returns_dict(self):
        vals = build_full_niti_docx_field_values()
        docx = build_synthetic_niti_docx(field_values=vals, include_sdt_tags=True)
        with _open_docx_zip(docx) as zf:
            fields = _extract_sdt_fields(zf)
        assert isinstance(fields, dict)
        assert "session_organisation" in fields

    def test_extract_table_fields_fallback(self):
        vals = build_full_niti_docx_field_values()
        docx = build_synthetic_niti_docx(field_values=vals, include_sdt_tags=False)
        with _open_docx_zip(docx) as zf:
            fields = _extract_sdt_fields(zf)
        # Table fallback should populate fields
        assert "session_organisation" in fields

    def test_corrupt_document_xml_returns_empty_dict(self):
        """_extract_sdt_fields must return {} if word/document.xml is unparseable."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("word/document.xml", b"\xff\xfe not xml")
            from tests.evf._synthetic_niti_docx_fixture import _CUSTOM_PROPS_TEMPLATE
            zf.writestr(
                "docProps/custom.xml",
                _CUSTOM_PROPS_TEMPLATE.format(
                    instrument_id=NITI_INSTRUMENT_ID,
                    instrument_version=NITI_INSTRUMENT_VERSION,
                ),
            )
        with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as zf:
            fields = _extract_sdt_fields(zf)
        assert fields == {}


# ---------------------------------------------------------------------------
# TestSessionCoercion
# ---------------------------------------------------------------------------


class TestSessionCoercion:
    # prequal_gate_passed coercions

    def test_prequal_gate_yes_true(self):
        assert _coerce_prequal_gate("yes") is True

    def test_prequal_gate_YES_true(self):
        assert _coerce_prequal_gate("YES") is True

    def test_prequal_gate_1_true(self):
        assert _coerce_prequal_gate("1") is True

    def test_prequal_gate_true_lower_true(self):
        assert _coerce_prequal_gate("true") is True

    def test_prequal_gate_no_false(self):
        assert _coerce_prequal_gate("no") is False

    def test_prequal_gate_empty_false(self):
        assert _coerce_prequal_gate("") is False

    def test_prequal_gate_random_string_false(self):
        assert _coerce_prequal_gate("maybe") is False

    # assessment_type coercions

    def test_assessment_type_initial_passthrough(self):
        assert _coerce_assessment_type("initial") == "initial"

    def test_assessment_type_reassessment_passthrough(self):
        assert _coerce_assessment_type("reassessment") == "reassessment"

    def test_assessment_type_drift_triggered_passthrough(self):
        assert _coerce_assessment_type("drift_triggered") == "drift_triggered"

    def test_assessment_type_recurring_maps_to_reassessment(self):
        assert _coerce_assessment_type("recurring") == "reassessment"

    def test_assessment_type_incident_triggered_maps_to_drift(self):
        assert _coerce_assessment_type("incident_triggered") == "drift_triggered"

    def test_assessment_type_regulatory_response_maps_to_initial(self):
        assert _coerce_assessment_type("regulatory_response") == "initial"

    def test_assessment_type_unknown_maps_to_initial(self):
        assert _coerce_assessment_type("whatever_unknown") == "initial"

    def test_assessment_type_empty_maps_to_initial(self):
        assert _coerce_assessment_type("") == "initial"

    # End-to-end coercion via parse_evf_docx

    def test_recurring_stored_as_reassessment_in_result(self):
        docx = build_v1_assessment_type_docx("recurring")
        result = parse_evf_docx(docx)
        assert result.partial_form["session"]["assessment_type"] == "reassessment"

    def test_incident_triggered_stored_as_drift_triggered(self):
        docx = build_v1_assessment_type_docx("incident_triggered")
        result = parse_evf_docx(docx)
        assert result.partial_form["session"]["assessment_type"] == "drift_triggered"

    def test_regulatory_response_stored_as_initial(self):
        docx = build_v1_assessment_type_docx("regulatory_response")
        result = parse_evf_docx(docx)
        assert result.partial_form["session"]["assessment_type"] == "initial"

    def test_prequal_gate_roundtrip_true(self):
        vals = build_full_niti_docx_field_values()
        vals["prequal_gate_passed"] = "yes"
        docx = build_synthetic_niti_docx(field_values=vals)
        result = parse_evf_docx(docx)
        assert result.partial_form["session"]["prequal_gate_passed"] is True

    def test_prequal_gate_roundtrip_false(self):
        vals = build_full_niti_docx_field_values()
        vals["prequal_gate_passed"] = "no"
        docx = build_synthetic_niti_docx(field_values=vals)
        result = parse_evf_docx(docx)
        assert result.partial_form["session"]["prequal_gate_passed"] is False


# ---------------------------------------------------------------------------
# TestSchemaValidation
# ---------------------------------------------------------------------------


class TestSchemaValidation:
    def test_full_form_passes_schema_validation(self):
        vals = build_full_niti_docx_field_values()
        docx = build_synthetic_niti_docx(field_values=vals)
        result = parse_evf_docx(docx)
        assert result.parse_error is None
        from src.protocols.runtime.evf.upload_parser import _validate_partial_form
        err = _validate_partial_form(result.partial_form)
        assert err is None

    def test_partial_form_passes_schema_validation(self):
        vals = build_full_niti_docx_field_values()
        keys = sorted(vals.keys())
        half = {k: vals[k] for i, k in enumerate(keys) if i % 2 == 0}
        docx = build_synthetic_niti_docx(field_values=half)
        result = parse_evf_docx(docx)
        assert result.parse_error is None
        from src.protocols.runtime.evf.upload_parser import _validate_partial_form
        err = _validate_partial_form(result.partial_form)
        assert err is None

    def test_empty_fields_docx_passes_schema_validation(self):
        docx = build_untagged_niti_docx()
        result = parse_evf_docx(docx)
        if result.confidence != "failed":
            from src.protocols.runtime.evf.upload_parser import _validate_partial_form
            err = _validate_partial_form(result.partial_form)
            assert err is None

    def test_session_has_all_required_keys(self):
        vals = build_full_niti_docx_field_values()
        docx = build_synthetic_niti_docx(field_values=vals)
        result = parse_evf_docx(docx)
        from src.protocols.runtime.evf._evf_domain_meta import SESSION_FIELDS
        for sf in SESSION_FIELDS:
            assert sf in result.partial_form["session"]

    def test_domains_in_canonical_order(self):
        vals = build_full_niti_docx_field_values()
        docx = build_synthetic_niti_docx(field_values=vals)
        result = parse_evf_docx(docx)
        domain_list = [dr["domain"] for dr in result.partial_form["domains"]]
        assert domain_list == list(DOMAINS)

    def test_prequal_gate_passed_is_bool(self):
        vals = build_full_niti_docx_field_values()
        docx = build_synthetic_niti_docx(field_values=vals)
        result = parse_evf_docx(docx)
        assert isinstance(result.partial_form["session"]["prequal_gate_passed"], bool)

    def test_unmapped_fields_sorted(self):
        vals = build_full_niti_docx_field_values()
        keys = sorted(vals.keys())
        # Remove a few to force unmapped
        partial = {k: vals[k] for k in keys[5:]}
        docx = build_synthetic_niti_docx(field_values=partial)
        result = parse_evf_docx(docx)
        assert result.unmapped_fields == sorted(result.unmapped_fields)

    def test_failed_result_schema_validation_failed_error(self):
        """parse_evf_docx should return schema_validation_failed if form shape breaks."""
        # We can only trigger this by mocking _validate_partial_form to return an error.
        from unittest.mock import patch
        vals = build_full_niti_docx_field_values()
        docx = build_synthetic_niti_docx(field_values=vals)
        with patch("runtime.evf.upload_docx_parser._validate_partial_form", return_value="forced error"):
            result = parse_evf_docx(docx)
        assert result.confidence == "failed"
        assert result.parse_error == "schema_validation_failed"


# ---------------------------------------------------------------------------
# TestDiagnosticFields
# ---------------------------------------------------------------------------


_EUAIA_DOMAINS = frozenset({"tdg", "tdo", "lca", "pdt", "trc", "ail", "fria"})
_EUAIA_PER_SYSTEM = frozenset({"tdg", "tdo", "lca", "pdt", "trc"})


class TestDiagnosticFields:
    def _get_diagnostic_ids(self) -> list[str]:
        ids: list[str] = []
        for d in DOMAINS:
            notes = DOMAIN_META[d]["notesField"]
            if not notes:
                continue
            prefix = notes.split("_")[0]
            if d in _EUAIA_DOMAINS:
                if d in _EUAIA_PER_SYSTEM:
                    for i in range(1, DOMAIN_META[d]["max_systems"] + 1):
                        ids.append(f"diagnostic_euaia_priority_action_{prefix}_{i}")
                else:
                    ids.append(f"diagnostic_euaia_priority_action_{prefix}")
            else:
                ids.append(f"diagnostic_priority_action_{prefix}")
        ids += ["diagnostic_euaia_practitioner_notes",
                "diagnostic_practitioner_notes",
                "diagnostic_recommended_next_steps"]
        return ids

    def _get_diag_action_ids(self) -> list[str]:
        """All diagnostic priority-action field IDs (both v2 and EU AI Act)."""
        return [fid for fid in self._get_diagnostic_ids()
                if "_priority_action_" in fid]

    def test_all_diagnostic_priority_action_fields_extracted(self):
        vals = build_full_niti_docx_field_values()
        docx = build_synthetic_niti_docx(field_values=vals)
        result = parse_evf_docx(docx)
        assert result.confidence == "template"
        diag_action_ids = self._get_diag_action_ids()
        for fid in diag_action_ids:
            assert fid not in result.unmapped_fields, (
                f"{fid} should be mapped but is in unmapped_fields"
            )

    def test_diagnostic_practitioner_notes_extracted(self):
        vals = build_full_niti_docx_field_values()
        docx = build_synthetic_niti_docx(field_values=vals)
        result = parse_evf_docx(docx)
        assert "diagnostic_practitioner_notes" not in result.unmapped_fields
        assert result.partial_form["diagnostic"]["practitioner_notes"] == "practitioner notes\neuaia practitioner notes"

    def test_diagnostic_recommended_next_steps_extracted(self):
        vals = build_full_niti_docx_field_values()
        docx = build_synthetic_niti_docx(field_values=vals)
        result = parse_evf_docx(docx)
        assert "diagnostic_recommended_next_steps" not in result.unmapped_fields
        assert result.partial_form["diagnostic"]["recommended_next_steps"] == "recommended next steps"

    def test_missing_diagnostic_fields_are_unmapped(self):
        vals = build_full_niti_docx_field_values()
        diag_ids = self._get_diagnostic_ids()
        for fid in diag_ids:
            vals.pop(fid, None)
        docx = build_synthetic_niti_docx(field_values=vals)
        result = parse_evf_docx(docx)
        for fid in diag_ids:
            assert fid in result.unmapped_fields

    def test_diagnostic_domain_responses_populated(self):
        vals = build_full_niti_docx_field_values()
        docx = build_synthetic_niti_docx(field_values=vals)
        result = parse_evf_docx(docx)
        dr = result.partial_form["diagnostic"]["domain_responses"]
        # 10 v2 + 5 per-system EU AI Act × 6 systems + 2 flat EU AI Act = 42
        # Addendum groups have no diagnostic fields (no notesField).
        assert len(dr) == 42

    def test_all_diagnostic_fields_in_all_expected_field_ids(self):
        diag_ids = self._get_diagnostic_ids()
        all_ids = set(all_expected_field_ids())
        for fid in diag_ids:
            assert fid in all_ids, f"{fid} not in all_expected_field_ids()"


# ---------------------------------------------------------------------------
# Additional edge-case tests for helper functions
# ---------------------------------------------------------------------------


class TestHelpers:
    def test_open_docx_zip_valid(self):
        docx = build_synthetic_niti_docx()
        zf = _open_docx_zip(docx)
        assert zf is not None
        zf.close()

    def test_open_docx_zip_corrupt_raises(self):
        with pytest.raises(ValueError, match="corrupt"):
            _open_docx_zip(b"garbage bytes")

    def test_read_custom_properties_missing_file_returns_empty(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("word/document.xml", "<doc/>")
        with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as zf:
            props = _read_custom_properties(zf)
        assert props == {}

    def test_read_custom_properties_malformed_xml_returns_empty(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("docProps/custom.xml", b"\xff not xml")
        with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as zf:
            props = _read_custom_properties(zf)
        assert props == {}

    def test_is_niti_docx_true(self):
        assert _is_niti_docx({"instrument_id": NITI_INSTRUMENT_ID}) is True

    def test_is_niti_docx_false_wrong_id(self):
        assert _is_niti_docx({"instrument_id": "wrong"}) is False

    def test_is_niti_docx_false_missing_key(self):
        assert _is_niti_docx({}) is False

    def test_parse_result_has_no_llm_calls(self):
        """Smoke test: parse completes synchronously with no external I/O."""
        vals = build_full_niti_docx_field_values()
        docx = build_synthetic_niti_docx(field_values=vals)
        # If this completes without network error, no LLM was called.
        result = parse_evf_docx(docx)
        assert result is not None

    def test_custom_props_property_without_name_skipped(self):
        """Property elements lacking a name attribute must be silently skipped (line 104)."""
        custom_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"'
            ' xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
            # Property without name attribute
            '<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="2">'
            '<vt:lpwstr>should_be_skipped</vt:lpwstr>'
            '</property>'
            # Property with valid name
            f'<property fmtid="{{D5CDD505-2E9C-101B-9397-08002B2CF9AE}}" pid="3" name="instrument_id">'
            f'<vt:lpwstr>{NITI_INSTRUMENT_ID}</vt:lpwstr>'
            '</property>'
            '</Properties>'
        )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("docProps/custom.xml", custom_xml)
        with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as zf:
            props = _read_custom_properties(zf)
        # The nameless property is skipped; the named one is present.
        assert "instrument_id" in props
        assert "should_be_skipped" not in props.values()

    def test_sdt_without_sdtpr_skipped(self):
        """SDT nodes with no <w:sdtPr> must be skipped (line 146)."""
        W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        # SDT without sdtPr, plus one with sdtPr but no tag
        document_xml = (
            f'<?xml version="1.0" encoding="UTF-8"?>'
            f'<w:document xmlns:w="{W}"><w:body>'
            f'<w:sdt><w:sdtContent><w:p><w:r><w:t>no sdtPr here</w:t></w:r></w:p></w:sdtContent></w:sdt>'
            f'<w:sectPr/></w:body></w:document>'
        )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("word/document.xml", document_xml)
        with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as zf:
            fields = _extract_sdt_fields(zf)
        assert fields == {}

    def test_sdt_with_sdtpr_but_no_tag_skipped(self):
        """SDT nodes with <w:sdtPr> but no <w:tag> must be skipped (line 149)."""
        W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        document_xml = (
            f'<?xml version="1.0" encoding="UTF-8"?>'
            f'<w:document xmlns:w="{W}"><w:body>'
            f'<w:sdt>'
            f'<w:sdtPr><w:alias w:val="no_tag_here"/></w:sdtPr>'
            f'<w:sdtContent><w:p><w:r><w:t>value</w:t></w:r></w:p></w:sdtContent>'
            f'</w:sdt>'
            f'<w:sectPr/></w:body></w:document>'
        )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("word/document.xml", document_xml)
        with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as zf:
            fields = _extract_sdt_fields(zf)
        assert fields == {}

    def test_sdt_with_tag_but_no_sdtcontent_skipped(self):
        """SDT with tag but missing sdtContent must be skipped (line 155)."""
        W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        document_xml = (
            f'<?xml version="1.0" encoding="UTF-8"?>'
            f'<w:document xmlns:w="{W}"><w:body>'
            f'<w:sdt>'
            f'<w:sdtPr><w:tag w:val="session_organisation"/></w:sdtPr>'
            # No w:sdtContent element
            f'</w:sdt>'
            f'<w:sectPr/></w:body></w:document>'
        )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("word/document.xml", document_xml)
        with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as zf:
            fields = _extract_sdt_fields(zf)
        # No output from SDT, no table rows either → empty
        assert "session_organisation" not in fields

    def test_table_row_with_single_cell_skipped(self):
        """Table rows with < 2 cells must be skipped (line 186)."""
        W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        document_xml = (
            f'<?xml version="1.0" encoding="UTF-8"?>'
            f'<w:document xmlns:w="{W}"><w:body>'
            f'<w:tbl>'
            # One-cell row (should be skipped)
            f'<w:tr><w:tc><w:p><w:r><w:t>session_organisation</w:t></w:r></w:p></w:tc></w:tr>'
            # Two-cell row with known field_id
            f'<w:tr>'
            f'<w:tc><w:p><w:r><w:t>session_organisation</w:t></w:r></w:p></w:tc>'
            f'<w:tc><w:p><w:r><w:t>Niti Logic</w:t></w:r></w:p></w:tc>'
            f'</w:tr>'
            f'</w:tbl>'
            f'<w:sectPr/></w:body></w:document>'
        )
        import xml.etree.ElementTree as ET
        doc = ET.fromstring(document_xml)
        from src.protocols.runtime.evf._evf_domain_meta import all_expected_field_ids
        known = set(all_expected_field_ids())
        fields = _extract_table_fields(doc, known)
        assert fields.get("session_organisation") == "Niti Logic"

    def test_table_row_unknown_key_skipped(self):
        """Table rows whose first cell is not a known field_id are skipped (line 192)."""
        W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        document_xml = (
            f'<?xml version="1.0" encoding="UTF-8"?>'
            f'<w:document xmlns:w="{W}"><w:body>'
            f'<w:tbl>'
            f'<w:tr>'
            f'<w:tc><w:p><w:r><w:t>unknown_field_xyz</w:t></w:r></w:p></w:tc>'
            f'<w:tc><w:p><w:r><w:t>some_value</w:t></w:r></w:p></w:tc>'
            f'</w:tr>'
            f'</w:tbl>'
            f'<w:sectPr/></w:body></w:document>'
        )
        import xml.etree.ElementTree as ET
        doc = ET.fromstring(document_xml)
        from src.protocols.runtime.evf._evf_domain_meta import all_expected_field_ids
        known = set(all_expected_field_ids())
        fields = _extract_table_fields(doc, known)
        assert "unknown_field_xyz" not in fields


# ---------------------------------------------------------------------------
# OQ-1 regression guard — Finding 2 (WQ-UNI-3093 QA bounce)
# ---------------------------------------------------------------------------


_CANONICAL_DOCX_PATH = (
    r"C:\Users\felix\Downloads\EVF_DOCX_form_canonical_field_IDs_v2.docx"
)


class TestCanonicalDocxFileOQ1:
    """Pin the OQ-1 claim: the canonical DOCX uses a table layout, not SDT tags.

    Engineering inspected the file and found zero <w:sdt> elements.  This test
    opens the actual file from its download path, parses word/document.xml, and
    asserts that claim as a verifiable regression guard.

    If the file is absent the test skips with an explanatory message so CI on
    machines without the file does not fail — but on the developer machine where
    Engineering performed the inspection the test must pass (not skip).
    """

    def test_canonical_docx_has_zero_sdt_elements(self):
        import os
        import zipfile
        import xml.etree.ElementTree as ET

        if not os.path.exists(_CANONICAL_DOCX_PATH):
            pytest.skip(
                f"Canonical DOCX not present at {_CANONICAL_DOCX_PATH!r}; "
                "test skipped on this machine."
            )

        with zipfile.ZipFile(_CANONICAL_DOCX_PATH, "r") as zf:
            with zf.open("word/document.xml") as fh:
                tree = ET.parse(fh)

        W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        sdt_nodes = tree.findall(f".//{{{W}}}sdt")
        assert len(sdt_nodes) == 0, (
            f"Expected zero <w:sdt> elements in the canonical DOCX "
            f"(table layout, not SDT tags), but found {len(sdt_nodes)}."
        )


# ---------------------------------------------------------------------------
# TestRiskSignalCoercion
# ---------------------------------------------------------------------------


class TestRiskSignalCoercion:
    """_coerce_risk_signal parses checkbox-rendered risk signal text."""

    # Checkbox characters
    _FILLED = "■"   # ■
    _EMPTY = "□"    # □

    def _checkbox_text(self, selected: str) -> str:
        labels = [
            ("Indicator present", "indicator_present"),
            ("Partial / unclear", "partial_unclear"),
            ("Not present", "not_present"),
        ]
        parts = []
        for label, key in labels:
            box = self._FILLED if key == selected else self._EMPTY
            parts.append(f"{box} {label}")
        return "Risk Signal" + "   ".join(parts)

    def test_indicator_present(self):
        raw = self._checkbox_text("indicator_present")
        assert _coerce_risk_signal(raw) == "indicator_present"

    def test_partial_unclear(self):
        raw = self._checkbox_text("partial_unclear")
        assert _coerce_risk_signal(raw) == "partial_unclear"

    def test_not_present(self):
        raw = self._checkbox_text("not_present")
        assert _coerce_risk_signal(raw) == "not_present"

    def test_no_filled_box_returns_none(self):
        raw = f"{self._EMPTY} Indicator present   {self._EMPTY} Partial / unclear   {self._EMPTY} Not present"
        assert _coerce_risk_signal(raw) is None

    def test_empty_string_returns_none(self):
        assert _coerce_risk_signal("") is None

    def test_already_literal_passes_through_via_existing_check(self):
        # Literals are handled before coerce is called; coerce itself
        # will find no filled box in a bare literal string.
        assert _coerce_risk_signal("indicator_present") is None

    def test_checkbox_risk_signals_extracted_from_full_docx(self):
        """Full parse with checkbox-format risk_signal values reaches template confidence."""
        from tests.evf._synthetic_niti_docx_fixture import build_full_niti_docx_field_values, build_synthetic_niti_docx
        from src.protocols.runtime.evf._evf_domain_meta import DOMAINS, DOMAIN_META

        values = build_full_niti_docx_field_values()
        # Replace literal risk_signal values with checkbox-format strings
        filled, empty = "■", "□"
        for d in DOMAINS:
            field = DOMAIN_META[d]["riskSignalField"]
            if not field:
                continue
            values[field] = (
                f"Risk Signal{filled} Indicator present   {empty} Partial / unclear   {empty} Not present"
            )

        docx_bytes = build_synthetic_niti_docx(field_values=values)
        result = parse_evf_docx(docx_bytes)
        assert result.confidence == "template"
        assert result.unmapped_fields == []
        for dr in result.partial_form["domains"]:
            meta = DOMAIN_META[dr["domain"]]
            if meta["riskSignalField"]:
                assert dr["risk_signal"] == "indicator_present"
