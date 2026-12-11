"""
Unit tests for runtime/evf/wire_shape.py -- WQ-UNI-3040.

Pure-helper deterministic vectors. Covers:
- classify_field_values_shape: NESTED / FLAT / AMBIGUOUS classifications.
- flatten_nested_field_values: rule-by-rule transformation.
- Idempotency contract (flatten not called on FLAT inputs by the helper).
- Composite-key invariance (flatten does not mutate input).

Coverage target: 100% on runtime/evf/wire_shape.py.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.evf._evf_domain_meta import DOMAIN_META, DOMAINS
from src.protocols.runtime.evf.wire_shape import (
    EVFAmbiguousPayloadError,
    EVFUnknownDomainError,
    EVFUnknownQuestionKeyError,
    classify_field_values_shape,
    flatten_nested_field_values,
)


# ---------------------------------------------------------------------------
# Helper: build a full happy-path nested payload from DOMAIN_META.
# ---------------------------------------------------------------------------


def _full_nested(
    *,
    session_reference: str = "RBM-EVF-001",
    assessment_type: str = "initial",
    date_of_intake: str = "2026-04-26",
    risk_signal: str = "indicator_present",
    notes: str = "Test notes.",
    priority: str = "Take action now.",
) -> dict:
    domain_responses = []
    for domain in DOMAINS:
        meta = DOMAIN_META[domain]
        prefix = meta["notesField"].split("_")[0]
        qa = {q: f"answer for {q}" for q in meta["questions"]}
        domain_responses.append({
            "domain": domain,
            "risk_signal": risk_signal,
            "session_notes": f"{prefix} notes -- {notes}",
            "question_answers": qa,
            "priority_action": f"{prefix} priority -- {priority}",
        })
    return {
        "session": {
            "session_organisation": "Test Org",
            "session_primary_contact": "Alice",
            "session_role_title": "Practitioner",
            "session_date_of_intake": date_of_intake,
            "session_completed_by": "Alice",
            "session_reference": session_reference,
            "instrument_id": "evf-intake-v2-niti",
            "instrument_version": "1.0",
            "assessment_type": assessment_type,
            "prequal_gate_passed": True,
            "prequal_id": "PREQUAL-EVF-XYZ",
        },
        "domain_responses": domain_responses,
        "diagnostic": {
            "practitioner_notes": "Diag notes.",
            "recommended_next_steps": "Steps.",
        },
    }


def _full_flat(
    *,
    session_reference: str = "RBM-EVF-001",
    assessment_type: str = "initial",
    date_of_intake: str = "2026-04-26",
) -> dict:
    flat: dict = {
        "session_organisation": "Test Org",
        "session_primary_contact": "Alice",
        "session_role_title": "Practitioner",
        "session_date_of_intake": date_of_intake,
        "session_completed_by": "Alice",
        "session_reference": session_reference,
        "instrument_id": "evf-intake-v2-niti",
        "instrument_version": "1.0",
        "assessment_type": assessment_type,
        "prequal_gate_passed": True,
        "prequal_id": "PREQUAL-EVF-XYZ",
    }
    for domain in DOMAINS:
        meta = DOMAIN_META[domain]
        prefix = meta["notesField"].split("_")[0]
        for q in meta["questions"]:
            flat[q] = f"answer for {q}"
        flat[f"{prefix}_risk_signal"] = "indicator_present"
        flat[f"{prefix}_session_notes"] = f"{prefix} notes"
    return flat


# ---------------------------------------------------------------------------
# classify_field_values_shape -- NESTED / FLAT / AMBIGUOUS
# ---------------------------------------------------------------------------


class TestClassifyShape:
    def test_full_nested_payload_is_nested(self) -> None:
        assert classify_field_values_shape(_full_nested()) == "NESTED"

    def test_session_only_is_nested(self) -> None:
        assert classify_field_values_shape({"session": {}}) == "NESTED"

    def test_domain_responses_only_is_nested(self) -> None:
        assert classify_field_values_shape({"domain_responses": []}) == "NESTED"

    def test_diagnostic_only_is_nested(self) -> None:
        assert classify_field_values_shape({"diagnostic": {}}) == "NESTED"

    def test_full_flat_payload_is_flat(self) -> None:
        assert classify_field_values_shape(_full_flat()) == "FLAT"

    def test_single_domain_field_is_flat(self) -> None:
        assert classify_field_values_shape(
            {"ebo_system_and_decision_type": "x"}
        ) == "FLAT"

    def test_single_session_field_is_flat(self) -> None:
        assert classify_field_values_shape({"session_organisation": "x"}) == "FLAT"

    def test_single_diagnostic_flat_field_is_flat(self) -> None:
        assert classify_field_values_shape(
            {"diagnostic_practitioner_notes": "x"}
        ) == "FLAT"

    def test_nested_with_unknown_extra_is_nested(self) -> None:
        assert classify_field_values_shape(
            {"session": {}, "_version": "v2-flat"}
        ) == "NESTED"

    def test_flat_with_unknown_extra_is_flat(self) -> None:
        assert classify_field_values_shape(
            {"ebo_system_and_decision_type": "x", "_version": "v2-flat"}
        ) == "FLAT"

    def test_mixed_session_and_domain_field_is_ambiguous(self) -> None:
        assert classify_field_values_shape(
            {"session": {}, "ebo_system_and_decision_type": "x"}
        ) == "AMBIGUOUS"

    def test_mixed_domain_responses_and_session_field_is_ambiguous(self) -> None:
        assert classify_field_values_shape(
            {"domain_responses": [], "session_organisation": "x"}
        ) == "AMBIGUOUS"

    def test_mixed_diagnostic_block_and_diagnostic_flat_is_ambiguous(self) -> None:
        assert classify_field_values_shape(
            {"diagnostic": {}, "diagnostic_practitioner_notes": "x"}
        ) == "AMBIGUOUS"

    def test_empty_dict_is_ambiguous(self) -> None:
        assert classify_field_values_shape({}) == "AMBIGUOUS"

    def test_only_unknown_keys_is_ambiguous(self) -> None:
        assert classify_field_values_shape(
            {"_version": "v2-flat", "foo": "bar"}
        ) == "AMBIGUOUS"

    def test_session_none_value_still_classified_nested(self) -> None:
        # Presence-of-key is the sentinel, not truthiness.
        assert classify_field_values_shape({"session": None}) == "NESTED"

    @pytest.mark.parametrize("domain", list(DOMAINS))
    def test_each_domain_prefix_alone_is_flat(self, domain: str) -> None:
        meta = DOMAIN_META[domain]
        prefix = meta["notesField"].split("_")[0] or domain.split("_")[0]
        assert classify_field_values_shape({f"{prefix}_some_field": "x"}) == "FLAT"


# ---------------------------------------------------------------------------
# flatten_nested_field_values
# ---------------------------------------------------------------------------


class TestFlattenNested:
    def test_full_happy_path_produces_all_expected_flat_keys(self) -> None:
        nested = _full_nested()
        flat = flatten_nested_field_values(nested)

        # Every session key is at the top level.
        for k, v in nested["session"].items():
            assert flat[k] == v

        # Every per-domain question / risk_signal / session_notes /
        # priority_action is present. Org-wide EU AI Act domains
        # (ail, fria) emit the schema-aligned _euaia_ priority namespace
        # per WQ-UNI-3191 change 6.
        _EUAIA_ORG_WIDE = {"ail", "fria"}
        for domain in DOMAINS:
            meta = DOMAIN_META[domain]
            prefix = meta["notesField"].split("_")[0]
            for q in meta["questions"]:
                assert flat[q] == f"answer for {q}"
            assert flat[f"{prefix}_risk_signal"] == "indicator_present"
            assert flat[f"{prefix}_session_notes"].startswith(prefix)
            if domain in _EUAIA_ORG_WIDE:
                assert flat[f"diagnostic_euaia_priority_action_{prefix}"].startswith(prefix)
            else:
                assert flat[f"diagnostic_priority_action_{prefix}"].startswith(prefix)

        # Diagnostic top-level keys.
        assert flat["diagnostic_practitioner_notes"] == "Diag notes."
        assert flat["diagnostic_recommended_next_steps"] == "Steps."

    def test_empty_domain_responses_array_produces_no_per_domain_keys(self) -> None:
        nested = {
            "session": {"session_organisation": "Org"},
            "domain_responses": [],
            "diagnostic": {},
        }
        flat = flatten_nested_field_values(nested)
        assert flat == {"session_organisation": "Org"}

    def test_missing_session_omits_session_keys(self) -> None:
        nested = {"domain_responses": []}
        flat = flatten_nested_field_values(nested)
        assert flat == {}

    def test_missing_diagnostic_omits_diagnostic_keys(self) -> None:
        nested = {
            "session": {"session_organisation": "Org"},
            "domain_responses": [],
        }
        flat = flatten_nested_field_values(nested)
        assert "diagnostic_practitioner_notes" not in flat
        assert "diagnostic_recommended_next_steps" not in flat

    def test_one_domain_only_emits_only_that_prefix(self) -> None:
        nested = {
            "session": {},
            "domain_responses": [
                {
                    "domain": "execution_boundary_ownership",
                    "risk_signal": "indicator_present",
                    "session_notes": "n",
                    "question_answers": {
                        "ebo_system_and_decision_type": "x",
                    },
                    "priority_action": "p",
                },
            ],
        }
        flat = flatten_nested_field_values(nested)
        assert "ebo_system_and_decision_type" in flat
        assert flat["ebo_risk_signal"] == "indicator_present"
        assert flat["ebo_session_notes"] == "n"
        assert flat["diagnostic_priority_action_ebo"] == "p"
        # Other prefixes absent.
        assert not any(k.startswith("ia_") for k in flat)

    def test_unknown_domain_raises(self) -> None:
        nested = {
            "domain_responses": [{"domain": "made_up_domain", "question_answers": {}}],
        }
        with pytest.raises(EVFUnknownDomainError) as exc_info:
            flatten_nested_field_values(nested)
        assert exc_info.value.unknown_domain == "made_up_domain"
        assert len(exc_info.value.expected_domains) == 22

    def test_unknown_question_key_raises(self) -> None:
        nested = {
            "domain_responses": [
                {
                    "domain": "execution_boundary_ownership",
                    "question_answers": {"xyz_bad_key": "v"},
                },
            ],
        }
        with pytest.raises(EVFUnknownQuestionKeyError) as exc_info:
            flatten_nested_field_values(nested)
        assert exc_info.value.unknown_question_key == "xyz_bad_key"
        assert exc_info.value.domain == "execution_boundary_ownership"
        assert exc_info.value.expected_prefix == "ebo_"

    def test_risk_signal_is_verbatim_copy_no_value_mapping(self) -> None:
        nested = {
            "domain_responses": [
                {
                    "domain": "execution_boundary_ownership",
                    "risk_signal": "indicator_present",
                    "question_answers": {},
                },
            ],
        }
        flat = flatten_nested_field_values(nested)
        # No "■ Indicator present" -> "indicator_present" mapping (that's 3032).
        assert flat["ebo_risk_signal"] == "indicator_present"

    def test_risk_signal_empty_string_copies_through(self) -> None:
        nested = {
            "domain_responses": [
                {
                    "domain": "execution_boundary_ownership",
                    "risk_signal": "",
                    "question_answers": {},
                },
            ],
        }
        flat = flatten_nested_field_values(nested)
        assert flat["ebo_risk_signal"] == ""

    def test_priority_action_top_level_wins_over_diagnostic(self, caplog) -> None:
        import logging
        caplog.set_level(logging.DEBUG, logger="runtime.evf.wire_shape")
        nested = {
            "domain_responses": [
                {
                    "domain": "execution_boundary_ownership",
                    "question_answers": {},
                    "priority_action": "TOP_LEVEL_WINS",
                },
            ],
            "diagnostic": {
                "domain_responses": [
                    {
                        "domain": "execution_boundary_ownership",
                        "priority_action": "DIAGNOSTIC_VALUE",
                    },
                ],
            },
        }
        flat = flatten_nested_field_values(nested)
        assert flat["diagnostic_priority_action_ebo"] == "TOP_LEVEL_WINS"
        # Debug log emitted on disagreement.
        assert any(
            "priority_action_mismatch" in (rec.message or "")
            for rec in caplog.records
        )

    def test_priority_action_absent_emits_no_diagnostic_key(self) -> None:
        nested = {
            "domain_responses": [
                {
                    "domain": "execution_boundary_ownership",
                    "question_answers": {},
                },
            ],
        }
        flat = flatten_nested_field_values(nested)
        assert "diagnostic_priority_action_ebo" not in flat

    def test_session_subobject_spreads_verbatim(self) -> None:
        nested = {
            "session": {
                "session_organisation": "Org",
                "instrument_id": "evf-intake-v2-niti",
                "prequal_gate_passed": True,
            },
        }
        flat = flatten_nested_field_values(nested)
        assert flat["session_organisation"] == "Org"
        assert flat["instrument_id"] == "evf-intake-v2-niti"
        assert flat["prequal_gate_passed"] is True

    def test_diagnostic_keys_spread_verbatim(self) -> None:
        nested = {
            "diagnostic": {
                "practitioner_notes": "PN",
                "recommended_next_steps": "RS",
            },
        }
        flat = flatten_nested_field_values(nested)
        assert flat["diagnostic_practitioner_notes"] == "PN"
        assert flat["diagnostic_recommended_next_steps"] == "RS"

    def test_flatten_does_not_mutate_input(self) -> None:
        nested = _full_nested()
        snapshot = repr(nested)
        flatten_nested_field_values(nested)
        assert repr(nested) == snapshot

    def test_composite_key_invariance(self) -> None:
        """
        Composite-key derivation runs BEFORE flatten on the raw nested
        payload. This test confirms flatten does not mutate the
        `session` sub-object that composite-key reads from.
        """
        from src.protocols.runtime.evf.composite_key import derive_composite_key
        nested = _full_nested(session_reference="X-Y-Z")
        # Derive composite key from raw nested.
        ck_before = derive_composite_key(nested["session"])
        # Flatten.
        flat = flatten_nested_field_values(nested)
        # Re-derive from the (still-intact) nested session sub-object.
        ck_after = derive_composite_key(nested["session"])
        assert ck_before == ck_after
        # Sanity: flat output mirrors the same identity tuple.
        assert flat["session_reference"] == "X-Y-Z"
        assert flat["assessment_type"] == "initial"
        assert flat["session_date_of_intake"] == "2026-04-26"

    def test_non_dict_entry_in_domain_responses_is_tolerated(self) -> None:
        nested = {
            "domain_responses": [None, "not a dict", 42],
        }
        flat = flatten_nested_field_values(nested)
        assert flat == {}

    def test_non_dict_question_answers_is_tolerated(self) -> None:
        nested = {
            "domain_responses": [
                {
                    "domain": "execution_boundary_ownership",
                    "question_answers": "not a dict",
                    "risk_signal": "indicator_present",
                },
            ],
        }
        flat = flatten_nested_field_values(nested)
        assert flat == {"ebo_risk_signal": "indicator_present"}

    def test_diagnostic_domain_responses_with_unknown_domain_is_tolerated(self) -> None:
        # OQ1 DEFER: the duplicate diagnostic.domain_responses array is a
        # cleanup target; we tolerate unknown domains there silently
        # (top-level is authoritative).
        nested = {
            "domain_responses": [
                {
                    "domain": "execution_boundary_ownership",
                    "question_answers": {},
                    "priority_action": "P",
                },
            ],
            "diagnostic": {
                "domain_responses": [
                    {"domain": "made_up", "priority_action": "X"},
                    "not a dict",
                ],
            },
        }
        flat = flatten_nested_field_values(nested)
        assert flat["diagnostic_priority_action_ebo"] == "P"

    def test_diagnostic_domain_responses_non_list_tolerated(self) -> None:
        nested = {
            "domain_responses": [],
            "diagnostic": {
                "domain_responses": "not a list",
            },
        }
        flat = flatten_nested_field_values(nested)
        assert flat == {}

    def test_diagnostic_domain_responses_no_disagreement_no_log(self, caplog) -> None:
        import logging
        caplog.set_level(logging.DEBUG, logger="runtime.evf.wire_shape")
        nested = {
            "domain_responses": [
                {
                    "domain": "execution_boundary_ownership",
                    "question_answers": {},
                    "priority_action": "SAME",
                },
            ],
            "diagnostic": {
                "domain_responses": [
                    {
                        "domain": "execution_boundary_ownership",
                        "priority_action": "SAME",
                    },
                ],
            },
        }
        flatten_nested_field_values(nested)
        assert not any(
            "priority_action_mismatch" in (rec.message or "")
            for rec in caplog.records
        )


# ---------------------------------------------------------------------------
# Module-level constants sanity (defensive — DOMAIN_META invariants).
# ---------------------------------------------------------------------------


def test_module_derives_all_domain_prefixes() -> None:
    from src.protocols.runtime.evf.wire_shape import _DOMAIN_PREFIXES
    # 17 existing + 4 unique from addendum (fria_ctx shares "fria" prefix)
    assert len(_DOMAIN_PREFIXES) == 21
    assert _DOMAIN_PREFIXES == frozenset(
        {"ebo", "ia", "ap", "sc", "eq", "ar", "dcv", "gip", "lle", "na",
         "tdg", "tdo", "lca", "pdt", "trc", "ail", "fria",
         "dpia", "art22", "harm", "pract"}
    )


def test_exception_classes_carry_documented_attributes() -> None:
    e1 = EVFUnknownDomainError(unknown_domain="x", expected_domains=("a", "b"))
    assert e1.unknown_domain == "x"
    assert e1.expected_domains == ("a", "b")
    assert "x" in str(e1)

    e2 = EVFUnknownQuestionKeyError(
        unknown_question_key="bad", domain="ebo", expected_prefix="ebo_",
    )
    assert e2.unknown_question_key == "bad"
    assert e2.domain == "ebo"
    assert e2.expected_prefix == "ebo_"
    assert "bad" in str(e2)


def test_ambiguous_payload_error_is_exception() -> None:
    with pytest.raises(EVFAmbiguousPayloadError):
        raise EVFAmbiguousPayloadError("test")
