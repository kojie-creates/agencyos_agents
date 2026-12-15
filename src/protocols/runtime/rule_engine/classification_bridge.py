"""WQ-UNI-3543 — Bridge between rule engine evaluation chain and usage policy validation.

Exposes validate_usage() as a callable that rule evaluation can invoke,
with blocking enforcement for SENSITIVE / REGULATED classifications.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

from src.protocols.runtime.governance.data_classification import DataClassification
from src.protocols.runtime.governance.data_lineage import DataLineageRecord
from src.protocols.runtime.governance.usage_policy import validate_usage, USAGE_POLICIES


@dataclass(frozen=True)
class UsageValidationResult:
    violations: List[str]
    blocked: bool
    classification: str

    @property
    def compliant(self) -> bool:
        return len(self.violations) == 0


def evaluate_classification_usage(lineage: DataLineageRecord) -> UsageValidationResult:
    """Validate a lineage record's usage against its classification policy.

    Returns structured result. SENSITIVE and REGULATED violations are
    marked as blocked=True (enforcement is mandatory for these levels).
    """
    violations = validate_usage(lineage)
    classification = lineage.classification.value
    blocked = (
        classification in (DataClassification.SENSITIVE.value, DataClassification.REGULATED.value)
        and len(violations) > 0
    )
    return UsageValidationResult(
        violations=violations,
        blocked=blocked,
        classification=classification,
    )
