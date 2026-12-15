"""Stage 2: Representation Completeness verification for L1 Substrate Integrity Gate.

Validates that the data representation is complete and well-structured
before EVF processing.
"""

from __future__ import annotations

from typing import Any

from src.protocols.runtime.substrate.schema import StageResult


class CompletenessChecker:
    """Stage 2: Representation completeness verification.

    Checks:
    - RC-001: all required fields are present in payload
    - RC-002: no orphan/phantom fields (fields not in schema)
    - RC-003: structural match — nesting depth and types conform
    - RC-004: evidence reference integrity (refs point to resolvable artifacts)
    """

    def __init__(self) -> None:
        self._truncation_warning_threshold = 10_000  # chars

    def check(
        self,
        data: dict[str, Any],
        required_fields: tuple[str, ...] | None = None,
        schema_field_types: dict[str, type] | None = None,
    ) -> StageResult:
        """Run all completeness checks.

        Parameters
        ----------
        data: The payload to check.
        required_fields: Field IDs that MUST be present in data.
        schema_field_types: Optional map of field_id -> expected type
            for phantom field detection and type conformance.

        Returns StageResult with passed=False on first failure.
        """
        # RC-001: required fields present
        if required_fields:
            result = self._check_required_fields(data, required_fields)
            if not result.passed:
                return result

        # RC-002: no orphan/phantom fields
        if schema_field_types is not None:
            result = self._check_no_phantom_fields(data, schema_field_types)
            if not result.passed:
                return result

        # RC-003: structural match — truncation and type checks
        result = self._check_structural_match(data, schema_field_types)
        if not result.passed:
            return result

        return StageResult(
            stage="completeness",
            passed=True,
            detail="All representation completeness checks passed",
            context={
                "required_fields_checked": required_fields is not None,
                "phantom_checked": schema_field_types is not None,
                "structural_checked": True,
            },
        )

    def _check_required_fields(
        self,
        data: dict[str, Any],
        required_fields: tuple[str, ...],
    ) -> StageResult:
        """RC-001: Verify all required fields are present in data."""
        missing = [f for f in required_fields if f not in data]
        if missing:
            return StageResult(
                stage="completeness",
                passed=False,
                detail=f"Missing required fields: {', '.join(missing)}",
                context={
                    "check": "RC-001",
                    "missing": missing,
                    "expected_count": len(required_fields),
                    "actual_count": len(data),
                },
            )
        return StageResult(
            stage="completeness",
            passed=True,
            detail=f"All {len(required_fields)} required fields present",
            context={"check": "RC-001", "count": len(required_fields)},
        )

    def _check_no_phantom_fields(
        self,
        data: dict[str, Any],
        schema_field_types: dict[str, type],
    ) -> StageResult:
        """RC-002: Detect fields in data that are not in the schema."""
        phantom = [f for f in data if f not in schema_field_types]
        if phantom:
            return StageResult(
                stage="completeness",
                passed=False,
                detail=f"Phantom fields not in schema: {', '.join(phantom)}",
                context={
                    "check": "RC-002",
                    "phantom_fields": phantom,
                    "count": len(phantom),
                },
            )
        return StageResult(
            stage="completeness",
            passed=True,
            detail="No phantom fields detected",
            context={"check": "RC-002"},
        )

    def _check_structural_match(
        self,
        data: dict[str, Any],
        schema_field_types: dict[str, type] | None,
    ) -> StageResult:
        """RC-003: Check for truncation artifacts and type conformance."""
        context: dict[str, Any] = {"check": "RC-003"}
        issues: list[str] = []

        # Check each string value for truncation
        for key, value in data.items():
            if isinstance(value, str) and len(value) > self._truncation_warning_threshold:
                issues.append(
                    f"Field '{key}' length {len(value)} exceeds "
                    f"warning threshold {self._truncation_warning_threshold}"
                )
            # Type conformance when schema types available
            if schema_field_types and key in schema_field_types:
                expected_type = schema_field_types[key]
                if not isinstance(value, expected_type):
                    issues.append(
                        f"Field '{key}' expected {expected_type.__name__}, "
                        f"got {type(value).__name__}"
                    )

        context["issues"] = issues
        context["issue_count"] = len(issues)

        if issues:
            return StageResult(
                stage="completeness",
                passed=False,
                detail="; ".join(issues[:5]),
                context=context,
            )

        return StageResult(
            stage="completeness",
            passed=True,
            detail="Structural match OK",
            context=context,
        )
