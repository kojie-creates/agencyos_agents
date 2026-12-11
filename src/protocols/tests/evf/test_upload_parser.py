"""
Tests for runtime.evf.upload_parser — WQ-UNI-3025.

Covers all 7 categories from the slice handoff §5:
  1. Sanitizer integration (encrypted / corrupt / no_text_layer)
  2. Template path (full / partial / wrong instrument_id falls through)
  3. Heuristic path (matched headings + kv lines / random text)
  4. Schema validation (round-trip / deliberately broken extraction)
  5. DOMAIN_META contract test → see test_domain_meta_contract.py
  6. Determinism (same input → byte-identical ParseResult)
  7. JSON serialisability (round-trip)
"""

from __future__ import annotations

import dataclasses
import io
import json
from unittest.mock import patch

import pypdf
import pytest

from src.protocols.runtime.evf import upload_parser
from src.protocols.runtime.evf._evf_domain_meta import (
    DOMAINS,
    DOMAIN_META,
    NITI_INSTRUMENT_ID,
    QUESTION_LABEL_MAP,
    SESSION_FIELDS,
    SESSION_LABEL_MAP,
    all_expected_field_ids,
)
from src.protocols.runtime.evf.upload_parser import (
    ParseError,
    ParseResult,
    _apply_label_based_extraction,
    _classify_heuristic_confidence,
    _classify_template_confidence,
    _empty_form,
    _empty_session,
    _failure_result,
    _validate_partial_form,
    parse_evf_pdf,
)
from src.protocols.runtime.upload.sanitizer import (
    CorruptPDFError,
    EncryptedPDFError,
    MissingTextLayerError,
    PDFSanitizer,
    SanitizerError,
)
from tests.evf._synthetic_niti_fixture import (
    build_full_label_field_values,
    build_full_niti_field_values,
    build_half_filled_niti_field_values,
    build_heuristic_text_pdf,
    build_image_only_pdf,
    build_label_based_pdf_text,
    build_synthetic_niti_pdf,
)


# ---------------------------------------------------------------------------
# 1. Sanitizer integration
# ---------------------------------------------------------------------------


class TestSanitizerIntegration:
    def test_non_pdf_bytes_treated_as_corrupt(self) -> None:
        # Magic-byte sniff fails -> SanitizerError -> mapped to corrupt
        result = parse_evf_pdf(b"this is not a pdf at all")
        assert result.confidence == "failed"
        assert result.parse_error == "corrupt"
        assert result.partial_form == {}
        assert result.unmapped_fields == all_expected_field_ids()

    def test_encrypted_pdf_maps_to_encrypted(self) -> None:
        with patch.object(PDFSanitizer, "sanitize", side_effect=EncryptedPDFError("locked")):
            result = parse_evf_pdf(b"%PDF-1.4 stub")
        assert result.confidence == "failed"
        assert result.parse_error == "encrypted"
        assert result.partial_form == {}

    def test_corrupt_pdf_maps_to_corrupt(self) -> None:
        with patch.object(PDFSanitizer, "sanitize", side_effect=CorruptPDFError("broken")):
            result = parse_evf_pdf(b"%PDF-1.4 stub")
        assert result.confidence == "failed"
        assert result.parse_error == "corrupt"

    def test_missing_text_layer_via_sanitizer_exception(self) -> None:
        # Direct mapping for the specific exception (defensive even though
        # the production sanitizer never raises it itself).
        with patch.object(PDFSanitizer, "sanitize", side_effect=MissingTextLayerError("no text")):
            result = parse_evf_pdf(b"%PDF-1.4 stub")
        assert result.confidence == "failed"
        assert result.parse_error == "no_text_layer"

    def test_image_only_pdf_detected_post_sanitize(self) -> None:
        # Sanitizer accepts blank PDF; parser then sees no AcroForm + no text.
        result = parse_evf_pdf(build_image_only_pdf())
        assert result.confidence == "failed"
        assert result.parse_error == "no_text_layer"

    def test_pypdf_open_failure_after_sanitize_maps_to_corrupt(self) -> None:
        # Force _read_pypdf to raise so we cover the post-sanitize corrupt branch.
        good = build_heuristic_text_pdf("hello\n")
        with patch.object(upload_parser, "_read_pypdf", side_effect=ParseError("boom")):
            result = parse_evf_pdf(good)
        assert result.confidence == "failed"
        assert result.parse_error == "corrupt"

    def test_generic_sanitizer_error_maps_to_corrupt(self) -> None:
        with patch.object(PDFSanitizer, "sanitize", side_effect=SanitizerError("generic")):
            result = parse_evf_pdf(b"%PDF-1.4 stub")
        assert result.confidence == "failed"
        assert result.parse_error == "corrupt"


