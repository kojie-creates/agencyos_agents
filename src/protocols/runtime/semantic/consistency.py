"""Cross-field consistency checks for L2 Semantic Binding Gate.

Part of WQ-UNI-3063. Validates intra-domain consistency,
cross-domain dependency coherence, and temporal sequence logic.
"""

from __future__ import annotations

from typing import Any

from src.protocols.runtime.semantic.types import SemanticType, SemanticTypeRegistry
from src.protocols.runtime.semantic.semantic_register import SemanticRegister


class CrossFieldConsistencyChecker:
    """Cross-field consistency verification.

    Checks:
    - CF-001: intra-domain consistency (fields in same domain don't contradict)
    - CF-002: cross-domain dependency (Domain A constraint implies Domain B consistency)
    - CF-003: temporal sequence logic (time-series fields make logical sense)
    """

    def check_intra_domain(
        self,
        payload: dict[str, Any],
        registry: SemanticTypeRegistry,
        domain_fields: dict[str, tuple[str, ...]] | None = None,
    ) -> tuple[bool, list[str]]:
        """CF-001: Check fields within same domain for contradictions.

        Returns (passed, issues).
        """
        issues: list[str] = []
        if not domain_fields:
            return True, issues

        for domain, fields in domain_fields.items():
            present = {f: payload[f] for f in fields if f in payload}
            if len(present) < 2:
                continue

            # Check governance lifecycle ordering
            if domain == "governance":
                order = ("draft", "in_progress", "validated", "submitted", "evaluated")
                seen = {}
                for field, val in present.items():
                    if isinstance(val, str) and val in order:
                        seen[field] = order.index(val)
                if len(seen) >= 2:
                    # Field values should not violate lifecycle order
                    sorted_vals = sorted(seen.values())
                    if sorted_vals != list(seen.values()):
                        issues.append(
                            f"Governance lifecycle order violation in domain "
                            f"'{domain}': {seen}"
                        )

            # Check risk_score range consistency
            if domain == "risk":
                scores = []
                for field, val in present.items():
                    if isinstance(val, (int, float)) and 0.0 <= val <= 1.0:
                        scores.append((field, val))
                if len(scores) >= 2:
                    # Flag if risk scores disagree significantly (>0.5 delta)
                    values = [s[1] for s in scores]
                    if max(values) - min(values) > 0.5:
                        issues.append(
                            f"Risk scores diverge significantly in domain "
                            f"'{domain}': {scores}"
                        )

        return len(issues) == 0, issues

    def check_cross_domain(
        self,
        payload: dict[str, Any],
        dependency_map: dict[str, list[str]] | None = None,
    ) -> tuple[bool, list[str]]:
        """CF-002: Check cross-domain dependency consistency.

        If Domain A's field value implies a constraint on Domain B's
        field, verify consistency.

        dependency_map: field -> [dependent fields that must be consistent]
        """
        issues: list[str] = []
        if not dependency_map:
            return True, issues

        for source_field, dependent_fields in dependency_map.items():
            if source_field not in payload:
                continue
            source_val = payload[source_field]

            for dep_field in dependent_fields:
                if dep_field not in payload:
                    continue
                dep_val = payload[dep_field]

                # source_field=some_value should not contradict dep_field
                if isinstance(source_val, str) and isinstance(dep_val, str):
                    if source_val == "blocked" and dep_val in ("approved", "cleared"):
                        issues.append(
                            f"Cross-domain conflict: {source_field}='{source_val}' "
                            f"but {dep_field}='{dep_val}'"
                        )

        return len(issues) == 0, issues

    def check_temporal_sequence(
        self,
        payload: dict[str, Any],
        temporal_fields: dict[str, tuple[str, ...]] | None = None,
    ) -> tuple[bool, list[str]]:
        """CF-003: Validate temporal sequence logic.

        temporal_fields: sequence_name -> ordered field tuple
        """
        issues: list[str] = []
        if not temporal_fields:
            return True, issues

        for seq_name, fields in temporal_fields.items():
            present = [(f, payload[f]) for f in fields if f in payload]
            if len(present) < 2:
                continue

            # Check timestamps are in order
            timestamps = []
            for field, val in present:
                if isinstance(val, str):
                    timestamps.append((field, val))

            for i in range(1, len(timestamps)):
                prev_field, prev_ts = timestamps[i - 1]
                curr_field, curr_ts = timestamps[i]
                if curr_ts < prev_ts:
                    issues.append(
                        f"Temporal order violation in '{seq_name}': "
                        f"{prev_field} ({prev_ts}) after {curr_field} ({curr_ts})"
                    )

        return len(issues) == 0, issues

    def check_all(
        self,
        payload: dict[str, Any],
        registry: SemanticTypeRegistry,
        domain_fields: dict[str, tuple[str, ...]] | None = None,
        dependency_map: dict[str, list[str]] | None = None,
        temporal_fields: dict[str, tuple[str, ...]] | None = None,
    ) -> tuple[bool, list[str]]:
        """Run all cross-field consistency checks.

        Returns (all_passed, all_issues).
        """
        all_issues: list[str] = []

        _, cf1_issues = self.check_intra_domain(payload, registry, domain_fields)
        all_issues.extend(cf1_issues)

        _, cf2_issues = self.check_cross_domain(payload, dependency_map)
        all_issues.extend(cf2_issues)

        _, cf3_issues = self.check_temporal_sequence(payload, temporal_fields)
        all_issues.extend(cf3_issues)

        return len(all_issues) == 0, all_issues
