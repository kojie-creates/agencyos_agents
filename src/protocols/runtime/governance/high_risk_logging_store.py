"""
WQ-UNI-077 — AI High-Risk Logging & Oversight Engine: Store

Append-only stores for high-risk decision records and oversight interactions.

Design constraints:
  - Append-only: No modifications after recording
  - Complete: All high-risk decisions must be logged
  - Queryable: Support lookup by system_id, decision_id, risk_level
  - Deterministic: Same queries always return same results
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from .high_risk_logging_schema import (
    HighRiskDecisionRecord,
    OversightInteractionRecord,
    LoggingComplianceReport,
    LogCompletenessValidation,
    RiskLevel,
)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_DECISIONS_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "high_risk_decisions.jsonl"
_OVERSIGHT_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "oversight_interactions.jsonl"
_COMPLIANCE_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "logging_compliance_reports.jsonl"
_VALIDATION_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "log_completeness_validations.jsonl"


# ---------------------------------------------------------------------------
# High-Risk Decision Store
# ---------------------------------------------------------------------------

class HighRiskDecisionStore:
    """
    Append-only store for high-risk decision records.

    Thread-safe: Uses a lock for append operations.
    Query operations read from in-memory index for performance.
    """

    def __init__(self, storage_path: Path = _DECISIONS_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._records: List[HighRiskDecisionRecord] = []
        self._index_by_system: Dict[str, List[int]] = {}
        self._index_by_decision: Dict[str, int] = {}
        self._index_by_risk_level: Dict[str, List[int]] = {}
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing records from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    record = HighRiskDecisionRecord(
                        record_id=raw["record_id"],
                        system_id=raw["system_id"],
                        decision_id=raw["decision_id"],
                        risk_level=RiskLevel(raw["risk_level"]),
                        decision_type=raw["decision_type"],
                        input_data_hash=raw["input_data_hash"],
                        output_data_hash=raw["output_data_hash"],
                        timestamp=raw["timestamp"],
                        api_endpoint=raw["api_endpoint"],
                        user_id=raw.get("user_id"),
                        supervisor_id=raw.get("supervisor_id"),
                        oversight_applied=raw.get("oversight_applied", False),
                        log_completeness=raw.get("log_completeness", "complete"),
                    )
                    self._records.append(record)
                    self._index_record(idx)
                except (json.JSONDecodeError, KeyError, ValueError):
                    continue

    def _index_record(self, idx: int) -> None:
        """Index a record by system_id, decision_id, and risk_level."""
        record = self._records[idx]

        # Index by system (multiple records per system)
        sys_key = record.system_id
        if sys_key not in self._index_by_system:
            self._index_by_system[sys_key] = []
        self._index_by_system[sys_key].append(idx)

        # Index by decision (unique)
        self._index_by_decision[record.decision_id] = idx

        # Index by risk level
        risk_key = record.risk_level.value
        if risk_key not in self._index_by_risk_level:
            self._index_by_risk_level[risk_key] = []
        self._index_by_risk_level[risk_key].append(idx)

    def append(self, record: HighRiskDecisionRecord) -> None:
        """
        Append a record to the store (append-only).

        Args:
            record: HighRiskDecisionRecord to append

        Raises:
            ValueError: If record is None
        """
        if record is None:
            raise ValueError("HighRiskDecisionStore.append: record cannot be None")

        with self._lock:
            idx = len(self._records)
            self._records.append(record)
            self._index_record(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record.to_dict()) + "\n")

    def get_by_decision_id(self, decision_id: str) -> Optional[HighRiskDecisionRecord]:
        """Return record for a specific decision_id, or None if not found."""
        idx = self._index_by_decision.get(decision_id)
        if idx is None:
            return None
        return self._records[idx]

    def get_by_system(self, system_id: str) -> List[HighRiskDecisionRecord]:
        """Return all records for a specific system."""
        indices = self._index_by_system.get(system_id, [])
        return [self._records[i] for i in indices]

    def get_by_risk_level(self, risk_level: RiskLevel) -> List[HighRiskDecisionRecord]:
        """Return all records with a specific risk level."""
        indices = self._index_by_risk_level.get(risk_level.value, [])
        return [self._records[i] for i in indices]

    def get_all(self) -> List[HighRiskDecisionRecord]:
        """Return all records in chronological order."""
        return list(self._records)

    def get_decision_summary(self) -> Dict[str, Any]:
        """Return summary statistics for decision records."""
        total = len(self._records)
        risk_counts: Dict[str, int] = {}
        completeness_counts: Dict[str, int] = {}

        for record in self._records:
            risk_key = record.risk_level.value
            risk_counts[risk_key] = risk_counts.get(risk_key, 0) + 1

            comp_key = record.log_completeness
            completeness_counts[comp_key] = completeness_counts.get(comp_key, 0) + 1

        return {
            "total_decisions": total,
            "risk_distribution": risk_counts,
            "completeness_distribution": completeness_counts,
        }


# ---------------------------------------------------------------------------
# Oversight Interaction Store
# ---------------------------------------------------------------------------

class OversightInteractionStore:
    """
    Append-only store for oversight interaction records.

    Thread-safe: Uses a lock for append operations.
    """

    def __init__(self, storage_path: Path = _OVERSIGHT_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._interactions: List[OversightInteractionRecord] = []
        self._index_by_decision: Dict[str, List[int]] = {}
        self._index_by_supervisor: Dict[str, List[int]] = {}
        self._index_by_type: Dict[str, List[int]] = {}
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing interactions from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    interaction = OversightInteractionRecord(
                        interaction_id=raw["interaction_id"],
                        decision_record_id=raw["decision_record_id"],
                        supervisor_id=raw["supervisor_id"],
                        interaction_type=raw["interaction_type"],
                        decision_outcome=raw["decision_outcome"],
                        rationale=raw["rationale"],
                        timestamp=raw["timestamp"],
                        review_duration_seconds=raw["review_duration_seconds"],
                    )
                    self._interactions.append(interaction)
                    self._index_interaction(idx)
                except (json.JSONDecodeError, KeyError, ValueError):
                    continue

    def _index_interaction(self, idx: int) -> None:
        """Index an interaction by decision_record_id, supervisor_id, and type."""
        interaction = self._interactions[idx]

        # Index by decision record
        dec_key = interaction.decision_record_id
        if dec_key not in self._index_by_decision:
            self._index_by_decision[dec_key] = []
        self._index_by_decision[dec_key].append(idx)

        # Index by supervisor
        sup_key = interaction.supervisor_id
        if sup_key not in self._index_by_supervisor:
            self._index_by_supervisor[sup_key] = []
        self._index_by_supervisor[sup_key].append(idx)

        # Index by type
        type_key = interaction.interaction_type
        if type_key not in self._index_by_type:
            self._index_by_type[type_key] = []
        self._index_by_type[type_key].append(idx)

    def append(self, interaction: OversightInteractionRecord) -> None:
        """Append an interaction to the store (append-only)."""
        if interaction is None:
            raise ValueError("OversightInteractionStore.append: interaction cannot be None")

        with self._lock:
            idx = len(self._interactions)
            self._interactions.append(interaction)
            self._index_interaction(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(interaction.to_dict()) + "\n")

    def get_by_decision_record(self, decision_record_id: str) -> List[OversightInteractionRecord]:
        """Return all interactions for a specific decision record."""
        indices = self._index_by_decision.get(decision_record_id, [])
        return [self._interactions[i] for i in indices]

    def get_by_supervisor(self, supervisor_id: str) -> List[OversightInteractionRecord]:
        """Return all interactions by a specific supervisor."""
        indices = self._index_by_supervisor.get(supervisor_id, [])
        return [self._interactions[i] for i in indices]

    def get_by_type(self, interaction_type: str) -> List[OversightInteractionRecord]:
        """Return all interactions of a specific type."""
        indices = self._index_by_type.get(interaction_type, [])
        return [self._interactions[i] for i in indices]

    def get_all(self) -> List[OversightInteractionRecord]:
        """Return all interactions in chronological order."""
        return list(self._interactions)

    def get_interaction_summary(self) -> Dict[str, Any]:
        """Return summary statistics for interactions."""
        total = len(self._interactions)
        type_counts: Dict[str, int] = {}
        outcome_counts: Dict[str, int] = {}

        for interaction in self._interactions:
            type_key = interaction.interaction_type
            type_counts[type_key] = type_counts.get(type_key, 0) + 1

            outcome_key = interaction.decision_outcome
            outcome_counts[outcome_key] = outcome_counts.get(outcome_key, 0) + 1

        return {
            "total_interactions": total,
            "type_distribution": type_counts,
            "outcome_distribution": outcome_counts,
        }


# ---------------------------------------------------------------------------
# Logging Compliance Report Store
# ---------------------------------------------------------------------------

class LoggingComplianceReportStore:
    """
    Append-only store for logging compliance reports.

    Thread-safe: Uses a lock for append operations.
    """

    def __init__(self, storage_path: Path = _COMPLIANCE_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._reports: List[LoggingComplianceReport] = []
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing reports from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    report = LoggingComplianceReport(
                        report_id=raw["report_id"],
                        generated_at=raw["generated_at"],
                        reporting_period_start=raw["reporting_period_start"],
                        reporting_period_end=raw["reporting_period_end"],
                        total_decisions=raw["total_decisions"],
                        logged_decisions=raw["logged_decisions"],
                        missing_logs=raw["missing_logs"],
                        oversight_interactions=raw["oversight_interactions"],
                        compliance_rate=raw["compliance_rate"],
                        decision_details=[
                            HighRiskDecisionRecord(
                                record_id=d["record_id"],
                                system_id=d["system_id"],
                                decision_id=d["decision_id"],
                                risk_level=RiskLevel(d["risk_level"]),
                                decision_type=d["decision_type"],
                                input_data_hash=d["input_data_hash"],
                                output_data_hash=d["output_data_hash"],
                                timestamp=d["timestamp"],
                                api_endpoint=d["api_endpoint"],
                                user_id=d.get("user_id"),
                                supervisor_id=d.get("supervisor_id"),
                                oversight_applied=d.get("oversight_applied", False),
                                log_completeness=d.get("log_completeness", "complete"),
                            )
                            for d in raw.get("decision_details", [])
                        ],
                    )
                    self._reports.append(report)
                except (json.JSONDecodeError, KeyError, ValueError):
                    continue

    def append(self, report: LoggingComplianceReport) -> None:
        """Append a report to the store (append-only)."""
        if report is None:
            raise ValueError("LoggingComplianceReportStore.append: report cannot be None")

        with self._lock:
            self._reports.append(report)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(report.to_dict()) + "\n")

    def get_all(self) -> List[LoggingComplianceReport]:
        """Return all reports in chronological order."""
        return list(self._reports)

    def get_latest(self) -> Optional[LoggingComplianceReport]:
        """Return the most recent report, or None if no reports exist."""
        if not self._reports:
            return None
        return self._reports[-1]


# ---------------------------------------------------------------------------
# Log Completeness Validation Store
# ---------------------------------------------------------------------------

class LogCompletenessValidationStore:
    """
    Append-only store for log completeness validation records.

    Thread-safe: Uses a lock for append operations.
    """

    def __init__(self, storage_path: Path = _VALIDATION_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._validations: List[LogCompletenessValidation] = []
        self._index_by_record: Dict[str, List[int]] = {}
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing validations from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    validation = LogCompletenessValidation(
                        validation_id=raw["validation_id"],
                        record_id=raw["record_id"],
                        is_complete=raw["is_complete"],
                        missing_fields=raw["missing_fields"],
                        validated_at=raw["validated_at"],
                        validated_by=raw["validated_by"],
                    )
                    self._validations.append(validation)
                    self._index_validation(idx)
                except (json.JSONDecodeError, KeyError, ValueError):
                    continue

    def _index_validation(self, idx: int) -> None:
        """Index a validation by record_id."""
        validation = self._validations[idx]

        # Index by record
        rec_key = validation.record_id
        if rec_key not in self._index_by_record:
            self._index_by_record[rec_key] = []
        self._index_by_record[rec_key].append(idx)

    def append(self, validation: LogCompletenessValidation) -> None:
        """Append a validation to the store (append-only)."""
        if validation is None:
            raise ValueError("LogCompletenessValidationStore.append: validation cannot be None")

        with self._lock:
            idx = len(self._validations)
            self._validations.append(validation)
            self._index_validation(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(validation.to_dict()) + "\n")

    def get_by_record(self, record_id: str) -> List[LogCompletenessValidation]:
        """Return all validations for a specific record."""
        indices = self._index_by_record.get(record_id, [])
        return [self._validations[i] for i in indices]

    def get_all(self) -> List[LogCompletenessValidation]:
        """Return all validations in chronological order."""
        return list(self._validations)


# ---------------------------------------------------------------------------
# Module-level singletons
# ---------------------------------------------------------------------------

_HIGH_RISK_DECISION_STORE = HighRiskDecisionStore()
_OVERSIGHT_INTERACTION_STORE = OversightInteractionStore()
_LOGGING_COMPLIANCE_REPORT_STORE = LoggingComplianceReportStore()
_LOG_COMPLETENESS_VALIDATION_STORE = LogCompletenessValidationStore()


def get_high_risk_decision_store() -> HighRiskDecisionStore:
    """Get the high-risk decision store singleton."""
    return _HIGH_RISK_DECISION_STORE


def get_oversight_interaction_store() -> OversightInteractionStore:
    """Get the oversight interaction store singleton."""
    return _OVERSIGHT_INTERACTION_STORE


def get_logging_compliance_report_store() -> LoggingComplianceReportStore:
    """Get the logging compliance report store singleton."""
    return _LOGGING_COMPLIANCE_REPORT_STORE


def get_log_completeness_validation_store() -> LogCompletenessValidationStore:
    """Get the log completeness validation store singleton."""
    return _LOG_COMPLETENESS_VALIDATION_STORE