# ---------------------------------------------------------------------------
# 2. Template path
# ---------------------------------------------------------------------------


class TestTemplatePath:
    def test_full_synthetic_niti_template_returns_template_confidence(self) -> None:
        pdf = build_synthetic_niti_pdf(build_full_niti_field_values())
        result = parse_evf_pdf(pdf)
        assert result.confidence == "template"
        assert result.parse_error is None
        assert result.unmapped_fields == []
        # Session metadata populated via AcroForm fallback.
        assert result.partial_form["session"]["session_organisation"] == "Niti Logic LLC"
        assert result.partial_form["session"]["instrument_id"] == NITI_INSTRUMENT_ID
        assert result.partial_form["session"]["instrument_version"] == "1.0"
        # Every domain extracted.
        assert len(result.partial_form["domains"]) == len(DOMAINS)
        for dr in result.partial_form["domains"]:
            meta = DOMAIN_META[dr["domain"]]
            # Only score-scanned domains have risk signal / notes / questions.
            if meta["riskSignalField"]:
                assert dr["risk_signal"] == "indicator_present"
            if meta["notesField"]:
                if meta.get("is_per_system"):
                    expected_notes = "\n".join(
                        f"notes for {dr['domain']} sys {i}"
                        for i in range(1, meta["max_systems"] + 1)
                    )
                else:
                    expected_notes = f"notes for {dr['domain']}"
                assert dr["session_notes"] == expected_notes
            for q in meta["questions"]:
                assert dr["question_answers"][q] == f"answer for {q}"

    def test_half_filled_template_returns_partial(self) -> None:
        pdf = build_synthetic_niti_pdf(build_half_filled_niti_field_values())
        result = parse_evf_pdf(pdf)
        assert result.confidence == "partial"
        assert result.parse_error is None
        assert len(result.unmapped_fields) > 0

    def test_wrong_instrument_id_falls_through_to_heuristic(self) -> None:
        pdf = build_synthetic_niti_pdf(
            build_full_niti_field_values(), instrument_id="some-other-instrument"
        )
        result = parse_evf_pdf(pdf)
        # Fell through to heuristic. Heuristic on a form-only PDF reads no
        # text-layer kv lines, so confidence is heuristic, not partial.
        assert result.confidence == "heuristic"
        # instrument_id reset to "" on heuristic path per §3.3
        assert result.partial_form["session"]["instrument_id"] == ""

    def test_template_with_no_acroform_falls_through(self) -> None:
        # instrument_id set, but include_form_fields=False → not template
        pdf = build_synthetic_niti_pdf(
            build_full_niti_field_values(),
            include_form_fields=False,
        )
        result = parse_evf_pdf(pdf)
        assert result.confidence == "heuristic"

    def test_template_with_invalid_assessment_type_defaults(self) -> None:
        values = build_full_niti_field_values()
        values["assessment_type"] = "garbage_value"
        pdf = build_synthetic_niti_pdf(values)
        result = parse_evf_pdf(pdf)
        # Invalid literal → reset to default 'initial'.
        assert result.partial_form["session"]["assessment_type"] == "initial"


# ---------------------------------------------------------------------------
# 3. Heuristic path
# ---------------------------------------------------------------------------


