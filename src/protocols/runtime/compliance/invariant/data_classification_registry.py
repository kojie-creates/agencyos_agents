"""
Data Classification Registry — WQ-UNI-194
==========================================
Governed artifact — do not modify without architectural review.

Defines the six data classes and provides field-to-classification mapping
for payloads flowing through the invariant enforcement layer.

Data classes:
  - PII_DIRECT (actor_id, user_id, emails) → hash with sha256(salt + value)
  - PHI (medical data) → drop
  - SECRET (credentials, tokens) → drop
  - RAW_INPUT (user prompts) → hash
  - RAW_OUTPUT (model outputs) → hash
  - AUDIT_META (system metadata) → retain

Architecture:
  - DataClass enum — six classification labels
  - FieldClassification dataclass — per-field classification entry
  - DataClassificationRegistry — immutable field-to-class mapping
  - UnclassifiedPayloadFieldError — fail-closed exception for unclassified fields
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Dict, Optional


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class UnclassifiedPayloadFieldError(ValueError):
    """
    Raised when a payload field has no classification in the registry.

    This is a fail-closed error — callers must not proceed with emission
    until all fields are classified.
    """


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class DataClass(str, Enum):
    """
    Six data classification labels.

    Handling rules:
      - PII_DIRECT: hash with sha256(salt + value)
      - PHI: drop (never retain)
      - SECRET: drop (never retain)
      - RAW_INPUT: hash with sha256(salt + value)
      - RAW_OUTPUT: hash with sha256(salt + value)
      - AUDIT_META: retain as-is
    """
    PII_DIRECT = "pii_direct"     # actor_id, user_id, emails
    PHI = "phi"                   # medical data
    SECRET = "secret"             # credentials, tokens
    RAW_INPUT = "raw_input"       # user prompts
    RAW_OUTPUT = "raw_output"     # model outputs
    AUDIT_META = "audit_meta"     # system metadata


class HandlingRule(str, Enum):
    """
    Handling rule per data class.
    """
    HASH = "hash"       # sha256(salt + value)
    DROP = "drop"       # remove from payload
    RETAIN = "retain"   # keep as-is


# Mapping from DataClass to HandlingRule
_DATA_CLASS_HANDLING: dict[DataClass, HandlingRule] = {
    DataClass.PII_DIRECT: HandlingRule.HASH,
    DataClass.PHI: HandlingRule.DROP,
    DataClass.SECRET: HandlingRule.DROP,
    DataClass.RAW_INPUT: HandlingRule.HASH,
    DataClass.RAW_OUTPUT: HandlingRule.HASH,
    DataClass.AUDIT_META: HandlingRule.RETAIN,
}


def get_handling_rule(data_class: DataClass) -> HandlingRule:
    """Return the handling rule for a given data class."""
    return _DATA_CLASS_HANDLING[data_class]


# ---------------------------------------------------------------------------
# FieldClassification entry
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FieldClassification:
    """
    Per-field classification entry.

    Attributes:
        field_name: The payload field name (e.g., "actor_id", "user_prompt")
        data_class: The DataClass this field belongs to
        description: Human-readable description of what this field contains
    """
    field_name: str
    data_class: DataClass
    description: str


# ---------------------------------------------------------------------------
# DataClassificationRegistry
# ---------------------------------------------------------------------------

class DataClassificationRegistry:
    """
    Immutable field-to-classification mapping.

    The registry is built once at module load time and is read-only thereafter.
    This ensures deterministic classification across all writers.

    Fail-closed: get_classification() raises UnclassifiedPayloadFieldError
    for any field not present in the registry.
    """

    # Canonical field classifications — extend this tuple to add new fields
    _CLASSIFICATIONS: tuple[FieldClassification, ...] = (
        # PII_DIRECT fields
        FieldClassification(
            field_name="actor_id",
            data_class=DataClass.PII_DIRECT,
            description="Actor identifier — hashed for audit correlation",
        ),
        FieldClassification(
            field_name="user_id",
            data_class=DataClass.PII_DIRECT,
            description="User identifier — hashed for audit correlation",
        ),
        FieldClassification(
            field_name="email",
            data_class=DataClass.PII_DIRECT,
            description="Email address — hashed for audit correlation",
        ),
        FieldClassification(
            field_name="emails",
            data_class=DataClass.PII_DIRECT,
            description="Email addresses (list or single) — hashed for audit correlation",
        ),
        FieldClassification(
            field_name="authorized_by",
            data_class=DataClass.PII_DIRECT,
            description="Authorizing actor identifier — hashed for audit correlation",
        ),
        FieldClassification(
            field_name="secondary_approver_id",
            data_class=DataClass.PII_DIRECT,
            description="Secondary approver identifier — hashed for audit correlation",
        ),
        FieldClassification(
            field_name="responsible_actor",
            data_class=DataClass.PII_DIRECT,
            description="Responsible actor identifier — hashed for audit correlation",
        ),

        # PHI fields (drop)
        FieldClassification(
            field_name="medical_record_number",
            data_class=DataClass.PHI,
            description="Medical record number — dropped from audit payload",
        ),
        FieldClassification(
            field_name="diagnosis_code",
            data_class=DataClass.PHI,
            description="Medical diagnosis code — dropped from audit payload",
        ),
        FieldClassification(
            field_name="treatment_data",
            data_class=DataClass.PHI,
            description="Treatment or medical procedure data — dropped from audit payload",
        ),
        FieldClassification(
            field_name="health_condition",
            data_class=DataClass.PHI,
            description="Health condition information — dropped from audit payload",
        ),

        # SECRET fields (drop)
        FieldClassification(
            field_name="api_key",
            data_class=DataClass.SECRET,
            description="API key or credential — dropped from audit payload",
        ),
        FieldClassification(
            field_name="api_secret",
            data_class=DataClass.SECRET,
            description="API secret — dropped from audit payload",
        ),
        FieldClassification(
            field_name="access_token",
            data_class=DataClass.SECRET,
            description="OAuth or bearer access token — dropped from audit payload",
        ),
        FieldClassification(
            field_name="refresh_token",
            data_class=DataClass.SECRET,
            description="OAuth refresh token — dropped from audit payload",
        ),
        FieldClassification(
            field_name="private_key",
            data_class=DataClass.SECRET,
            description="Cryptographic private key — dropped from audit payload",
        ),
        FieldClassification(
            field_name="password",
            data_class=DataClass.SECRET,
            description="Password or passphrase — dropped from audit payload",
        ),
        FieldClassification(
            field_name="credential",
            data_class=DataClass.SECRET,
            description="Generic credential — dropped from audit payload",
        ),
        FieldClassification(
            field_name="hmac_key",
            data_class=DataClass.SECRET,
            description="HMAC key material — dropped from audit payload",
        ),
        FieldClassification(
            field_name="signing_key",
            data_class=DataClass.SECRET,
            description="Signing key — dropped from audit payload",
        ),

        # RAW_INPUT fields (hash)
        FieldClassification(
            field_name="user_prompt",
            data_class=DataClass.RAW_INPUT,
            description="Raw user prompt input — hashed for audit correlation",
        ),
        FieldClassification(
            field_name="input_text",
            data_class=DataClass.RAW_INPUT,
            description="Raw text input — hashed for audit correlation",
        ),
        FieldClassification(
            field_name="prompt_content",
            data_class=DataClass.RAW_INPUT,
            description="Prompt content string — hashed for audit correlation",
        ),
        FieldClassification(
            field_name="query",
            data_class=DataClass.RAW_INPUT,
            description="User query string — hashed for audit correlation",
        ),
        FieldClassification(
            field_name="request_body",
            data_class=DataClass.RAW_INPUT,
            description="Raw request body — hashed for audit correlation",
        ),

        # RAW_OUTPUT fields (hash)
        FieldClassification(
            field_name="model_output",
            data_class=DataClass.RAW_OUTPUT,
            description="Raw model output — hashed for audit correlation",
        ),
        FieldClassification(
            field_name="response_text",
            data_class=DataClass.RAW_OUTPUT,
            description="Raw response text — hashed for audit correlation",
        ),
        FieldClassification(
            field_name="completion",
            data_class=DataClass.RAW_OUTPUT,
            description="Model completion string — hashed for audit correlation",
        ),
        FieldClassification(
            field_name="generated_content",
            data_class=DataClass.RAW_OUTPUT,
            description="AI-generated content — hashed for audit correlation",
        ),
        FieldClassification(
            field_name="output_text",
            data_class=DataClass.RAW_OUTPUT,
            description="Output text — hashed for audit correlation",
        ),

        # AUDIT_META fields (retain)
        FieldClassification(
            field_name="violation_id",
            data_class=DataClass.AUDIT_META,
            description="Violation identifier — retained as-is",
        ),
        FieldClassification(
            field_name="control_id",
            data_class=DataClass.AUDIT_META,
            description="UCL control identifier — retained as-is",
        ),
        FieldClassification(
            field_name="violation_type",
            data_class=DataClass.AUDIT_META,
            description="Violation type string — retained as-is",
        ),
        FieldClassification(
            field_name="timestamp",
            data_class=DataClass.AUDIT_META,
            description="Event timestamp — retained as-is",
        ),
        FieldClassification(
            field_name="event_type",
            data_class=DataClass.AUDIT_META,
            description="Event type classification — retained as-is",
        ),
        FieldClassification(
            field_name="severity",
            data_class=DataClass.AUDIT_META,
            description="Severity level — retained as-is",
        ),
        FieldClassification(
            field_name="framework",
            data_class=DataClass.AUDIT_META,
            description="Compliance framework name — retained as-is",
        ),
        FieldClassification(
            field_name="jurisdiction",
            data_class=DataClass.AUDIT_META,
            description="Jurisdiction identifier — retained as-is",
        ),
        FieldClassification(
            field_name="resolution_type",
            data_class=DataClass.AUDIT_META,
            description="Resolution type enum — retained as-is",
        ),
        FieldClassification(
            field_name="enforcement_state",
            data_class=DataClass.AUDIT_META,
            description="Enforcement state — retained as-is",
        ),
        FieldClassification(
            field_name="decision_id",
            data_class=DataClass.AUDIT_META,
            description="Enforcement decision identifier — retained as-is",
        ),
        FieldClassification(
            field_name="exception_id",
            data_class=DataClass.AUDIT_META,
            description="Exception authorization identifier — retained as-is",
        ),
        FieldClassification(
            field_name="justification_type",
            data_class=DataClass.AUDIT_META,
            description="Justification type — retained as-is",
        ),
        FieldClassification(
            field_name="target_condition_id",
            data_class=DataClass.AUDIT_META,
            description="Target condition identifier — retained as-is",
        ),
        FieldClassification(
            field_name="migration_wq_id",
            data_class=DataClass.AUDIT_META,
            description="Migration work item identifier — retained as-is",
        ),
        FieldClassification(
            field_name="incident_id",
            data_class=DataClass.AUDIT_META,
            description="Incident identifier — retained as-is",
        ),
        FieldClassification(
            field_name="operational_impact",
            data_class=DataClass.AUDIT_META,
            description="Operational impact description — retained as-is",
        ),
        FieldClassification(
            field_name="authority_basis",
            data_class=DataClass.AUDIT_META,
            description="Authority basis string — retained as-is",
        ),
        FieldClassification(
            field_name="scope",
            data_class=DataClass.AUDIT_META,
            description="Exception scope description — retained as-is",
        ),
        FieldClassification(
            field_name="re_evaluation_trigger",
            data_class=DataClass.AUDIT_META,
            description="Re-evaluation trigger — retained as-is",
        ),
        FieldClassification(
            field_name="consequence_owner",
            data_class=DataClass.AUDIT_META,
            description="Consequence owner role — retained as-is",
        ),
        FieldClassification(
            field_name="accountable_role",
            data_class=DataClass.AUDIT_META,
            description="Accountable role — retained as-is",
        ),
        FieldClassification(
            field_name="ownership_basis",
            data_class=DataClass.AUDIT_META,
            description="Ownership basis string — retained as-is",
        ),
        FieldClassification(
            field_name="expires_at",
            data_class=DataClass.AUDIT_META,
            description="Expiry timestamp — retained as-is",
        ),
        FieldClassification(
            field_name="granted_at",
            data_class=DataClass.AUDIT_META,
            description="Grant timestamp — retained as-is",
        ),
        FieldClassification(
            field_name="temporal_context",
            data_class=DataClass.AUDIT_META,
            description="Temporal context — retained as-is",
        ),
        FieldClassification(
            field_name="expected_resolution_time",
            data_class=DataClass.AUDIT_META,
            description="Expected resolution time — retained as-is",
        ),
        FieldClassification(
            field_name="window_start",
            data_class=DataClass.AUDIT_META,
            description="Migration window start — retained as-is",
        ),
        FieldClassification(
            field_name="window_end",
            data_class=DataClass.AUDIT_META,
            description="Migration window end — retained as-is",
        ),
        FieldClassification(
            field_name="condition_id",
            data_class=DataClass.AUDIT_META,
            description="Condition identifier — retained as-is",
        ),
        FieldClassification(
            field_name="condition_type",
            data_class=DataClass.AUDIT_META,
            description="Condition type — retained as-is",
        ),
        FieldClassification(
            field_name="condition_value",
            data_class=DataClass.AUDIT_META,
            description="Condition value — retained as-is",
        ),
        # SoD violation fields
        FieldClassification(
            field_name="conflict_type",
            data_class=DataClass.AUDIT_META,
            description="SoD conflict type — retained as-is",
        ),
        FieldClassification(
            field_name="conflicting_roles",
            data_class=DataClass.AUDIT_META,
            description="List of conflicting roles — retained as-is",
        ),
        # Incident log fields
        FieldClassification(
            field_name="incident_id",
            data_class=DataClass.AUDIT_META,
            description="Incident identifier — retained as-is",
        ),
        FieldClassification(
            field_name="incident_type",
            data_class=DataClass.AUDIT_META,
            description="Incident type — retained as-is",
        ),
        FieldClassification(
            field_name="status",
            data_class=DataClass.AUDIT_META,
            description="Incident status — retained as-is",
        ),
        FieldClassification(
            field_name="affected_frameworks",
            data_class=DataClass.AUDIT_META,
            description="List of affected frameworks — retained as-is",
        ),
        # Cross-framework violation fields
        FieldClassification(
            field_name="frameworks_involved",
            data_class=DataClass.AUDIT_META,
            description="List of frameworks involved — retained as-is",
        ),
        FieldClassification(
            field_name="conflict_description",
            data_class=DataClass.AUDIT_META,
            description="Cross-framework conflict description — retained as-is",
        ),
    )

    # Build index at module load time
    _INDEX: Dict[str, FieldClassification] = {
        entry.field_name: entry for entry in _CLASSIFICATIONS
    }

    @classmethod
    def get_classification(cls, field_name: str) -> FieldClassification:
        """
        Return the FieldClassification for the given field_name.

        Parameters
        ----------
        field_name:
            The payload field name to classify.

        Returns
        -------
        FieldClassification
            The classification entry for this field.

        Raises
        ------
        UnclassifiedPayloadFieldError
            If field_name is not present in the registry.
        """
        try:
            return cls._INDEX[field_name]
        except KeyError:
            raise UnclassifiedPayloadFieldError(
                f"Field '{field_name}' has no classification in "
                f"DataClassificationRegistry. "
                f"All payload fields must be classified before emission. "
                f"Add a FieldClassification entry to data_classification_registry.py "
                f"to resolve. "
                f"Known fields: {sorted(cls._INDEX.keys())}"
            ) from None

    @classmethod
    def get_all_classifications(cls) -> tuple[FieldClassification, ...]:
        """Return all registered field classifications."""
        return cls._CLASSIFICATIONS

    @classmethod
    def get_fields_by_class(cls, data_class: DataClass) -> tuple[str, ...]:
        """Return all field names classified under the given DataClass."""
        return tuple(
            entry.field_name for entry in cls._CLASSIFICATIONS
            if entry.data_class == data_class
        )

    @classmethod
    def is_classified(cls, field_name: str) -> bool:
        """Return True if field_name has a classification, False otherwise."""
        return field_name in cls._INDEX
