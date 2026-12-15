"""
WQ-UNI-241b — GAP-207-4: InputDataSchema for Art. 10 Data Governance.

Defines InputDataSchema — a typed, frozen dataclass that gives structure to
the free-form input_data payloads used in high-risk AI decision records.

EU AI Act Article 10 requires that data used by high-risk AI systems be:
  - Relevant and representative (Art. 10(2)(a)-(c))
  - Examined for bias (Art. 10(2)(f))
  - Free of identified data gaps (Art. 10(2)(g))
  - Documented with collection provenance (Art. 10(3))

InputDataSchema captures the fields required to assert these properties on a
single input payload entering a high-risk AI decision. It is intentionally
backward-compatible: callers may construct it from a free-form dict via
InputDataSchema.from_dict() — missing fields resolve to safe defaults.

Admissibility constraints:
  1. InputDataSchema is frozen — no mutation after construction.
  2. from_dict() never raises on missing optional fields; it returns defaults.
  3. validate() raises InputDataSchemaError if required fields are absent.
  4. No inference: field values are taken as supplied; no computation.
  5. All Art. 10 article references are explicit.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Exception
# ---------------------------------------------------------------------------

class InputDataSchemaError(Exception):
    """Raised when an InputDataSchema instance fails validation."""

    def __init__(self, reason: str, missing_fields: Tuple[str, ...] = ()) -> None:
        self.reason = reason
        self.missing_fields = missing_fields
        super().__init__(f"InputDataSchema validation error: {reason}")


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class InputDataSchema:
    """
    Typed schema for input_data payloads in high-risk AI decision records.

    Enforces Art. 10 data governance fields on events carrying input_data.

    Fields
    ------
    dataset_id : str
        Identifier of the dataset from which this input originated.
        Required. Maps to Art. 10(3) collection process traceability.

    dataset_version : str
        Version of the dataset at the time of the decision.
        Required. Enables deterministic replay.

    data_source : str
        Human-readable identifier of the data source (e.g. "EHR-system-v2").
        Required. Maps to Art. 10(3) collection documentation.

    relevance_attested : bool
        True if the input data has been attested as relevant to the intended
        purpose of the high-risk AI system. Maps to Art. 10(2)(b).

    representativeness_attested : bool
        True if the input data has been attested as representative of the
        target population. Maps to Art. 10(2)(c).

    bias_examined : bool
        True if the input data has been examined for possible biases.
        Maps to Art. 10(2)(f).

    data_gaps_documented : bool
        True if data gaps or shortcomings have been identified and documented.
        Maps to Art. 10(2)(g).

    collection_process_ref : str
        Reference to the data collection process documentation.
        Maps to Art. 10(3).

    personal_data_present : bool
        True if the input contains personal data subject to GDPR/Art. 10(5).

    special_categories : Tuple[str, ...]
        Tuple of special category identifiers present in the input
        (e.g. "health", "biometric"). Empty if none. Maps to Art. 10(5).

    free_form_payload : Dict[str, Any]
        Original free-form payload preserved for backward compatibility.
        Carried through unmodified — not validated beyond presence.
    """

    dataset_id: str
    dataset_version: str
    data_source: str
    relevance_attested: bool
    representativeness_attested: bool
    bias_examined: bool
    data_gaps_documented: bool
    collection_process_ref: str
    personal_data_present: bool
    special_categories: Tuple[str, ...] = field(default_factory=tuple)
    free_form_payload: Dict[str, Any] = field(default_factory=dict)

    # ------------------------------------------------------------------
    # Factory
    # ------------------------------------------------------------------

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "InputDataSchema":
        """
        Construct an InputDataSchema from a free-form dict.

        Missing optional fields resolve to safe defaults (False / empty).
        Missing required string fields (dataset_id, dataset_version,
        data_source, collection_process_ref) resolve to empty string "".

        This method never raises — callers should subsequently call
        validate() if they require all required fields to be non-empty.

        Parameters
        ----------
        data : Dict[str, Any]
            Free-form input_data payload.

        Returns
        -------
        InputDataSchema
            Populated from the dict with defaults for absent fields.
        """
        special_categories_raw = data.get("special_categories", [])
        if isinstance(special_categories_raw, (list, tuple)):
            special_categories: Tuple[str, ...] = tuple(str(v) for v in special_categories_raw)
        else:
            special_categories = ()

        free_form = {k: v for k, v in data.items()}

        return cls(
            dataset_id=str(data.get("dataset_id", "")),
            dataset_version=str(data.get("dataset_version", "")),
            data_source=str(data.get("data_source", "")),
            relevance_attested=bool(data.get("relevance_attested", False)),
            representativeness_attested=bool(data.get("representativeness_attested", False)),
            bias_examined=bool(data.get("bias_examined", False)),
            data_gaps_documented=bool(data.get("data_gaps_documented", False)),
            collection_process_ref=str(data.get("collection_process_ref", "")),
            personal_data_present=bool(data.get("personal_data_present", False)),
            special_categories=special_categories,
            free_form_payload=free_form,
        )

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    def validate(self) -> None:
        """
        Validate that all required fields are non-empty.

        Required fields (must be non-empty strings):
          - dataset_id
          - dataset_version
          - data_source
          - collection_process_ref

        Raises
        ------
        InputDataSchemaError
            If any required field is absent (empty string).
        """
        required = {
            "dataset_id": self.dataset_id,
            "dataset_version": self.dataset_version,
            "data_source": self.data_source,
            "collection_process_ref": self.collection_process_ref,
        }
        missing = tuple(k for k, v in required.items() if not v)
        if missing:
            raise InputDataSchemaError(
                reason=f"Required fields missing or empty: {missing}",
                missing_fields=missing,
            )

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------

    def to_dict(self) -> Dict[str, Any]:
        """Return a plain-dict representation suitable for JSON serialisation."""
        return {
            "dataset_id": self.dataset_id,
            "dataset_version": self.dataset_version,
            "data_source": self.data_source,
            "relevance_attested": self.relevance_attested,
            "representativeness_attested": self.representativeness_attested,
            "bias_examined": self.bias_examined,
            "data_gaps_documented": self.data_gaps_documented,
            "collection_process_ref": self.collection_process_ref,
            "personal_data_present": self.personal_data_present,
            "special_categories": list(self.special_categories),
            "free_form_payload": self.free_form_payload,
            "_article_refs": {
                "relevance": "ART-10(2)(b)",
                "representativeness": "ART-10(2)(c)",
                "bias": "ART-10(2)(f)",
                "data_gaps": "ART-10(2)(g)",
                "collection": "ART-10(3)",
                "privacy": "ART-10(5)",
            },
        }


# ---------------------------------------------------------------------------
# Enforcement helper
# ---------------------------------------------------------------------------

def enforce_input_data_schema(input_data: Any) -> InputDataSchema:
    """
    Enforce InputDataSchema on a raw input_data payload.

    If input_data is already an InputDataSchema, it is returned as-is after
    validation. If it is a dict, it is converted via InputDataSchema.from_dict()
    and then validated. Any other type raises InputDataSchemaError.

    Parameters
    ----------
    input_data : Any
        Raw input_data value from an event or decision record.

    Returns
    -------
    InputDataSchema
        Validated schema instance.

    Raises
    ------
    InputDataSchemaError
        If input_data is not a dict or InputDataSchema, or if required
        fields are missing.
    """
    if isinstance(input_data, InputDataSchema):
        input_data.validate()
        return input_data

    if isinstance(input_data, dict):
        schema = InputDataSchema.from_dict(input_data)
        schema.validate()
        return schema

    raise InputDataSchemaError(
        reason=(
            f"input_data must be a dict or InputDataSchema; "
            f"got {type(input_data).__name__}"
        ),
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

__all__ = [
    "InputDataSchema",
    "InputDataSchemaError",
    "enforce_input_data_schema",
]
