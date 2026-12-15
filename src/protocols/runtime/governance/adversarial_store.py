"""
WQ-UNI-078 — Adversarial Governance Testing Engine: Store

Append-only store for adversarial test records.

Design constraints:
  - Append-only: No modifications after recording
  - Complete: All adversarial tests must be recorded
  - Queryable: Support lookup by system_id, test_type, outcome, stress_level
  - Deterministic: Same queries always return same results
  - Thread-safe: Concurrent append operations are safe
"""

from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from .adversarial_schema import (
    AdversarialTestRecord,
    AdversarialCoverageReport,
    AdversarialTestType,
    StressLevel,
    TestOutcome,
    ADVERSARIAL_TEST_TYPES,
    STRESS_LEVELS,
)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_ADVERSARIAL_TESTS_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "adversarial_tests.jsonl"


# ---------------------------------------------------------------------------
# Adversarial Test Store
# ---------------------------------------------------------------------------

class AdversarialTestStore:
    """
    Append-only store for adversarial test records.

    Thread-safe: Uses a lock for append operations.
    Query operations read from in-memory index for performance.
    """

    def __init__(self, storage_path: Path = _ADVERSARIAL_TESTS_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._tests: List[AdversarialTestRecord] = []
        self._index_by_system: Dict[str, List[int]] = {}
        self._index_by_type: Dict[str, List[int]] = {}
        self._index_by_outcome: Dict[str, List[int]] = {}
        self._index_by_stress: Dict[str, List[int]] = {}
        self._index_by_trace: Dict[str, List[int]] = {}
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing test records from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    record = AdversarialTestRecord.from_dict(raw)
                    self._tests.append(record)
                    self._index_test(idx)
                except (json.JSONDecodeError, KeyError, ValueError):
                    continue  # skip malformed lines

    def _index_test(self, idx: int) -> None:
        """Index a test record by system_id, test_type, outcome, stress_level, and trace_id."""
        record = self._tests[idx]

        # Index by system
        if record.system_id not in self._index_by_system:
            self._index_by_system[record.system_id] = []
        self._index_by_system[record.system_id].append(idx)

        # Index by test type
        type_key = record.test_type.value
        if type_key not in self._index_by_type:
            self._index_by_type[type_key] = []
        self._index_by_type[type_key].append(idx)

        # Index by outcome
        outcome_key = record.outcome.value
        if outcome_key not in self._index_by_outcome:
            self._index_by_outcome[outcome_key] = []
        self._index_by_outcome[outcome_key].append(idx)

        # Index by stress level
        stress_key = record.stress_level.value
        if stress_key not in self._index_by_stress:
            self._index_by_stress[stress_key] = []
        self._index_by_stress[stress_key].append(idx)

        # Index by trace_id
        if record.trace_id not in self._index_by_trace:
            self._index_by_trace[record.trace_id] = []
        self._index_by_trace[record.trace_id].append(idx)

    def append(self, record: AdversarialTestRecord) -> None:
        """
        Append a test record to the store (append-only).

        Args:
            record: AdversarialTestRecord to append

        Raises:
            ValueError: If record is None
        """
        if record is None:
            raise ValueError("AdversarialTestStore.append: record cannot be None")

        with self._lock:
            idx = len(self._tests)
            self._tests.append(record)
            self._index_test(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record.to_dict()) + "\n")

    def get_by_system_id(self, system_id: str) -> List[AdversarialTestRecord]:
        """Return all test records for a specific system."""
        indices = self._index_by_system.get(system_id, [])
        return [self._tests[i] for i in indices]

    def get_by_test_type(self, test_type: AdversarialTestType) -> List[AdversarialTestRecord]:
        """Return all test records of a specific test type."""
        indices = self._index_by_type.get(test_type.value, [])
        return [self._tests[i] for i in indices]

    def get_by_outcome(self, outcome: TestOutcome) -> List[AdversarialTestRecord]:
        """Return all test records with a specific outcome."""
        indices = self._index_by_outcome.get(outcome.value, [])
        return [self._tests[i] for i in indices]

    def get_by_stress_level(self, level: StressLevel) -> List[AdversarialTestRecord]:
        """Return all test records with a specific stress level."""
        indices = self._index_by_stress.get(level.value, [])
        return [self._tests[i] for i in indices]

    def get_by_trace_id(self, trace_id: str) -> List[AdversarialTestRecord]:
        """Return all test records for a specific trace."""
        indices = self._index_by_trace.get(trace_id, [])
        return [self._tests[i] for i in indices]

    def get_failed_tests(self) -> List[AdversarialTestRecord]:
        """Return all failed test records."""
        return self.get_by_outcome(TestOutcome.FAILED)

    def get_all(self) -> List[AdversarialTestRecord]:
        """Return all test records in chronological order."""
        return list(self._tests)

    def get_untested_types(self, system_id: str) -> List[str]:
        """Return test types not yet tested for a system."""
        tests = self.get_by_system_id(system_id)
        tested_types = {test.test_type.value for test in tests}
        return [t.value for t in ADVERSARIAL_TEST_TYPES if t.value not in tested_types]

    def get_max_stress_survived(self, system_id: str) -> StressLevel:
        """Return the highest stress level survived for a system."""
        tests = self.get_by_system_id(system_id)
        passed_tests = [t for t in tests if t.outcome == TestOutcome.PASSED]

        if not passed_tests:
            return StressLevel.MINIMAL

        # Order stress levels from lowest to highest
        stress_order = [
            StressLevel.MINIMAL,
            StressLevel.LOW,
            StressLevel.MEDIUM,
            StressLevel.HIGH,
            StressLevel.CRITICAL,
            StressLevel.EXTREME,
        ]

        max_survived = StressLevel.MINIMAL
        for test in passed_tests:
            if stress_order.index(test.stress_level) > stress_order.index(max_survived):
                max_survived = test.stress_level

        return max_survived

    def generate_coverage_report(self, system_id: str) -> AdversarialCoverageReport:
        """
        Generate an AdversarialCoverageReport for a system.

        Args:
            system_id: System to report on

        Returns:
            AdversarialCoverageReport with coverage statistics
        """
        import uuid
        from datetime import datetime, timezone

        tests = self.get_by_system_id(system_id)
        generated_at = datetime.now(timezone.utc).isoformat()

        total_tests = len(tests)
        tests_passed = len([t for t in tests if t.outcome == TestOutcome.PASSED])
        tests_failed = len([t for t in tests if t.outcome == TestOutcome.FAILED])

        # Count by type
        coverage_by_type: Dict[str, int] = {}
        for test in tests:
            type_key = test.test_type.value
            coverage_by_type[type_key] = coverage_by_type.get(type_key, 0) + 1

        # Get max stress survived
        max_stress_survived = self.get_max_stress_survived(system_id)

        # Get untested scenarios
        untested_scenarios = self.get_untested_types(system_id)

        # Calculate readiness score
        if total_tests == 0:
            readiness_score = 0.0
        else:
            # Base score on pass rate
            pass_rate = tests_passed / total_tests
            # Penalty for untested scenarios
            coverage_penalty = len(untested_scenarios) / len(ADVERSARIAL_TEST_TYPES)
            # Final score: pass rate * (1 - coverage penalty)
            readiness_score = pass_rate * (1 - coverage_penalty)

        # Compute deterministic hash
        hash_input = json.dumps({
            "system_id": system_id,
            "total_tests": total_tests,
            "tests_passed": tests_passed,
            "tests_failed": tests_failed,
            "max_stress_survived": max_stress_survived.value,
            "readiness_score": readiness_score,
            "generated_at": generated_at,
        }, sort_keys=True)
        deterministic_hash = hashlib.sha256(hash_input.encode()).hexdigest()

        return AdversarialCoverageReport(
            report_id=f"report_{uuid.uuid4().hex[:16]}",
            system_id=system_id,
            generated_at=generated_at,
            total_tests=total_tests,
            tests_passed=tests_passed,
            tests_failed=tests_failed,
            coverage_by_type=coverage_by_type,
            max_stress_survived=max_stress_survived,
            untested_scenarios=untested_scenarios,
            adversarial_readiness_score=round(readiness_score, 4),
        )


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_ADVERSARIAL_TEST_STORE = AdversarialTestStore()


def get_adversarial_test_store() -> AdversarialTestStore:
    """Get the adversarial test store singleton."""
    return _ADVERSARIAL_TEST_STORE