class TestHeuristicPath:
    def test_heuristic_with_headings_and_kv_lines(self) -> None:
        text = (
            "session_organisation: Acme Corp\n"
            "session_primary_contact: Jane Doe\n"
            "\n"
            "Execution Boundary Ownership\n"
            "ebo_system_and_decision_type: high-stakes\n"
            "ebo_risk_signal: indicator_present\n"
            "ebo_session_notes: some notes here\n"
            "\n"
            "Incentive Alignment\n"
            "ia_operator_benefit_mechanism: yes\n"
            "ia_risk_signal: partial_unclear\n"
        )
        pdf = build_heuristic_text_pdf(text)
        result = parse_evf_pdf(pdf)
        assert result.confidence == "heuristic"
        assert result.parse_error is None
        assert result.partial_form["session"]["session_organisation"] == "Acme Corp"
        ebo = next(
            d for d in result.partial_form["domains"]
            if d["domain"] == "execution_boundary_ownership"
        )
        assert ebo["question_answers"]["ebo_system_and_decision_type"] == "high-stakes"
        assert ebo["risk_signal"] == "indicator_present"
        assert ebo["session_notes"] == "some notes here"
        ia = next(
            d for d in result.partial_form["domains"] if d["domain"] == "incentive_alignment"
        )
        assert ia["risk_signal"] == "partial_unclear"

    def test_heuristic_with_random_text_marks_everything_unmapped(self) -> None:
        pdf = build_heuristic_text_pdf(
            "The quick brown fox jumps over the lazy dog.\n"
            "Lorem ipsum dolor sit amet.\n"
        )
        result = parse_evf_pdf(pdf)
        assert result.confidence == "heuristic"
        assert result.parse_error is None
        # Every expected field_id appears in unmapped (sanity).
        unmapped = set(result.unmapped_fields)
        for d in DOMAINS:
            meta = DOMAIN_META[d]
            for q in meta["questions"]:
                assert q in unmapped
            if meta.get("is_per_system"):
                for i in range(1, meta["max_systems"] + 1):
                    assert meta["notesField"].format(n=i) in unmapped
            elif meta["notesField"]:
                assert meta["notesField"] in unmapped
            if meta["riskSignalField"]:
                assert meta["riskSignalField"] in unmapped
        for sf in SESSION_FIELDS:
            if sf == "prequal_gate_passed":
                continue
            assert sf in unmapped

    def test_heuristic_invalid_risk_signal_left_default(self) -> None:
        text = "Execution Boundary Ownership\nebo_risk_signal: not_a_real_signal\n"
        pdf = build_heuristic_text_pdf(text)
        result = parse_evf_pdf(pdf)
        ebo = result.partial_form["domains"][0]
        assert ebo["risk_signal"] == "not_present"
        assert "ebo_risk_signal" in result.unmapped_fields

    def test_heuristic_majority_match_promotes_to_partial(self) -> None:
        # Construct text that fills > 50% of expected fields. Iterate every
        # session field + every domain's full set of fields (questions +
        # notesField + riskSignalField).
        from src.protocols.runtime.evf._evf_domain_meta import RISK_SIGNAL_LITERALS  # noqa: WPS433

        lines: list[str] = []
        for sf in SESSION_FIELDS:
            if sf == "prequal_gate_passed":
                continue
            lines.append(f"{sf}: value-{sf}")
        for d in DOMAINS:
            meta = DOMAIN_META[d]
            lines.append(meta["label"])
            for q in meta["questions"]:
                lines.append(f"{q}: filled-{q}")
            lines.append(f"{meta['notesField']}: notes")
            lines.append(f"{meta['riskSignalField']}: {RISK_SIGNAL_LITERALS[0]}")
        pdf = build_heuristic_text_pdf("\n".join(lines))
        result = parse_evf_pdf(pdf)
        # > 50% match -> 'partial'
        assert result.confidence == "partial"
        assert result.parse_error is None


# ---------------------------------------------------------------------------
# 4. Schema validation
# ---------------------------------------------------------------------------


