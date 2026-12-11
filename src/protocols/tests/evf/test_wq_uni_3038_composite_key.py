"""
Unit tests for `runtime.evf.composite_key` -- WQ-UNI-3038.

Pure unit tests: no FastAPI / instrument / IO dependencies. Validates the
normalisation rules in the architect design doc (team/handoffs/
WQ-UNI-3038_architect_design.md, "Composite-key derivation rules").
"""

import pytest

from src.protocols.runtime.evf.composite_key import (
    AssessmentType,
    ERR_INVALID_ASSESSMENT_TYPE,
    ERR_INVALID_DATE_OF_INTAKE,
    ERR_MISSING_SESSION_REFERENCE,
    EVFCompositeKeyError,
    InvalidAssessmentTypeError,
    InvalidDateOfIntakeError,
    MissingSessionReferenceError,
    derive_composite_key,
)


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------

def test_happy_path_returns_normalised_triplet() -> None:
    key = derive_composite_key({
        "session_reference": "TAM-EVF-001",
        "assessment_type": "initial",
        "session_date_of_intake": "2026-04-26",
    })
    assert key == ("TAM-EVF-001", "initial", "2026-04-26")


def test_strips_outer_whitespace_on_session_reference() -> None:
    key = derive_composite_key({
        "session_reference": "   TAM-EVF-001   ",
        "assessment_type": "reassessment",
        "session_date_of_intake": "2026-04-26",
    })
    assert key[0] == "TAM-EVF-001"


def test_does_not_collapse_internal_whitespace() -> None:
    """Architect note 3676: parser noise like double-space + (DEMO) is
    preserved verbatim. Whitespace hygiene belongs upstream."""
    key = derive_composite_key({
        "session_reference": "RBM-EVF-001  (DEMO)",
        "assessment_type": "initial",
        "session_date_of_intake": "2026-04-26",
    })
    assert key[0] == "RBM-EVF-001  (DEMO)"


def test_session_reference_is_case_sensitive() -> None:
    upper = derive_composite_key({
        "session_reference": "TAM-EVF-001",
        "assessment_type": "initial",
        "session_date_of_intake": "2026-04-26",
    })
    lower = derive_composite_key({
        "session_reference": "tam-evf-001",
        "assessment_type": "initial",
        "session_date_of_intake": "2026-04-26",
    })
    assert upper != lower


def test_all_assessment_types_accepted() -> None:
    for at in AssessmentType:
        key = derive_composite_key({
            "session_reference": "TAM-EVF-001",
            "assessment_type": at.value,
            "session_date_of_intake": "2026-04-26",
        })
        assert key[1] == at.value


# ---------------------------------------------------------------------------
# Missing session_reference -> ERR_EVF_MISSING_SESSION_REFERENCE
# ---------------------------------------------------------------------------

def test_payload_not_a_dict_raises_missing_reference() -> None:
    with pytest.raises(MissingSessionReferenceError) as excinfo:
        derive_composite_key(None)
    assert excinfo.value.code == ERR_MISSING_SESSION_REFERENCE


def test_payload_non_string_reference_raises_missing_reference() -> None:
    with pytest.raises(MissingSessionReferenceError) as excinfo:
        derive_composite_key({
            "session_reference": 12345,
            "assessment_type": "initial",
            "session_date_of_intake": "2026-04-26",
        })
    assert excinfo.value.code == ERR_MISSING_SESSION_REFERENCE


def test_empty_after_strip_raises_missing_reference() -> None:
    with pytest.raises(MissingSessionReferenceError) as excinfo:
        derive_composite_key({
            "session_reference": "    ",
            "assessment_type": "initial",
            "session_date_of_intake": "2026-04-26",
        })
    assert excinfo.value.code == ERR_MISSING_SESSION_REFERENCE


def test_missing_reference_key_raises_missing_reference() -> None:
    with pytest.raises(MissingSessionReferenceError):
        derive_composite_key({
            "assessment_type": "initial",
            "session_date_of_intake": "2026-04-26",
        })


# ---------------------------------------------------------------------------
# Invalid assessment_type -> ERR_EVF_INVALID_ASSESSMENT_TYPE
# ---------------------------------------------------------------------------

def test_unknown_assessment_type_raises() -> None:
    with pytest.raises(InvalidAssessmentTypeError) as excinfo:
        derive_composite_key({
            "session_reference": "TAM-EVF-001",
            "assessment_type": "not_an_enum_member",
            "session_date_of_intake": "2026-04-26",
        })
    assert excinfo.value.code == ERR_INVALID_ASSESSMENT_TYPE


def test_non_string_assessment_type_raises() -> None:
    with pytest.raises(InvalidAssessmentTypeError):
        derive_composite_key({
            "session_reference": "TAM-EVF-001",
            "assessment_type": None,
            "session_date_of_intake": "2026-04-26",
        })


# ---------------------------------------------------------------------------
# Invalid date_of_intake -> ERR_EVF_INVALID_DATE_OF_INTAKE
# ---------------------------------------------------------------------------

def test_malformed_date_raises() -> None:
    with pytest.raises(InvalidDateOfIntakeError) as excinfo:
        derive_composite_key({
            "session_reference": "TAM-EVF-001",
            "assessment_type": "initial",
            "session_date_of_intake": "26-04-2026",  # not ISO-8601
        })
    assert excinfo.value.code == ERR_INVALID_DATE_OF_INTAKE


def test_empty_date_raises() -> None:
    with pytest.raises(InvalidDateOfIntakeError):
        derive_composite_key({
            "session_reference": "TAM-EVF-001",
            "assessment_type": "initial",
            "session_date_of_intake": "",
        })


def test_non_string_date_raises() -> None:
    with pytest.raises(InvalidDateOfIntakeError):
        derive_composite_key({
            "session_reference": "TAM-EVF-001",
            "assessment_type": "initial",
            "session_date_of_intake": 20260426,
        })


def test_missing_date_raises() -> None:
    with pytest.raises(InvalidDateOfIntakeError):
        derive_composite_key({
            "session_reference": "TAM-EVF-001",
            "assessment_type": "initial",
        })


# ---------------------------------------------------------------------------
# Error hierarchy
# ---------------------------------------------------------------------------

def test_all_errors_subclass_evf_composite_key_error() -> None:
    assert issubclass(MissingSessionReferenceError, EVFCompositeKeyError)
    assert issubclass(InvalidAssessmentTypeError, EVFCompositeKeyError)
    assert issubclass(InvalidDateOfIntakeError, EVFCompositeKeyError)


def test_error_carries_message_attribute() -> None:
    try:
        derive_composite_key({"session_reference": ""})
    except EVFCompositeKeyError as exc:
        assert isinstance(exc.message, str) and exc.message
        assert exc.code == ERR_MISSING_SESSION_REFERENCE
