"""
Shared evidence envelope validator — WQ-UNI-3320.

Validates a ``SharedEvidenceEnvelope`` against the cross-layer evidence schema.
Returns a list of error messages. Empty list = valid.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from src.protocols.runtime.evidence.shared_envelope import (
    SHARED_FIELD_NAMES,
    EvidenceOrigin,
    EvidenceType,
    ReferenceTimeSource,
    SyncStatus,
)

_RFC3339_NS_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}"
    r"(\.\d{1,9})?"
    r"(Z|[+-]\d{2}:\d{2})$"
)

_SHA256_RE = re.compile(r"^[a-f0-9]{64}$", re.ASCII)

_LAYER_ID_RE = re.compile(
    r"^(local|lan|enterprise):[a-zA-Z0-9_.-]+$"
)

_SEQUENCE_NUMBER_MIN = 0


@dataclass(frozen=True)
class EnvelopeValidationResult:
    """Result of validating a single evidence envelope."""

    valid: bool
    errors: tuple[str, ...]

    def __bool__(self) -> bool:
        return self.valid

    @classmethod
    def ok(cls) -> EnvelopeValidationResult:
        return cls(valid=True, errors=())

    @classmethod
    def from_errors(cls, errors: list[str]) -> EnvelopeValidationResult:
        return cls(valid=len(errors) == 0, errors=tuple(errors))


def _check_uuid(value: object, path: str, errors: list[str]) -> None:
    """Append error if *value* is not a valid UUID4 string."""
    if not isinstance(value, str):
        errors.append(f"{path}: must be a string, got {type(value).__name__}")
        return
    try:
        parsed = uuid.UUID(value)
        if parsed.version != 4:
            errors.append(f"{path}: not a UUID4 (version {parsed.version})")
    except ValueError:
        errors.append(f"{path}: malformed UUID: {value!r}")


def _check_nonempty_string(
    value: object, path: str, errors: list[str],
) -> None:
    """Append error if *value* is not a non-empty string."""
    if not isinstance(value, str):
        errors.append(f"{path}: must be a string, got {type(value).__name__}")
    elif len(value) == 0:
        errors.append(f"{path}: must not be empty")


def _check_enum(
    value: object, enum_cls: type, path: str, errors: list[str],
) -> None:
    """Append error if *value* is not a valid member of *enum_cls*."""
    if not isinstance(value, str):
        errors.append(f"{path}: must be a string, got {type(value).__name__}")
        return
    if value not in enum_cls._value2member_map_:
        valid = ", ".join(sorted(e.value for e in enum_cls))
        errors.append(f"{path}: invalid value {value!r}; expected one of: {valid}")


def _check_rfc3339ns(value: object, path: str, errors: list[str]) -> None:
    """Append error if *value* is not a valid RFC 3339 nanosecond timestamp."""
    if not isinstance(value, str):
        errors.append(f"{path}: must be a string, got {type(value).__name__}")
        return
    if not _RFC3339_NS_RE.match(value):
        errors.append(
            f"{path}: not a valid RFC 3339 timestamp: {value!r}"
        )
        return
    # Verify datetime actually parses (catches Feb 30, etc.)
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        errors.append(
            f"{path}: unparseable datetime: {value!r}"
        )


def _check_uint64(value: object, path: str, errors: list[str]) -> None:
    """Append error if *value* is not a non-negative int (uint64 range)."""
    if not isinstance(value, int) or isinstance(value, bool):
        errors.append(f"{path}: must be an integer, got {type(value).__name__}")
    elif value < _SEQUENCE_NUMBER_MIN:
        errors.append(f"{path}: must be >= 0, got {value}")
    elif value > 2**64 - 1:
        errors.append(f"{path}: exceeds uint64 max, got {value}")


def _check_optional_int(value: object, path: str, errors: list[str]) -> None:
    """Append error if *value* is not None or an int."""
    if value is not None and (not isinstance(value, int) or isinstance(value, bool)):
        errors.append(f"{path}: must be an integer or null, got {type(value).__name__}")


def _check_optional_bool(value: object, path: str, errors: list[str]) -> None:
    """Append error if *value* is not None or a bool."""
    if value is not None and not isinstance(value, bool):
        errors.append(f"{path}: must be a boolean or null, got {type(value).__name__}")


def _check_string_list(value: object, path: str, errors: list[str]) -> None:
    """Append error if *value* is not None or a list of strings."""
    if value is None:
        return
    if not isinstance(value, (list, tuple)):
        errors.append(f"{path}: must be a list, got {type(value).__name__}")
        return
    for i, item in enumerate(value):
        if not isinstance(item, str):
            errors.append(f"{path}[{i}]: must be a string, got {type(item).__name__}")


def _check_layer_id(value: object, path: str, errors: list[str]) -> None:
    """Append error if *value* does not match layer_id pattern."""
    if not isinstance(value, str):
        errors.append(f"{path}: must be a string, got {type(value).__name__}")
        return
    if not _LAYER_ID_RE.match(value):
        errors.append(
            f"{path}: invalid format {value!r}; "
            r"expected 'local:<id>' | 'lan:<id>' | 'enterprise:<id>'"
        )


def validate_envelope(
    envelope: dict[str, Any],
) -> EnvelopeValidationResult:
    """
    Validate a raw dict against the shared evidence envelope schema.

    Returns ``EnvelopeValidationResult`` with collected errors.
    Empty errors = valid.
    """
    errors: list[str] = []

    # -- Required identity fields --
    _check_uuid(envelope.get("evidence_id"), "evidence_id", errors)
    _check_uuid(envelope.get("receipt_id"), "receipt_id", errors)
    _check_layer_id(envelope.get("layer_id"), "layer_id", errors)

    # -- Optional identity --
    tenant_id = envelope.get("tenant_id")
    if tenant_id is not None:
        _check_nonempty_string(tenant_id, "tenant_id", errors)

    org_id = envelope.get("org_id")
    if org_id is not None:
        _check_nonempty_string(org_id, "org_id", errors)

    # -- Ordering --
    _check_uint64(envelope.get("sequence_number"), "sequence_number", errors)
    _check_rfc3339ns(envelope.get("timestamp"), "timestamp", errors)
    _check_optional_int(
        envelope.get("clock_skew_estimate_ms"), "clock_skew_estimate_ms", errors,
    )
    _check_enum(
        envelope.get("reference_time_source"),
        ReferenceTimeSource,
        "reference_time_source",
        errors,
    )

    # -- Provenance --
    _check_enum(
        envelope.get("evidence_origin"), EvidenceOrigin, "evidence_origin", errors,
    )
    _check_enum(
        envelope.get("evidence_type"), EvidenceType, "evidence_type", errors,
    )
    _check_nonempty_string(envelope.get("action_hash"), "action_hash", errors)

    policy_version = envelope.get("policy_version")
    if policy_version is not None:
        _check_nonempty_string(policy_version, "policy_version", errors)

    policy_hash = envelope.get("policy_hash")
    if policy_hash is not None:
        _check_nonempty_string(policy_hash, "policy_hash", errors)

    # -- Regulatory --
    _check_optional_bool(
        envelope.get("regulatory_attention"), "regulatory_attention", errors,
    )
    _check_string_list(envelope.get("regulatory_domains"), "regulatory_domains", errors)
    _check_string_list(envelope.get("data_class"), "data_class", errors)
    _check_string_list(envelope.get("jurisdiction"), "jurisdiction", errors)

    # -- Status --
    _check_enum(envelope.get("sync_status"), SyncStatus, "sync_status", errors)

    # -- Integrity --
    _check_nonempty_string(envelope.get("integrity_hash"), "integrity_hash", errors)
    # previous_evidence_hash may be empty (first in chain)
    prev_hash = envelope.get("previous_evidence_hash")
    if prev_hash is not None and not isinstance(prev_hash, str):
        errors.append(
            f"previous_evidence_hash: must be a string, got {type(prev_hash).__name__}"
        )

    signature = envelope.get("signature")
    if signature is not None:
        _check_nonempty_string(signature, "signature", errors)

    # -- layer_payload: must not override shared fields --
    layer_payload = envelope.get("layer_payload")
    if layer_payload is not None:
        if not isinstance(layer_payload, dict):
            errors.append(
                f"layer_payload: must be a dict or null, "
                f"got {type(layer_payload).__name__}"
            )
        else:
            overrides = [
                k for k in layer_payload
                if k in SHARED_FIELD_NAMES and k != "layer_payload"
            ]
            if overrides:
                errors.append(
                    f"layer_payload: overrides shared field(s): {', '.join(sorted(overrides))}"
                )

    return EnvelopeValidationResult.from_errors(errors)