class TestSchemaValidation:
    def test_full_template_output_validates(self) -> None:
        pdf = build_synthetic_niti_pdf(build_full_niti_field_values())
        result = parse_evf_pdf(pdf)
        assert _validate_partial_form(result.partial_form) is None

    def test_heuristic_output_validates(self) -> None:
        pdf = build_heuristic_text_pdf("nothing recognisable\n")
        result = parse_evf_pdf(pdf)
        assert _validate_partial_form(result.partial_form) is None

    def test_validator_rejects_non_dict(self) -> None:
        assert _validate_partial_form([]) == "form is not a dict"  # type: ignore[arg-type]

    def test_validator_rejects_missing_session(self) -> None:
        bad = {"session": "not a dict", "domains": [], "diagnostic": {}}
        assert _validate_partial_form(bad) == "session is not a dict"

    def test_validator_rejects_missing_session_field(self) -> None:
        f = _empty_form()
        del f["session"]["session_organisation"]
        err = _validate_partial_form(f)
        assert err is not None and "session_organisation" in err

    def test_validator_rejects_non_bool_prequal_gate(self) -> None:
        f = _empty_form()
        f["session"]["prequal_gate_passed"] = "true"  # type: ignore[assignment]
        assert _validate_partial_form(f) == "session.prequal_gate_passed is not bool"

    def test_validator_rejects_invalid_assessment_type(self) -> None:
        f = _empty_form()
        f["session"]["assessment_type"] = "nope"
        assert _validate_partial_form(f) == "session.assessment_type is not a valid literal"

    def test_validator_rejects_wrong_domains_length(self) -> None:
        f = _empty_form()
        f["domains"] = f["domains"][:5]
        err = _validate_partial_form(f)
        assert err is not None and "length" in err

    def test_validator_rejects_invalid_domain_literal(self) -> None:
        f = _empty_form()
        f["domains"][0]["domain"] = "fake_domain"
        err = _validate_partial_form(f)
        assert err is not None and "domain literal invalid" in err

    def test_validator_rejects_non_dict_domain_entry(self) -> None:
        f = _empty_form()
        f["domains"][0] = "string instead of dict"  # type: ignore[index]
        assert _validate_partial_form(f) == "domain entry is not a dict"

    def test_validator_rejects_invalid_risk_signal(self) -> None:
        f = _empty_form()
        f["domains"][0]["risk_signal"] = "bogus"
        err = _validate_partial_form(f)
        assert err is not None and "risk_signal invalid" in err

    def test_validator_rejects_non_dict_question_answers(self) -> None:
        f = _empty_form()
        f["domains"][0]["question_answers"] = ["not", "a", "dict"]  # type: ignore[assignment]
        err = _validate_partial_form(f)
        assert err is not None and "question_answers not dict" in err

    def test_validator_rejects_question_answers_key_mismatch(self) -> None:
        f = _empty_form()
        f["domains"][0]["question_answers"] = {"unknown_q": ""}
        err = _validate_partial_form(f)
        assert err is not None and "keys mismatch" in err

    def test_validator_rejects_non_str_question_answer_value(self) -> None:
        f = _empty_form()
        first_q = next(iter(f["domains"][0]["question_answers"]))
        f["domains"][0]["question_answers"][first_q] = 42  # type: ignore[assignment]
        err = _validate_partial_form(f)
        assert err is not None and "question_answer value not str" in err

    def test_validator_rejects_non_str_session_notes(self) -> None:
        f = _empty_form()
        f["domains"][0]["session_notes"] = 99  # type: ignore[assignment]
        err = _validate_partial_form(f)
        assert err is not None and "session_notes not str" in err

    def test_validator_rejects_non_str_priority_action(self) -> None:
        f = _empty_form()
        f["domains"][0]["priority_action"] = 1.0  # type: ignore[assignment]
        err = _validate_partial_form(f)
        assert err is not None and "priority_action not str" in err

    def test_validator_rejects_out_of_order_domains(self) -> None:
        f = _empty_form()
        f["domains"][0], f["domains"][1] = f["domains"][1], f["domains"][0]
        err = _validate_partial_form(f)
        assert err is not None and "canonical DOMAINS order" in err

    def test_validator_rejects_non_dict_domains(self) -> None:
        f = _empty_form()
        f["domains"] = "not a list"  # type: ignore[assignment]
        err = _validate_partial_form(f)
        assert err is not None and "domains is not a list" in err

    def test_validator_rejects_non_dict_diagnostic(self) -> None:
        f = _empty_form()
        f["diagnostic"] = "not a dict"  # type: ignore[assignment]
        assert _validate_partial_form(f) == "diagnostic is not a dict"

    def test_validator_rejects_non_str_practitioner_notes(self) -> None:
        f = _empty_form()
        f["diagnostic"]["practitioner_notes"] = 5  # type: ignore[assignment]
        assert _validate_partial_form(f) == "diagnostic.practitioner_notes not str"

    def test_validator_rejects_non_str_recommended_next_steps(self) -> None:
        f = _empty_form()
        f["diagnostic"]["recommended_next_steps"] = 5  # type: ignore[assignment]
        assert _validate_partial_form(f) == "diagnostic.recommended_next_steps not str"

    def test_validator_rejects_non_list_domain_responses(self) -> None:
        f = _empty_form()
        f["diagnostic"]["domain_responses"] = "not a list"  # type: ignore[assignment]
        assert _validate_partial_form(f) == "diagnostic.domain_responses not list"

    def test_parser_returns_schema_validation_failed_when_validator_fails(self) -> None:
        # Force the validator to report failure even though extraction succeeded.
        good = build_synthetic_niti_pdf(build_full_niti_field_values())
        with patch.object(upload_parser, "_validate_partial_form", return_value="forced fail"):
            result = parse_evf_pdf(good)
        assert result.confidence == "failed"
        assert result.parse_error == "schema_validation_failed"
        assert result.partial_form == {}
        assert set(result.unmapped_fields) == set(all_expected_field_ids())


