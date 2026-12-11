"""
WQ-UNI-241b — GAP-207-4: Tests for InputDataSchema.

Coverage target: 100% of runtime/compliance/eu_ai_act/input_data_schema.py

Tests:
  - InputDataSchema frozen dataclass construction (direct)
  - from_dict() with all fields present
  - from_dict() with missing optional fields (defaults)
  - from_dict() with missing required fields (empty string defaults)
  - from_dict() with special_categories as list and tuple
  - from_dict() with special_categories as non-iterable scalar
  - validate() passes when all required fields are set
  - validate() raises InputDataSchemaError when required fields are empty
  - validate() reports correct missing_fields
  - to_dict() serialises all fields including _article_refs
  - enforce_input_data_schema() with InputDataSchema input (valid)
  - enforce_input_data_schema() with dict input (valid)
  - enforce_input_data_schema() with dict input missing required field (raises)
  - enforce_input_data_schema() with invalid type (raises)
  - InputDataSchemaError carries reason and missing_fields
"""

from __future__ import annotations

import dataclasses

import pytest

from src.protocols.runtime.compliance.eu_ai_act.input_data_schema import (
    InputDataSchema,
    InputDataSchemaError,
    enforce_input_data_schema,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

FULL_DICT = {
    "dataset_id": "ds-001",
    "dataset_version": "1.0",
    "data_source": "EHR-system-v2",
    "relevance_attested": True,
    "representativeness_attested": True,
    "bias_examined": True,
    "data_gaps_documented": True,
    "collection_process_ref": "DOC-ART10-001",
    "personal_data_present": True,
    "special_categories": ["health", "biometric"],
    "extra_field": "preserved",
}


def make_valid_schema(**overrides) -> InputDataSchema:
    kwargs = dict(
        dataset_id="ds-001",
        dataset_version="1.0",
        data_source="EHR-system-v2",
        relevance_attested=True,
        representativeness_attested=True,
        bias_examined=True,
        data_gaps_documented=True,
        collection_process_ref="DOC-ART10-001",
        personal_data_present=True,
        special_categories=("health",),
        free_form_payload={"k": "v"},
    )
    kwargs.update(overrides)
    return InputDataSchema(**kwargs)


# ---------------------------------------------------------------------------
# Construction
# ---------------------------------------------------------------------------

class TestInputDataSchemaConstruction:
    def test_direct_construction_is_frozen(self):
        schema = make_valid_schema()
        # Verify the dataclass is declared frozen via its params
        assert schema.__dataclass_params__.frozen is True

    def test_all_fields_stored(self):
        schema = make_valid_schema()
        assert schema.dataset_id == "ds-001"
        assert schema.dataset_version == "1.0"
        assert schema.data_source == "EHR-system-v2"
        assert schema.relevance_attested is True
        assert schema.representativeness_attested is True
        assert schema.bias_examined is True
        assert schema.data_gaps_documented is True
        assert schema.collection_process_ref == "DOC-ART10-001"
        assert schema.personal_data_present is True
        assert schema.special_categories == ("health",)
        assert schema.free_form_payload == {"k": "v"}

    def test_default_special_categories_is_empty_tuple(self):
        schema = InputDataSchema(
            dataset_id="ds-002",
            dataset_version="2.0",
            data_source="src",
            relevance_attested=False,
            representativeness_attested=False,
            bias_examined=False,
            data_gaps_documented=False,
            collection_process_ref="ref",
            personal_data_present=False,
        )
        assert schema.special_categories == ()

    def test_default_free_form_payload_is_empty_dict(self):
        schema = InputDataSchema(
            dataset_id="ds-002",
            dataset_version="2.0",
            data_source="src",
            relevance_attested=False,
            representativeness_attested=False,
            bias_examined=False,
            data_gaps_documented=False,
            collection_process_ref="ref",
            personal_data_present=False,
        )
        assert schema.free_form_payload == {}


# ---------------------------------------------------------------------------
# from_dict
# ---------------------------------------------------------------------------

class TestFromDict:
    def test_full_dict_all_fields(self):
        schema = InputDataSchema.from_dict(FULL_DICT)
        assert schema.dataset_id == "ds-001"
        assert schema.dataset_version == "1.0"
        assert schema.data_source == "EHR-system-v2"
        assert schema.relevance_attested is True
        assert schema.representativeness_attested is True
        assert schema.bias_examined is True
        assert schema.data_gaps_documented is True
        assert schema.collection_process_ref == "DOC-ART10-001"
        assert schema.personal_data_present is True
        assert schema.special_categories == ("health", "biometric")
        assert schema.free_form_payload["extra_field"] == "preserved"

    def test_missing_optional_booleans_default_to_false(self):
        schema = InputDataSchema.from_dict({
            "dataset_id": "ds-x",
            "dataset_version": "1",
            "data_source": "src",
            "collection_process_ref": "ref",
        })
        assert schema.relevance_attested is False
        assert schema.representativeness_attested is False
        assert schema.bias_examined is False
        assert schema.data_gaps_documented is False
        assert schema.personal_data_present is False

    def test_missing_required_strings_default_to_empty(self):
        schema = InputDataSchema.from_dict({})
        assert schema.dataset_id == ""
        assert schema.dataset_version == ""
        assert schema.data_source == ""
        assert schema.collection_process_ref == ""

    def test_special_categories_from_list(self):
        schema = InputDataSchema.from_dict({"special_categories": ["health", "biometric"]})
        assert schema.special_categories == ("health", "biometric")

    def test_special_categories_from_tuple(self):
        schema = InputDataSchema.from_dict({"special_categories": ("genetic",)})
        assert schema.special_categories == ("genetic",)

    def test_special_categories_non_iterable_scalar_defaults_to_empty(self):
        schema = InputDataSchema.from_dict({"special_categories": 42})
        assert schema.special_categories == ()

    def test_free_form_payload_preserves_all_keys(self):
        data = {"dataset_id": "d", "dataset_version": "v", "custom_key": [1, 2, 3]}
        schema = InputDataSchema.from_dict(data)
        assert schema.free_form_payload["custom_key"] == [1, 2, 3]


# ---------------------------------------------------------------------------
# validate
# ---------------------------------------------------------------------------

class TestValidate:
    def test_valid_schema_does_not_raise(self):
        schema = make_valid_schema()
        schema.validate()  # must not raise

    def test_missing_dataset_id_raises(self):
        schema = make_valid_schema(dataset_id="")
        with pytest.raises(InputDataSchemaError) as exc_info:
            schema.validate()
        assert "dataset_id" in exc_info.value.missing_fields

    def test_missing_dataset_version_raises(self):
        schema = make_valid_schema(dataset_version="")
        with pytest.raises(InputDataSchemaError) as exc_info:
            schema.validate()
        assert "dataset_version" in exc_info.value.missing_fields

    def test_missing_data_source_raises(self):
        schema = make_valid_schema(data_source="")
        with pytest.raises(InputDataSchemaError) as exc_info:
            schema.validate()
        assert "data_source" in exc_info.value.missing_fields

    def test_missing_collection_process_ref_raises(self):
        schema = make_valid_schema(collection_process_ref="")
        with pytest.raises(InputDataSchemaError) as exc_info:
            schema.validate()
        assert "collection_process_ref" in exc_info.value.missing_fields

    def test_multiple_missing_fields_all_reported(self):
        schema = make_valid_schema(dataset_id="", dataset_version="", data_source="")
        with pytest.raises(InputDataSchemaError) as exc_info:
            schema.validate()
        missing = exc_info.value.missing_fields
        assert "dataset_id" in missing
        assert "dataset_version" in missing
        assert "data_source" in missing

    def test_error_str_contains_reason(self):
        schema = make_valid_schema(dataset_id="")
        with pytest.raises(InputDataSchemaError) as exc_info:
            schema.validate()
        assert "InputDataSchema validation error" in str(exc_info.value)


# ---------------------------------------------------------------------------
# to_dict
# ---------------------------------------------------------------------------

class TestToDict:
    def test_all_fields_present(self):
        schema = make_valid_schema()
        d = schema.to_dict()
        assert d["dataset_id"] == "ds-001"
        assert d["dataset_version"] == "1.0"
        assert d["data_source"] == "EHR-system-v2"
        assert d["relevance_attested"] is True
        assert d["representativeness_attested"] is True
        assert d["bias_examined"] is True
        assert d["data_gaps_documented"] is True
        assert d["collection_process_ref"] == "DOC-ART10-001"
        assert d["personal_data_present"] is True
        assert d["special_categories"] == ["health"]
        assert d["free_form_payload"] == {"k": "v"}

    def test_article_refs_present(self):
        schema = make_valid_schema()
        d = schema.to_dict()
        refs = d["_article_refs"]
        assert refs["relevance"] == "ART-10(2)(b)"
        assert refs["representativeness"] == "ART-10(2)(c)"
        assert refs["bias"] == "ART-10(2)(f)"
        assert refs["data_gaps"] == "ART-10(2)(g)"
        assert refs["collection"] == "ART-10(3)"
        assert refs["privacy"] == "ART-10(5)"

    def test_special_categories_serialised_as_list(self):
        schema = make_valid_schema(special_categories=("health", "biometric"))
        d = schema.to_dict()
        assert isinstance(d["special_categories"], list)
        assert d["special_categories"] == ["health", "biometric"]


# ---------------------------------------------------------------------------
# InputDataSchemaError
# ---------------------------------------------------------------------------

class TestInputDataSchemaError:
    def test_reason_attribute(self):
        err = InputDataSchemaError(reason="test reason", missing_fields=("f1",))
        assert err.reason == "test reason"

    def test_missing_fields_attribute(self):
        err = InputDataSchemaError(reason="r", missing_fields=("x", "y"))
        assert err.missing_fields == ("x", "y")

    def test_default_missing_fields_is_empty(self):
        err = InputDataSchemaError(reason="r")
        assert err.missing_fields == ()

    def test_str_representation(self):
        err = InputDataSchemaError(reason="bad input")
        assert "InputDataSchema validation error" in str(err)
        assert "bad input" in str(err)


# ---------------------------------------------------------------------------
# enforce_input_data_schema
# ---------------------------------------------------------------------------

class TestEnforceInputDataSchema:
    def test_valid_dict_returns_schema(self):
        data = {
            "dataset_id": "ds-001",
            "dataset_version": "1.0",
            "data_source": "src",
            "collection_process_ref": "ref",
        }
        schema = enforce_input_data_schema(data)
        assert isinstance(schema, InputDataSchema)
        assert schema.dataset_id == "ds-001"

    def test_valid_schema_instance_returned_as_is(self):
        original = make_valid_schema()
        result = enforce_input_data_schema(original)
        assert result is original

    def test_invalid_dict_missing_required_raises(self):
        data = {"dataset_id": "", "dataset_version": "", "data_source": "", "collection_process_ref": ""}
        with pytest.raises(InputDataSchemaError) as exc_info:
            enforce_input_data_schema(data)
        assert exc_info.value.missing_fields

    def test_invalid_schema_instance_raises(self):
        schema = make_valid_schema(dataset_id="")
        with pytest.raises(InputDataSchemaError):
            enforce_input_data_schema(schema)

    def test_invalid_type_raises(self):
        with pytest.raises(InputDataSchemaError) as exc_info:
            enforce_input_data_schema("not a dict")
        assert "str" in exc_info.value.reason

    def test_invalid_type_none_raises(self):
        with pytest.raises(InputDataSchemaError) as exc_info:
            enforce_input_data_schema(None)
        assert "NoneType" in exc_info.value.reason

    def test_invalid_type_list_raises(self):
        with pytest.raises(InputDataSchemaError) as exc_info:
            enforce_input_data_schema([1, 2, 3])
        assert "list" in exc_info.value.reason
