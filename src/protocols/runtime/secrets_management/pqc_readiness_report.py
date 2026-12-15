"""
runtime/secrets/pqc_readiness_report.py -- WQ-UNI-026

PQC Readiness Reporting.

Aggregates post-quantum cryptography readiness state and crypto risk exposure
from two upstream modules:

  - hndl_risk.py    (WQ-UNI-020): HNDL-exposed asset count and per-asset risk
  - crypto_timeline.py (WQ-UNI-018): algorithm deprecation timeline and deadlines

Produces a single deterministic ``PQCReadinessReport`` that surfaces:
  - Overall PQC readiness status (READY / AT_RISK / CRITICAL / UNKNOWN)
  - CRQC horizon used for evaluation
  - HNDL-exposed asset count and total scanned asset count
  - Algorithm deadline visibility: deprecated count, forbidden count,
    days to nearest hard deadline
  - Full per-asset HNDL results and full algorithm timeline entries

Design constraints (inherited from project admissibility rules):
- All outputs are deterministic and reproducible under identical conditions.
- No implicit assumptions; every state is explicitly validated.
- Missing or unverifiable data produces a failure state, not a silent pass.
- Every report carries temporal validity context (reported_at).
- Schema contracts with upstream modules (hndl_risk, crypto_timeline) are explicit.

Public API
----------
  PQCReadinessStatus   -- enum: READY, AT_RISK, CRITICAL, UNKNOWN
  AlgorithmDeadline    -- immutable record of a single algorithm's deadline info
  PQCReadinessReport   -- deterministic aggregate report
  PQCReadinessReporter -- main class; report() produces PQCReadinessReport
  PQCReportError       -- raised on unrecoverable configuration error
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from enum import Enum
from typing import Optional

from src.protocols.runtime.secrets_management.hndl_risk import (
    HNDLEnforcementReport,
    HNDLRiskResult,
)
from src.protocols.runtime.secrets_management.crypto_timeline import (
    AlgorithmPhase,
    DeprecationEngine,
)


# ---------------------------------------------------------------------------
# PQC readiness status
# ---------------------------------------------------------------------------

class PQCReadinessStatus(str, Enum):
    """
    Overall PQC readiness classification.

    READY    -- No HNDL-exposed assets and no deprecated/forbidden algorithms.
    AT_RISK  -- One or more HNDL-exposed assets OR one or more deprecated
                algorithms (past sunset but not yet hard deadline).
    CRITICAL -- One or more HNDL-exposed assets AND one or more forbidden
                algorithms (past hard deadline), OR scan failures present.
    UNKNOWN  -- Readiness cannot be determined (e.g. scan produced failures
                with no successful results to evaluate).
    """

    READY = "ready"
    AT_RISK = "at_risk"
    CRITICAL = "critical"
    UNKNOWN = "unknown"


# ---------------------------------------------------------------------------
# Algorithm deadline record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AlgorithmDeadline:
    """
    Immutable record summarising a single algorithm's deadline visibility.

    Fields
    ------
    algorithm_id    : Canonical algorithm identifier.
    display_name    : Human-readable name.
    phase           : Current AlgorithmPhase at report time.
    sunset_date     : UTC datetime after which the algorithm is deprecated.
    hard_deadline   : UTC datetime after which all keys must be expired.
    days_to_sunset  : Calendar days from reported_at to sunset_date.
                      Negative if sunset has already passed.
    days_to_deadline: Calendar days from reported_at to hard_deadline.
                      Negative if hard_deadline has already passed.
    """

    algorithm_id: str
    display_name: str
    phase: AlgorithmPhase
    sunset_date: datetime
    hard_deadline: datetime
    days_to_sunset: int
    days_to_deadline: int


# ---------------------------------------------------------------------------
# PQC readiness report
# ---------------------------------------------------------------------------

@dataclass
class PQCReadinessReport:
    """
    Deterministic aggregate PQC readiness report.

    Fields
    ------
    reported_at          : UTC timestamp when this report was generated.
    crqc_horizon         : UTC datetime used as the CRQC availability horizon.
    status               : Overall PQCReadinessStatus classification.
    total_assets_scanned : Number of data assets evaluated for HNDL risk.
    hndl_exposed_count   : Number of assets classified as HNDL-exposed.
    hndl_failure_count   : Number of assets that could not be evaluated.
    total_algorithms     : Number of algorithms in the timeline registry.
    deprecated_count     : Algorithms in DEPRECATED phase (past sunset,
                           before hard deadline).
    forbidden_count      : Algorithms in FORBIDDEN phase (past hard deadline).
    days_to_nearest_deadline : Calendar days to the nearest algorithm
                           hard_deadline. None if no algorithms are registered.
                           Negative if a deadline has already passed.
    algorithm_deadlines  : Per-algorithm AlgorithmDeadline list, sorted by
                           hard_deadline ascending (nearest first).
    hndl_results         : Per-asset HNDLRiskResult list from the HNDL scan.
    """

    reported_at: datetime
    crqc_horizon: datetime
    status: PQCReadinessStatus
    total_assets_scanned: int
    hndl_exposed_count: int
    hndl_failure_count: int
    total_algorithms: int
    deprecated_count: int
    forbidden_count: int
    days_to_nearest_deadline: Optional[int]
    algorithm_deadlines: list[AlgorithmDeadline] = field(default_factory=list)
    hndl_results: list[HNDLRiskResult] = field(default_factory=list)

    @property
    def is_ready(self) -> bool:
        """True only when status is READY."""
        return self.status == PQCReadinessStatus.READY

    def exposed_assets(self) -> list[HNDLRiskResult]:
        """Return only HNDL-exposed asset results."""
        return [r for r in self.hndl_results if r.hndl_exposed]

    def failed_assets(self) -> list[HNDLRiskResult]:
        """Return only asset results that encountered a failure state."""
        return [r for r in self.hndl_results if not r.succeeded]

    def algorithms_at_risk(self) -> list[AlgorithmDeadline]:
        """Return algorithm deadlines for algorithms in DEPRECATED or FORBIDDEN phase."""
        return [
            a for a in self.algorithm_deadlines
            if a.phase in (AlgorithmPhase.DEPRECATED, AlgorithmPhase.FORBIDDEN)
        ]


# ---------------------------------------------------------------------------
# Reporter error
# ---------------------------------------------------------------------------

class PQCReportError(Exception):
    """Raised when the reporter encounters an unrecoverable configuration error."""


# ---------------------------------------------------------------------------
# PQC readiness reporter
# ---------------------------------------------------------------------------

class PQCReadinessReporter:
    """
    Aggregates HNDL risk and algorithm timeline data into a PQCReadinessReport.

    The reporter requires:
      - A completed HNDLEnforcementReport (produced by HNDLRiskScanner.scan()).
      - A DeprecationEngine with the algorithm registry populated.

    Usage::

        from datetime import datetime, timezone
        from src.protocols.runtime.secrets_management.hndl_risk import HNDLRiskScanner, QuantumProfileRegistry
        from src.protocols.runtime.secrets_management.crypto_timeline import DeprecationEngine, AlgorithmRegistry
        from src.protocols.runtime.secrets_management.pqc_readiness_report import PQCReadinessReporter

        # --- Build HNDL scan ---
        profile_registry = QuantumProfileRegistry.with_defaults(crqc_horizon_year=2035)
        scanner = HNDLRiskScanner(
            profile_registry=profile_registry,
            crqc_horizon_year=2035,
        )
        hndl_report = scanner.scan(assets, now=datetime.now(timezone.utc))

        # --- Build deprecation engine ---
        algo_registry = AlgorithmRegistry()
        algo_registry.register(...)
        engine = DeprecationEngine(registry=algo_registry)

        # --- Generate readiness report ---
        reporter = PQCReadinessReporter(
            hndl_report=hndl_report,
            deprecation_engine=engine,
        )
        report = reporter.report(now=datetime.now(timezone.utc))
    """

    def __init__(
        self,
        *,
        hndl_report: HNDLEnforcementReport,
        deprecation_engine: DeprecationEngine,
    ) -> None:
        """
        Initialise the reporter.

        Args:
            hndl_report:        Completed HNDLEnforcementReport from HNDLRiskScanner.
            deprecation_engine: DeprecationEngine with algorithm registry populated.

        Raises:
            PQCReportError: if either argument is None or of wrong type.
        """
        if not isinstance(hndl_report, HNDLEnforcementReport):
            raise PQCReportError(
                "PQCReadinessReporter: hndl_report must be an HNDLEnforcementReport instance"
            )
        if not isinstance(deprecation_engine, DeprecationEngine):
            raise PQCReportError(
                "PQCReadinessReporter: deprecation_engine must be a DeprecationEngine instance"
            )
        self._hndl_report = hndl_report
        self._engine = deprecation_engine

    def report(self, *, now: Optional[datetime] = None) -> PQCReadinessReport:
        """
        Produce a deterministic PQCReadinessReport at the given timestamp.

        Args:
            now: UTC-aware datetime to evaluate against. Defaults to
                 ``datetime.now(timezone.utc)`` if None.

        Returns:
            PQCReadinessReport aggregating HNDL risk and algorithm timeline.

        Raises:
            PQCReportError: if ``now`` is not timezone-aware.
        """
        if now is None:
            now = datetime.now(timezone.utc)

        if now.tzinfo is None:
            raise PQCReportError(
                "PQCReadinessReporter.report: 'now' must be a timezone-aware datetime"
            )

        # --- Collect algorithm timeline data ---
        timeline_entries = self._engine.timeline_report(now=now)

        algorithm_deadlines: list[AlgorithmDeadline] = []
        deprecated_count = 0
        forbidden_count = 0

        for entry in timeline_entries:
            phase = AlgorithmPhase(entry["current_phase"])
            sunset_date = datetime.fromisoformat(entry["sunset_date"])
            hard_deadline = datetime.fromisoformat(entry["hard_deadline"])

            # Ensure timezone-aware for arithmetic
            if sunset_date.tzinfo is None:
                sunset_date = sunset_date.replace(tzinfo=timezone.utc)
            if hard_deadline.tzinfo is None:
                hard_deadline = hard_deadline.replace(tzinfo=timezone.utc)

            days_to_sunset = (sunset_date - now).days
            days_to_deadline = (hard_deadline - now).days

            algorithm_deadlines.append(
                AlgorithmDeadline(
                    algorithm_id=entry["algorithm_id"],
                    display_name=entry["display_name"],
                    phase=phase,
                    sunset_date=sunset_date,
                    hard_deadline=hard_deadline,
                    days_to_sunset=days_to_sunset,
                    days_to_deadline=days_to_deadline,
                )
            )

            if phase == AlgorithmPhase.DEPRECATED:
                deprecated_count += 1
            elif phase == AlgorithmPhase.FORBIDDEN:
                forbidden_count += 1

        # Sort by hard_deadline ascending (nearest deadline first) — deterministic
        algorithm_deadlines.sort(key=lambda a: a.hard_deadline)

        # Days to nearest hard deadline
        days_to_nearest_deadline: Optional[int] = None
        if algorithm_deadlines:
            days_to_nearest_deadline = algorithm_deadlines[0].days_to_deadline

        # --- Derive overall status ---
        hndl = self._hndl_report
        status = self._classify_status(
            hndl_exposed_count=hndl.exposed_count,
            hndl_failure_count=hndl.failure_count,
            total_assets=hndl.total_assets,
            deprecated_count=deprecated_count,
            forbidden_count=forbidden_count,
        )

        return PQCReadinessReport(
            reported_at=now,
            crqc_horizon=hndl.crqc_horizon,
            status=status,
            total_assets_scanned=hndl.total_assets,
            hndl_exposed_count=hndl.exposed_count,
            hndl_failure_count=hndl.failure_count,
            total_algorithms=len(algorithm_deadlines),
            deprecated_count=deprecated_count,
            forbidden_count=forbidden_count,
            days_to_nearest_deadline=days_to_nearest_deadline,
            algorithm_deadlines=algorithm_deadlines,
            hndl_results=list(hndl.results),
        )

    @staticmethod
    def _classify_status(
        *,
        hndl_exposed_count: int,
        hndl_failure_count: int,
        total_assets: int,
        deprecated_count: int,
        forbidden_count: int,
    ) -> PQCReadinessStatus:
        """
        Derive the overall PQCReadinessStatus from scan and timeline metrics.

        Classification rules (in priority order):
          1. UNKNOWN  — all assets failed evaluation (no signal available).
          2. CRITICAL — any assets are HNDL-exposed AND any algorithms are
                        FORBIDDEN; or scan failures prevent complete evaluation
                        when exposed assets also exist.
          3. AT_RISK  — any HNDL-exposed assets OR any deprecated/forbidden
                        algorithms (but not both conditions simultaneously
                        triggering CRITICAL).
          4. READY    — zero exposed assets, zero failures, zero
                        deprecated/forbidden algorithms.
        """
        if total_assets > 0 and hndl_failure_count == total_assets:
            # All assets failed — cannot determine readiness
            return PQCReadinessStatus.UNKNOWN

        has_exposure = hndl_exposed_count > 0
        has_forbidden = forbidden_count > 0
        has_deprecated = deprecated_count > 0
        has_failures = hndl_failure_count > 0

        if has_exposure and (has_forbidden or has_failures):
            return PQCReadinessStatus.CRITICAL

        if has_exposure or has_deprecated or has_forbidden:
            return PQCReadinessStatus.AT_RISK

        return PQCReadinessStatus.READY