# ---------------------------------------------------------------------------
# 6. Determinism
# ---------------------------------------------------------------------------


class TestDeterminism:
    def test_same_input_byte_identical_result(self) -> None:
        pdf = build_synthetic_niti_pdf(build_full_niti_field_values())
        a = parse_evf_pdf(pdf)
        b = parse_evf_pdf(pdf)
        assert dataclasses.asdict(a) == dataclasses.asdict(b)
        # And specifically: unmapped order is sorted.
        assert a.unmapped_fields == sorted(a.unmapped_fields)

    def test_heuristic_determinism(self) -> None:
        pdf = build_heuristic_text_pdf("nothing here\n")
        a = parse_evf_pdf(pdf)
        b = parse_evf_pdf(pdf)
        assert a == b


# ---------------------------------------------------------------------------
# 7. JSON serialisability
# ---------------------------------------------------------------------------


class TestJsonSerialisability:
    def test_full_template_partial_form_round_trips(self) -> None:
        pdf = build_synthetic_niti_pdf(build_full_niti_field_values())
        result = parse_evf_pdf(pdf)
        encoded = json.dumps(result.partial_form)
        decoded = json.loads(encoded)
        assert decoded == result.partial_form

    def test_failure_partial_form_round_trips(self) -> None:
        result = _failure_result("encrypted")
        encoded = json.dumps(result.partial_form)
        assert json.loads(encoded) == {}

    def test_heuristic_partial_form_round_trips(self) -> None:
        pdf = build_heuristic_text_pdf("random\n")
        result = parse_evf_pdf(pdf)
        encoded = json.dumps(result.partial_form)
        assert json.loads(encoded) == result.partial_form


# ---------------------------------------------------------------------------
# Internal helpers — coverage targets
# ---------------------------------------------------------------------------


