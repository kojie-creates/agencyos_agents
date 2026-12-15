"""
Stateless consistency comparator — WQ-261.

Accepts (run_id, input_hash, output_hash) tuples for a step_id.
Returns a ComparisonResult dataclass.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ComparisonResult:
    is_consistent: bool
    observed_output_hashes: list[str]


class ConsistencyComparator:
    """
    Stateless comparator for determinism validation.

    Given a list of (run_id, input_hash, output_hash) tuples for a step_id,
    determines whether all runs with the same input_hash produced the same output_hash.
    """

    def compare(
        self,
        step_id: str,
        runs: list[tuple[str, str, str]],
    ) -> ComparisonResult:
        """
        Compare runs for a given step_id.

        Args:
            step_id: Identifier for the step being compared (unused in logic, present for traceability).
            runs: List of (run_id, input_hash, output_hash) tuples.

        Returns:
            ComparisonResult with is_consistent=True if all observed output hashes
            are identical, False if any divergence exists.
            observed_output_hashes contains the unique output hashes seen.
        """
        if not runs:
            return ComparisonResult(is_consistent=True, observed_output_hashes=[])

        output_hashes = [output_hash for _, _, output_hash in runs]
        unique_hashes = list(dict.fromkeys(output_hashes))  # preserve insertion order, deduplicate
        is_consistent = len(unique_hashes) == 1

        return ComparisonResult(
            is_consistent=is_consistent,
            observed_output_hashes=unique_hashes,
        )
