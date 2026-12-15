"""
Redaction Layer — WQ-UNI-194
=============================
Governed artifact — do not modify without architectural review.

Implements deterministic hashing and field dropping for data classification.

Handling rules:
  - PII_DIRECT: hash with sha256(salt + value)
  - PHI: drop (remove from payload)
  - SECRET: drop (remove from payload)
  - RAW_INPUT: hash with sha256(salt + value)
  - RAW_OUTPUT: hash with sha256(salt + value)
  - AUDIT_META: retain as-is

Architecture:
  - RedactedField dataclass — result of redaction operation
  - RedactionResult dataclass — full payload redaction result
  - RedactionLayer — stateless redaction functions

Deterministic hashing:
  - Same input + same salt → same hash output
  - Salt is configurable via environment variable INVARIANT_HASH_SALT
  - Default salt if not set: "invariant-default-salt" (NOT for production)
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from src.protocols.runtime.compliance.invariant.data_classification_registry import (
    DataClass,
    FieldClassification,
    HandlingRule,
    UnclassifiedPayloadFieldError,
    get_handling_rule,
    DataClassificationRegistry,
)


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RedactedField:
    """
    Result of redacting a single field.

    Attributes:
        field_name: Original field name
        original_class: DataClass of the field
        handling_rule: Rule applied (HASH, DROP, RETAIN)
        redacted_value: The redacted value (None if DROP)
        was_dropped: True if field was dropped (PHI/SECRET)
        was_hashed: True if field was hashed (PII_DIRECT/RAW_INPUT/RAW_OUTPUT)
    """
    field_name: str
    original_class: DataClass
    handling_rule: HandlingRule
    redacted_value: Optional[str]
    was_dropped: bool
    was_hashed: bool


@dataclass(frozen=True)
class RedactionResult:
    """
    Result of redacting an entire payload.

    Attributes:
        redacted_payload: Dict with redacted/retained fields (dropped fields excluded)
        redacted_fields: Tuple of RedactedField for each processed field
        dropped_count: Number of fields that were dropped
        hashed_count: Number of fields that were hashed
        retained_count: Number of fields retained as-is
        correlation_hash: Deterministic hash of the original payload for correlation
    """
    redacted_payload: Dict[str, Any]
    redacted_fields: Tuple[RedactedField, ...]
    dropped_count: int
    hashed_count: int
    retained_count: int
    correlation_hash: str


# ---------------------------------------------------------------------------
# Salt configuration
# ---------------------------------------------------------------------------

def _get_hash_salt() -> str:
    """
    Get the hash salt from environment or return default.

    Environment variable: INVARIANT_HASH_SALT

    WARNING: Default salt is NOT for production use.
    Set INVARIANT_HASH_SALT to a cryptographically secure value in production.
    """
    salt = os.environ.get("INVARIANT_HASH_SALT")
    if salt is None:
        # Default salt — NOT for production
        return "invariant-default-salt"
    return salt


# ---------------------------------------------------------------------------
# Hashing functions
# ---------------------------------------------------------------------------

def _sha256_hash(value: str, salt: str) -> str:
    """
    Compute sha256(salt + value).

    Parameters
    ----------
    value:
        The string value to hash.
    salt:
        The salt to prepend.

    Returns
    -------
    str
        Hexadecimal hash string (64 characters).
    """
    combined = f"{salt}{value}"
    return hashlib.sha256(combined.encode("utf-8")).hexdigest()


def _compute_correlation_hash(payload: Dict[str, Any], salt: str) -> str:
    """
    Compute a deterministic correlation hash for the entire payload.

    The hash is computed over sorted (key, value) pairs to ensure
    deterministic output regardless of dict ordering.

    Parameters
    ----------
    payload:
        The original payload dict.
    salt:
        The salt to prepend.

    Returns
    -------
    str
        Hexadecimal correlation hash.
    """
    # Sort keys for determinism
    sorted_items = sorted(payload.items())
    # Serialize as canonical string
    canonical = "|".join(f"{k}={v}" for k, v in sorted_items if v is not None)
    return _sha256_hash(canonical, salt)


def _hash_value(value: Any, salt: str) -> str:
    """
    Hash a value, handling various input types.

    - str: hash directly
    - list: hash each element, return as list
    - None: return "[null]"
    - other: convert to string, then hash
    """
    if value is None:
        return _sha256_hash("[null]", salt)
    if isinstance(value, str):
        return _sha256_hash(value, salt)
    if isinstance(value, list):
        return "[" + ",".join(_hash_value(v, salt) for v in value) + "]"
    return _sha256_hash(str(value), salt)


# ---------------------------------------------------------------------------
# RedactionLayer
# ---------------------------------------------------------------------------

class RedactionLayer:
    """
    Stateless redaction layer for classified payloads.

    All methods are static — no instance state is maintained.

    Usage:
        result = RedactionLayer.redact_payload(payload_dict)

    Fail-closed: raises UnclassifiedPayloadFieldError if any field
    is not classified in DataClassificationRegistry.
    """

    @staticmethod
    def redact_single_field(
        field_name: str,
        value: Any,
        salt: Optional[str] = None,
    ) -> RedactedField:
        """
        Redact a single field based on its classification.

        Parameters
        ----------
        field_name:
            The field name to classify and redact.
        value:
            The field value to redact.
        salt:
            Optional salt for hashing. Uses env/default if not provided.

        Returns
        -------
        RedactedField
            The redaction result for this field.

        Raises
        ------
        UnclassifiedPayloadFieldError
            If field_name is not in the classification registry.
        """
        if salt is None:
            salt = _get_hash_salt()

        # Get classification (fail-closed)
        classification = DataClassificationRegistry.get_classification(field_name)
        handling_rule = get_handling_rule(classification.data_class)

        # Apply handling rule
        if handling_rule == HandlingRule.DROP:
            return RedactedField(
                field_name=field_name,
                original_class=classification.data_class,
                handling_rule=HandlingRule.DROP,
                redacted_value=None,
                was_dropped=True,
                was_hashed=False,
            )
        elif handling_rule == HandlingRule.HASH:
            # Convert value to string for hashing
            if value is None:
                hashed = _sha256_hash("[null]", salt)
            elif isinstance(value, str):
                hashed = _sha256_hash(value, salt)
            elif isinstance(value, list):
                # Hash each element in list
                hashed = "[" + ",".join(
                    _sha256_hash(str(v) if v is not None else "[null]", salt)
                    for v in value
                ) + "]"
            else:
                hashed = _sha256_hash(str(value), salt)

            return RedactedField(
                field_name=field_name,
                original_class=classification.data_class,
                handling_rule=HandlingRule.HASH,
                redacted_value=hashed,
                was_dropped=False,
                was_hashed=True,
            )
        elif handling_rule == HandlingRule.RETAIN:
            return RedactedField(
                field_name=field_name,
                original_class=classification.data_class,
                handling_rule=HandlingRule.RETAIN,
                redacted_value=value if isinstance(value, str) else str(value) if value is not None else None,
                was_dropped=False,
                was_hashed=False,
            )
        else:
            raise ValueError(f"Unknown handling rule: {handling_rule}")

    @staticmethod
    def redact_payload(
        payload: Dict[str, Any],
        salt: Optional[str] = None,
        *,
        skip_unclassified: bool = False,
    ) -> RedactionResult:
        """
        Redact an entire payload dict.

        Parameters
        ----------
        payload:
            The payload dict to redact.
        salt:
            Optional salt for hashing. Uses env/default if not provided.
        skip_unclassified:
            If True, skip unclassified fields instead of raising.
            Default is False (fail-closed).

        Returns
        -------
        RedactionResult
            The full redaction result with redacted payload and metadata.

        Raises
        ------
        UnclassifiedPayloadFieldError
            If any field is not classified and skip_unclassified=False.
        """
        if salt is None:
            salt = _get_hash_salt()

        redacted_payload: Dict[str, Any] = {}
        redacted_fields: List[RedactedField] = []
        dropped_count = 0
        hashed_count = 0
        retained_count = 0

        for field_name, value in payload.items():
            try:
                result = RedactionLayer.redact_single_field(field_name, value, salt)
            except UnclassifiedPayloadFieldError:
                if skip_unclassified:
                    # Skip this field entirely
                    continue
                raise

            redacted_fields.append(result)

            if result.was_dropped:
                dropped_count += 1
                # Do not add to redacted_payload
            elif result.was_hashed:
                hashed_count += 1
                redacted_payload[field_name] = result.redacted_value
            else:
                retained_count += 1
                redacted_payload[field_name] = result.redacted_value

        # Compute correlation hash over original payload
        correlation_hash = _compute_correlation_hash(payload, salt)

        return RedactionResult(
            redacted_payload=redacted_payload,
            redacted_fields=tuple(redacted_fields),
            dropped_count=dropped_count,
            hashed_count=hashed_count,
            retained_count=retained_count,
            correlation_hash=correlation_hash,
        )

    @staticmethod
    def classify_and_redact(
        payload: Dict[str, Any],
        salt: Optional[str] = None,
    ) -> Tuple[Dict[str, Any], str]:
        """
        Convenience method: redact payload and return (redacted_payload, correlation_hash).

        Parameters
        ----------
        payload:
            The payload dict to redact.
        salt:
            Optional salt for hashing. Uses env/default if not provided.

        Returns
        -------
        Tuple[Dict[str, Any], str]
            The redacted payload and correlation hash.
        """
        result = RedactionLayer.redact_payload(payload, salt)
        return result.redacted_payload, result.correlation_hash

    @staticmethod
    def is_field_dropped(field_name: str) -> bool:
        """
        Return True if the field would be dropped (PHI/SECRET).

        Parameters
        ----------
        field_name:
            The field name to check.

        Returns
        -------
        bool
            True if field is classified as PHI or SECRET.

        Raises
        ------
        UnclassifiedPayloadFieldError
            If field_name is not in the classification registry.
        """
        classification = DataClassificationRegistry.get_classification(field_name)
        rule = get_handling_rule(classification.data_class)
        return rule == HandlingRule.DROP

    @staticmethod
    def is_field_hashed(field_name: str) -> bool:
        """
        Return True if the field would be hashed (PII_DIRECT/RAW_INPUT/RAW_OUTPUT).

        Parameters
        ----------
        field_name:
            The field name to check.

        Returns
        -------
        bool
            True if field is classified for hashing.

        Raises
        ------
        UnclassifiedPayloadFieldError
            If field_name is not in the classification registry.
        """
        classification = DataClassificationRegistry.get_classification(field_name)
        rule = get_handling_rule(classification.data_class)
        return rule == HandlingRule.HASH

    @staticmethod
    def get_field_class(field_name: str) -> DataClass:
        """
        Return the DataClass for a field.

        Parameters
        ----------
        field_name:
            The field name to classify.

        Returns
        -------
        DataClass
            The data class for this field.

        Raises
        ------
        UnclassifiedPayloadFieldError
            If field_name is not in the classification registry.
        """
        classification = DataClassificationRegistry.get_classification(field_name)
        return classification.data_class