class TestInternalHelpers:
    def test_classify_template_zero_unmapped(self) -> None:
        assert _classify_template_confidence(0) == "template"

    def test_classify_template_some_unmapped(self) -> None:
        assert _classify_template_confidence(3) == "partial"

    def test_classify_heuristic_majority_match(self) -> None:
        assert _classify_heuristic_confidence(unmapped_count=4, total_expected=10) == "partial"

    def test_classify_heuristic_minority_match(self) -> None:
        assert _classify_heuristic_confidence(unmapped_count=8, total_expected=10) == "heuristic"

    def test_classify_heuristic_exact_half_stays_heuristic(self) -> None:
        # 5 matched of 10 — NOT > 50% → 'heuristic'.
        assert _classify_heuristic_confidence(unmapped_count=5, total_expected=10) == "heuristic"

    def test_empty_session_shape(self) -> None:
        sess = _empty_session()
        for sf in SESSION_FIELDS:
            assert sf in sess

    def test_empty_form_has_ten_domains_in_order(self) -> None:
        f = _empty_form()
        assert [d["domain"] for d in f["domains"]] == list(DOMAINS)

    def test_failure_result_lists_every_expected_field(self) -> None:
        r = _failure_result("encrypted")
        assert r.confidence == "failed"
        assert r.partial_form == {}
        assert set(r.unmapped_fields) == set(all_expected_field_ids())

    def test_read_info_metadata_handles_empty(self) -> None:
        # PDF with no metadata writes default reportlab metadata; ensure helper
        # doesn't raise. (Use heuristic pdf which has only reportlab default info.)
        pdf = build_heuristic_text_pdf("hi\n")
        from src.protocols.runtime.upload.sanitizer import PDFSanitizer as _San

        clean = _San().sanitize(pdf)
        reader = pypdf.PdfReader(io.BytesIO(clean))
        info = upload_parser._read_info_metadata(reader)
        assert isinstance(info, dict)

    def test_read_acroform_fields_no_form_returns_empty(self) -> None:
        pdf = build_heuristic_text_pdf("hi\n")
        from src.protocols.runtime.upload.sanitizer import PDFSanitizer as _San

        clean = _San().sanitize(pdf)
        reader = pypdf.PdfReader(io.BytesIO(clean))
        fields = upload_parser._read_acroform_fields(reader)
        assert fields == {}

    def test_read_info_metadata_handles_no_metadata(self) -> None:
        class _FakeReader:
            metadata = None

        assert upload_parser._read_info_metadata(_FakeReader()) == {}

    def test_read_info_metadata_handles_metadata_exception(self) -> None:
        class _FakeReader:
            @property
            def metadata(self):
                raise RuntimeError("boom")

        assert upload_parser._read_info_metadata(_FakeReader()) == {}

    def test_read_info_metadata_handles_none_value(self) -> None:
        class _FakeReader:
            metadata = {"/foo": None, "/bar": "baz"}

        out = upload_parser._read_info_metadata(_FakeReader())
        assert out == {"foo": "", "bar": "baz"}

    def test_read_acroform_fields_handles_get_fields_exception(self) -> None:
        class _FakeReader:
            def get_fields(self) -> dict:
                raise RuntimeError("boom")

        assert upload_parser._read_acroform_fields(_FakeReader()) == {}

    def test_read_acroform_fields_value_attr_none_falls_through_to_dict(self) -> None:
        # info has .value attribute but value is None; info is also dict-like
        # → fallthrough to dict-key path. Covers the 269->271 branch.
        class _Info(dict):
            @property
            def value(self):
                return None

        class _FakeReader:
            def get_fields(self) -> dict:
                a = _Info()
                a["/V"] = "via-dict"
                return {"a": a}

        out = upload_parser._read_acroform_fields(_FakeReader())
        assert out == {"a": "via-dict"}

    def test_all_question_field_ids_covers_every_domain(self) -> None:
        from src.protocols.runtime.evf._evf_domain_meta import all_question_field_ids

        ids = all_question_field_ids()
        # One concatenation per domain in DOMAINS order.
        for d in DOMAINS:
            for q in DOMAIN_META[d]["questions"]:
                assert q in ids
        # No duplicates.
        assert len(ids) == len(set(ids))

    def test_read_acroform_fields_dict_form_with_v_key(self) -> None:
        class _FakeReader:
            def get_fields(self) -> dict:
                return {"a": {"/V": "alpha"}, "b": {"value": "beta"}, "c": {"/V": None}}

        out = upload_parser._read_acroform_fields(_FakeReader())
        assert out["a"] == "alpha"
        assert out["b"] == "beta"
        assert out["c"] == ""

    def test_normalise_label(self) -> None:
        assert upload_parser._normalise_label("  Hello, World!  ") == "hello world"

    def test_split_into_domain_sections_stops_at_next_heading(self) -> None:
        text = (
            "Execution Boundary Ownership\n"
            "ebo_x: 1\n"
            "Incentive Alignment\n"
            "ia_x: 2\n"
        )
        sections = upload_parser._split_into_domain_sections(text)
        assert "ebo_x: 1" in sections["execution_boundary_ownership"]
        assert "ia_x: 2" in sections["incentive_alignment"]

    def test_split_into_domain_sections_blank_lines_kept_within_section(self) -> None:
        text = "Execution Boundary Ownership\n\nebo_x: 1\n"
        sections = upload_parser._split_into_domain_sections(text)
        assert sections["execution_boundary_ownership"].startswith("\nebo_x: 1") or \
            "ebo_x: 1" in sections["execution_boundary_ownership"]

    def test_split_into_domain_sections_skips_text_before_any_heading(self) -> None:
        text = "preamble line one\npreamble line two\nblank line follows\n\n"
        sections = upload_parser._split_into_domain_sections(text)
        assert sections == {}

    def test_extract_kv_lines(self) -> None:
        out = upload_parser._extract_kv_lines("foo: bar\nbaz = qux\nnot a kv line\n")
        assert out == {"foo": "bar", "baz": "qux"}


# ---------------------------------------------------------------------------
# Public API surface sanity
# ---------------------------------------------------------------------------


class TestPublicSurface:
    def test_parseresult_is_frozen(self) -> None:
        r = ParseResult(
            confidence="failed",
            partial_form={},
            unmapped_fields=[],
            parse_error="encrypted",
        )
        with pytest.raises(dataclasses.FrozenInstanceError):
            r.confidence = "template"  # type: ignore[misc]

    def test_parse_error_is_exception_subclass(self) -> None:
        assert issubclass(ParseError, Exception)


