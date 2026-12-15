"""
runtime/secrets/crypto_timeline.py -- WQ-UNI-018

Cryptographic Timeline & Deprecation Engine.

Tracks the lifecycle phases of cryptographic algorithms and enforces
deprecation for keys that have exceeded their algorithm's sunset deadline.

Design constraints:
- All outputs are deterministic and reproducible under identical conditions.
- No implicit assumptions; every state is explicitly validated.
- Missing or unverifiable data produces a failure state, not a silent pass.
- Every enforcement result carries temporal validity context.
- Schema contracts between this module and KeyLifecycleManager are explicit.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from src.protocols.runtime.secrets_management.key_lifecycle import KeyLifecycleManager, KeyLifecycleError
from src.protocols.runtime.secrets_management.key_schema import KeyState, SecretKey


# ---------------------------------------------------------------------------
# Algorithm lifecycle phases
# ---------------------------------------------------------------------------

class AlgorithmPhase(str, Enum):
    """
    Phase of a cryptographic algorithm in its standardised lifecycle.

    ACTIVE        -- Algorithm is approved and in production use.
    DEPRECATED    -- Algorithm is past sunset; new use is forbidden,
                     existing keys may remain for decryption during grace period.
    FORBIDDEN     -- Hard deadline passed; all keys must be expired immediately.
    """

    ACTIVE = "active"
    DEPRECATED = "deprecated"
    FORBIDDEN = "forbidden"


# ---------------------------------------------------------------------------
# Algorithm record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CryptoAlgorithmRecord:
    """
    Immutable record representing a cryptographic algorithm's timeline.

    Fields
    ------
    algorithm_id      : Unique identifier (e.g. "RSA-2048", "AES-128-CBC").
    display_name      : Human-readable name.
    activation_date   : UTC date on which the algorithm became approved.
    sunset_date       : UTC date after which the algorithm is deprecated
                        (new issuance forbidden).
    hard_deadline     : UTC date after which all active keys using this
                        algorithm must be expired (hard enforcement).
    """

    algorithm_id: str
    display_name: str
    activation_date: datetime
    sunset_date: datetime
    hard_deadline: datetime

    def __post_init__(self) -> None:
        if self.sunset_date <= self.activation_date:
            raise ValueError(
                f"CryptoAlgorithmRecord '{self.algorithm_id}': "
                "sunset_date must be after activation_date"
            )
        if self.hard_deadline <= self.sunset_date:
            raise ValueError(
                f"CryptoAlgorithmRecord '{self.algorithm_id}': "
                "hard_deadline must be after sunset_date"
            )

    def phase_at(self, now: datetime) -> AlgorithmPhase:
        """
        Return the lifecycle phase of this algorithm at the given timestamp.

        Args:
            now: UTC datetime to evaluate against.

        Returns:
            AlgorithmPhase reflecting algorithm state at `now`.
        """
        if now >= self.hard_deadline:
            return AlgorithmPhase.FORBIDDEN
        if now >= self.sunset_date:
            return AlgorithmPhase.DEPRECATED
        return AlgorithmPhase.ACTIVE


# ---------------------------------------------------------------------------
# Enforcement result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class EnforcementResult:
    """
    Result of a single key enforcement evaluation.

    Fields
    ------
    key_id          : Key that was evaluated.
    algorithm_id    : Algorithm associated with this key.
    phase           : Algorithm phase at time of evaluation.
    action_taken    : Textual description of what the engine did.
    enforced_at     : UTC timestamp of this enforcement evaluation.
    new_key_state   : KeyState after enforcement (or None if unchanged).
    failure_reason  : If enforcement failed, the reason; None on success.
    """

    key_id: str
    algorithm_id: str
    phase: AlgorithmPhase
    action_taken: str
    enforced_at: datetime
    new_key_state: Optional[KeyState]
    failure_reason: Optional[str]

    @property
    def succeeded(self) -> bool:
        """True if enforcement completed without failure."""
        return self.failure_reason is None


# ---------------------------------------------------------------------------
# Algorithm registry
# ---------------------------------------------------------------------------

class AlgorithmRegistry:
    """
    In-memory registry of CryptoAlgorithmRecord entries.

    A key's algorithm_id field must match an entry here for enforcement
    to proceed. Unregistered algorithm IDs are treated as a failure state.
    """

    def __init__(self) -> None:
        self._records: dict[str, CryptoAlgorithmRecord] = {}

    def register(self, record: CryptoAlgorithmRecord) -> None:
        """
        Register an algorithm record.

        Args:
            record: CryptoAlgorithmRecord to register.

        Raises:
            ValueError: if a record with the same algorithm_id already exists.
        """
        if record.algorithm_id in self._records:
            raise ValueError(
                f"AlgorithmRegistry: algorithm_id '{record.algorithm_id}' is already registered"
            )
        self._records[record.algorithm_id] = record

    def get(self, algorithm_id: str) -> Optional[CryptoAlgorithmRecord]:
        """Return the record for algorithm_id, or None if not registered."""
        return self._records.get(algorithm_id)

    def all_records(self) -> list[CryptoAlgorithmRecord]:
        """Return all registered records, sorted by algorithm_id for determinism."""
        return sorted(self._records.values(), key=lambda r: r.algorithm_id)


# ---------------------------------------------------------------------------
# Deprecation engine
# ---------------------------------------------------------------------------

class DeprecationEnforcementError(Exception):
    """Raised when enforcement encounters an unrecoverable error."""


class DeprecationEngine:
    """
    Enforces cryptographic deprecation by expiring keys whose algorithm has
    reached its hard deadline, and flagging keys whose algorithm is deprecated.

    Enforcement is deterministic: given the same registry, key set, and
    timestamp, the output is always identical.

    Usage::

        registry = AlgorithmRegistry()
        registry.register(
            CryptoAlgorithmRecord(
                algorithm_id="RSA-2048",
                display_name="RSA 2048-bit",
                activation_date=datetime(2000, 1, 1, tzinfo=timezone.utc),
                sunset_date=datetime(2030, 1, 1, tzinfo=timezone.utc),
                hard_deadline=datetime(2031, 1, 1, tzinfo=timezone.utc),
            )
        )
        engine = DeprecationEngine(registry=registry, lifecycle=lifecycle_manager)
        results = engine.enforce(keys, now=datetime.now(timezone.utc))
    """

    def __init__(
        self,
        registry: AlgorithmRegistry,
        lifecycle: KeyLifecycleManager,
    ) -> None:
        """
        Args:
            registry:  AlgorithmRegistry mapping algorithm_id → record.
            lifecycle: KeyLifecycleManager used to expire keys that exceed
                       their algorithm's hard deadline.
        """
        self._registry = registry
        self._lifecycle = lifecycle

    def enforce(
        self,
        keys: list[SecretKey],
        *,
        now: Optional[datetime] = None,
    ) -> list[EnforcementResult]:
        """
        Evaluate and enforce deprecation for a list of keys.

        For each key:
        - Looks up the algorithm record using key.key_type as algorithm_id.
        - If the algorithm is FORBIDDEN (past hard_deadline) and the key is
          still active, calls lifecycle.expire_key() to transition it to EXPIRED.
        - If the algorithm is DEPRECATED, records that new issuance is blocked
          but does not expire the key (grace period still applies).
        - If the algorithm is not registered, the result is a failure state.
        - REVOKED and EXPIRED keys are reported but not re-processed.

        Args:
            keys: List of SecretKey records to evaluate.
            now:  UTC datetime to use as "current time". Defaults to
                  datetime.now(timezone.utc). Provided explicitly in tests
                  for deterministic replay.

        Returns:
            List of EnforcementResult in the same order as `keys`.

        Raises:
            DeprecationEnforcementError: if `now` is not timezone-aware.
        """
        if now is None:
            now = datetime.now(timezone.utc)

        if now.tzinfo is None:
            raise DeprecationEnforcementError(
                "DeprecationEngine.enforce: 'now' must be a timezone-aware datetime"
            )

        results: list[EnforcementResult] = []

        for key in keys:
            result = self._evaluate_key(key, now=now)
            results.append(result)

        return results

    def _evaluate_key(self, key: SecretKey, *, now: datetime) -> EnforcementResult:
        """
        Evaluate a single key against its algorithm record.

        The algorithm_id is derived from key.key_type. This is the explicit
        contract: callers must populate key_type with the algorithm identifier
        registered in the AlgorithmRegistry.
        """
        algorithm_id = key.key_type
        record = self._registry.get(algorithm_id)

        if record is None:
            return EnforcementResult(
                key_id=key.key_id,
                algorithm_id=algorithm_id,
                phase=AlgorithmPhase.ACTIVE,  # unknown — conservative
                action_taken="no_action: algorithm not registered in registry",
                enforced_at=now,
                new_key_state=None,
                failure_reason=(
                    f"algorithm_id '{algorithm_id}' is not registered; "
                    "enforcement cannot proceed without explicit algorithm timeline"
                ),
            )

        phase = record.phase_at(now)

        # Terminal states — do not re-process.
        if key.state in (KeyState.REVOKED, KeyState.EXPIRED):
            return EnforcementResult(
                key_id=key.key_id,
                algorithm_id=algorithm_id,
                phase=phase,
                action_taken="skipped: key already in terminal state",
                enforced_at=now,
                new_key_state=key.state,
                failure_reason=None,
            )

        if phase == AlgorithmPhase.FORBIDDEN:
            # Hard deadline passed — expire the key immediately.
            try:
                self._lifecycle.expire_key(key.key_id)
                return EnforcementResult(
                    key_id=key.key_id,
                    algorithm_id=algorithm_id,
                    phase=phase,
                    action_taken="expired: algorithm past hard_deadline",
                    enforced_at=now,
                    new_key_state=KeyState.EXPIRED,
                    failure_reason=None,
                )
            except KeyLifecycleError as exc:
                return EnforcementResult(
                    key_id=key.key_id,
                    algorithm_id=algorithm_id,
                    phase=phase,
                    action_taken="expire_failed",
                    enforced_at=now,
                    new_key_state=None,
                    failure_reason=str(exc),
                )

        if phase == AlgorithmPhase.DEPRECATED:
            # Past sunset but before hard deadline — flag, do not expire.
            return EnforcementResult(
                key_id=key.key_id,
                algorithm_id=algorithm_id,
                phase=phase,
                action_taken=(
                    "flagged: algorithm past sunset_date; "
                    "new issuance blocked; key may remain active until hard_deadline"
                ),
                enforced_at=now,
                new_key_state=key.state,
                failure_reason=None,
            )

        # Algorithm is ACTIVE — no action required.
        return EnforcementResult(
            key_id=key.key_id,
            algorithm_id=algorithm_id,
            phase=phase,
            action_taken="no_action: algorithm is active",
            enforced_at=now,
            new_key_state=key.state,
            failure_reason=None,
        )

    def timeline_report(
        self,
        *,
        now: Optional[datetime] = None,
    ) -> list[dict]:
        """
        Produce a deterministic, temporally-stamped report of all registered
        algorithm timelines and their current phase.

        Returns:
            List of dicts, one per algorithm, sorted by algorithm_id.
            Each dict includes temporal validity context.
        """
        if now is None:
            now = datetime.now(timezone.utc)

        if now.tzinfo is None:
            raise DeprecationEnforcementError(
                "DeprecationEngine.timeline_report: 'now' must be timezone-aware"
            )

        report = []
        for record in self._registry.all_records():
            phase = record.phase_at(now)
            report.append(
                {
                    "algorithm_id": record.algorithm_id,
                    "display_name": record.display_name,
                    "activation_date": record.activation_date.isoformat(),
                    "sunset_date": record.sunset_date.isoformat(),
                    "hard_deadline": record.hard_deadline.isoformat(),
                    "current_phase": phase.value,
                    "evaluated_at": now.isoformat(),
                }
            )
        return report
