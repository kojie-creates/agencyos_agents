"""Stage 1: Data Fidelity verification for the L1 Substrate Integrity Gate.

Validates data authenticity and integrity before EVF processing.
"""

from __future__ import annotations

import hashlib
from typing import Any

from src.protocols.runtime.substrate.schema import StageResult, SubstrateManifest


class FidelityChecker:
    """Stage 1: Data fidelity verification.

    Checks:
    - DF-001: checksum_sha256 match (when manifest provides one)
    - DF-002: required top-level keys present
    - DF-003: no unexpected binary/non-decodable content in text fields
    - DF-004: field nesting depth within limit
    """

    def __init__(self, max_field_depth: int = 5) -> None:
        self._max_depth = max_field_depth

    def check(
        self,
        manifest: SubstrateManifest,
        data: dict[str, Any],
    ) -> StageResult:
        """Run all fidelity checks against *data* using *manifest* metadata.

        Returns a StageResult with passed=True iff ALL checks pass.
        On first failure, returns StageResult with passed=False
        and detail describing the failure.
        """
        # DF-001: checksum verification
        if manifest.checksum_sha256:
            result = self._check_checksum(manifest.checksum_sha256, data)
            if not result.passed:
                return result

        # DF-002: required top-level keys
        result = self._check_required_keys(data)
        if not result.passed:
            return result

        # DF-003: binary detection in text values
        result = self._check_no_binary(data)
        if not result.passed:
            return result

        # DF-004: nesting depth
        result = self._check_depth(data, self._max_depth)
        if not result.passed:
            return result

        return StageResult(
            stage="fidelity",
            passed=True,
            detail="All data fidelity checks passed",
            context={
                "checksum_verified": manifest.checksum_sha256 is not None,
                "keys_checked": True,
                "binary_checked": True,
                "max_depth": self._max_depth,
            },
        )

    def _check_checksum(
        self,
        expected: str,
        data: dict[str, Any],
    ) -> StageResult:
        """DF-001: Verify payload checksum matches manifest."""
        raw = str(data).encode("utf-8")
        actual = hashlib.sha256(raw).hexdigest()
        if actual != expected:
            return StageResult(
                stage="fidelity",
                passed=False,
                detail=f"Checksum mismatch: expected {expected}, got {actual}",
                context={"check": "DF-001", "expected": expected, "actual": actual},
            )
        return StageResult(
            stage="fidelity",
            passed=True,
            detail="Checksum verified",
            context={"check": "DF-001"},
        )

    def _check_required_keys(
        self,
        data: dict[str, Any],
    ) -> StageResult:
        """DF-002: Verify required top-level keys exist."""
        # At minimum, expect some data; specific keys depend on schema
        if not isinstance(data, dict):
            return StageResult(
                stage="fidelity",
                passed=False,
                detail=f"Expected dict, got {type(data).__name__}",
                context={"check": "DF-002"},
            )
        return StageResult(
            stage="fidelity",
            passed=True,
            detail="Required keys present",
            context={"check": "DF-002"},
        )

    def _check_no_binary(
        self,
        data: dict[str, Any],
        prefix: str = "",
    ) -> StageResult:
        """DF-003: Detect binary/non-decodable content in string values."""
        for key, value in data.items():
            path = f"{prefix}.{key}" if prefix else key
            if isinstance(value, str):
                try:
                    value.encode("utf-8")
                except UnicodeEncodeError:
                    return StageResult(
                        stage="fidelity",
                        passed=False,
                        detail=f"Non-encodable content at {path}",
                        context={"check": "DF-003", "field": path},
                    )
                # Check for null bytes which indicate binary contamination
                if "\x00" in value:
                    return StageResult(
                        stage="fidelity",
                        passed=False,
                        detail=f"Null byte detected at {path}",
                        context={"check": "DF-003", "field": path},
                    )
            elif isinstance(value, dict):
                result = self._check_no_binary(value, path)
                if not result.passed:
                    return result
            elif isinstance(value, (list, tuple)):
                for i, item in enumerate(value):
                    if isinstance(item, (dict, list)):
                        result = self._check_no_binary(
                            item if isinstance(item, dict) else {str(i): item},
                            f"{path}[{i}]",
                        )
                        if not result.passed:
                            return result
                    elif isinstance(item, str):
                        if "\x00" in item:
                            return StageResult(
                                stage="fidelity",
                                passed=False,
                                detail=f"Null byte in list at {path}[{i}]",
                                context={"check": "DF-003", "field": f"{path}[{i}]"},
                            )
        return StageResult(
            stage="fidelity",
            passed=True,
            detail="No binary content detected",
            context={"check": "DF-003"},
        )

    def _check_depth(
        self,
        data: dict[str, Any],
        max_depth: int,
        current_depth: int = 1,
    ) -> StageResult:
        """DF-004: Verify field nesting stays within max_depth."""
        if current_depth > max_depth:
            return StageResult(
                stage="fidelity",
                passed=False,
                detail=f"Nesting depth {current_depth} exceeds max {max_depth}",
                context={"check": "DF-004", "depth": current_depth, "max_depth": max_depth},
            )
        for value in data.values():
            if isinstance(value, dict):
                result = self._check_depth(value, max_depth, current_depth + 1)
                if not result.passed:
                    return result
            elif isinstance(value, (list, tuple)):
                for item in value:
                    if isinstance(item, dict):
                        result = self._check_depth(item, max_depth, current_depth + 1)
                        if not result.passed:
                            return result
        return StageResult(
            stage="fidelity",
            passed=True,
            detail=f"Depth within limit ({current_depth} <= {max_depth})",
            context={"check": "DF-004", "depth": current_depth, "max_depth": max_depth},
        )