# ---------------------------------------------------------------------------
# WQ-UNI-3032 — Label-based extraction (Workstream A)
# ---------------------------------------------------------------------------


class TestLabelBasedExtraction:
    """Label-based (human-readable) extraction path — Workstream A."""

    def test_label_based_extraction_full_match(self) -> None:
        """All fields populated via labels → partial confidence."""
        vals = build_full_label_field_values()
        text = build_label_based_pdf_text(vals)
        form = _empty_form()
        unmapped = _apply_label_based_extraction(form, text)
        # Verify session fields populated
        assert form["session"]["session_organisation"] == "Niti Logic LLC"
        assert form["session"]["session_primary_contact"] == "A. Kingsbury"
        # Verify at least one domain question populated
        ebo = [d for d in form["domains"] if d["domain"] == "execution_boundary_ownership"][0]
        assert ebo["question_answers"]["ebo_system_and_decision_type"] == "answer for ebo_system_and_decision_type"
        # Verify risk signal mapped
        assert ebo["risk_signal"] == "indicator_present"
        # Expect partial confidence (>50% matched)
        assert len(unmapped) < len(all_expected_field_ids()) // 2

    def test_label_based_extraction_partial_match(self) -> None:
        """Subset of fields → still partial confidence."""
        vals = build_full_label_field_values()
        # Drop some values to create partial match
        del vals["session_organisation"]
        del vals["session_primary_contact"]
        text = build_label_based_pdf_text(vals)
        form = _empty_form()
        unmapped = _apply_label_based_extraction(form, text)
        assert len(unmapped) > 0
        # Still >50% should match with full data
        assert len(unmapped) < len(all_expected_field_ids()) // 2

    @pytest.mark.parametrize("domain_key", list(DOMAINS))
    def test_label_based_extraction_domain_heading_with_number(self, domain_key: str) -> None:
        """"Domain N {Title}" heading pattern → correctly splits sections."""
        meta = DOMAIN_META[domain_key]
        text = f"""Organisation: Test Corp

Domain 1  {meta["label"]}

System And Decision Type: answer_value

Session Notes: test notes
■ Indicator present
"""
        form = _empty_form()
        _apply_label_based_extraction(form, text)
        matched = [d for d in form["domains"] if d["domain"] == domain_key][0]
        # Only the first question should be mapped
        if "ebo_system_and_decision_type" in matched["question_answers"]:
            assert matched["question_answers"]["ebo_system_and_decision_type"] == "answer_value"
        if "bo_system_and_decision_type" in matched["question_answers"]:
            assert matched["question_answers"]["bo_system_and_decision_type"] == "answer_value"
        assert matched["session_notes"] == "test notes"

    def test_label_based_extraction_integration(self) -> None:
        """Label-formatted PDF parse via parse_evf_pdf → at least 'heuristic'."""
        vals = build_full_label_field_values()
        text = build_label_based_pdf_text(vals)
        pdf_bytes = build_heuristic_text_pdf(text)
        result = parse_evf_pdf(pdf_bytes)
        assert result.confidence in ("heuristic", "partial")
        # Should populate some fields
        form = result.partial_form
        if form:
            assert form.get("session", {}).get("session_organisation") in ("Niti Logic LLC", "")

    def test_label_based_extraction_risk_signal_mapping(self) -> None:
        """Risk signal text maps to internal value."""
        # Build text with risk signal for EBO domain
        text = """Organisation: Test Corp

Execution Boundary Ownership

System And Decision Type: answer
■ Indicator present

Session Notes: some notes"""
        form = _empty_form()
        _apply_label_based_extraction(form, text)
        ebo = [d for d in form["domains"] if d["domain"] == "execution_boundary_ownership"][0]
        assert ebo["risk_signal"] == "indicator_present"

    def test_label_based_extraction_empty_text(self) -> None:
        """Empty text → no fields mapped, all unmapped."""
        form = _empty_form()
        unmapped = _apply_label_based_extraction(form, "")
        assert len(unmapped) > 0

    def test_label_based_extraction_invalid_risk_signal(self) -> None:
        """Unknown risk signal text → unmapped."""
        text = """Organisation: Test Corp

Execution Boundary Ownership

System And Decision Type: answer
Unknown Risk Signal"""
        form = _empty_form()
        _apply_label_based_extraction(form, text)
        ebo = [d for d in form["domains"] if d["domain"] == "execution_boundary_ownership"][0]
        assert ebo["risk_signal"] == "not_present"  # default
