"""Independent Witness observer — reads system state, not gate output.

WitnessObserver produces WitnessObservation by running all checks registered
in a :class:`CheckRegistry <runtime.witness.checks.registry.CheckRegistry>`.
This is the "independently materialized" channel Jake Macdonald's three-criteria
test requires.

The observer never touches SubstrateGate's IntegrityReport or any gate-internal
data. It constructs its own picture of whether the execution environment is
valid.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from src.protocols.runtime.substrate.schema import GateVerdict, WitnessObservation
from src.protocols.runtime.witness.checks import Check
from src.protocols.runtime.witness.checks.registry import CheckRegistry

logger = logging.getLogger(__name__)


@dataclass
class WitnessObserver:
    """Reads system state via a :class:`CheckRegistry` to produce independent
    :class:`WitnessObservation`.

    Usage (new code)::

        obs = WitnessObserver(registry)
        result = obs.observe()

    Legacy compatibility::

        obs = WitnessObserver.from_legacy(
            dep_paths=(Path("/etc/config.yaml"),),
            required_env_vars=("DB_URL",),
            pidfile_paths=(Path("/run/app.pid"),),
        )
        result = obs.observe()   # same output as old hardcoded observer
    """

    registry: CheckRegistry = field(default_factory=CheckRegistry)
    observation_source: str = "witness_observer"

    def observe(self) -> WitnessObservation:
        """Run all registered checks and produce an independent observation.

        Every check runs every observation — no short-circuiting.  This
        guarantees consistent check coverage for drift detection (WQ-UNI-3119).
        """
        observed_at = datetime.now(timezone.utc).isoformat()
        checks: list[tuple[str, bool]] = []
        reasons: list[str] = []

        for check in self.registry.all():
            passed, detail = check.check()
            checks.append((check.name, passed))
            if not passed:
                reasons.append(detail)

        verdict = GateVerdict.BLOCK if reasons else GateVerdict.PASS

        return WitnessObservation(
            verdict=verdict,
            observed_at=observed_at,
            checks=tuple(checks),
            reasons=tuple(reasons),
            source=self.observation_source,
        )

    @classmethod
    def from_legacy(
        cls,
        dep_paths: tuple[Path, ...] = (),
        required_env_vars: tuple[str, ...] = (),
        pidfile_paths: tuple[Path, ...] = (),
        *,
        observation_source: str = "witness_observer",
    ) -> WitnessObserver:
        """Construct an observer with the three legacy check categories.

        This is the backwards-compatibility shim.  It creates a
        :class:`CheckRegistry` pre-populated with :class:`FilesystemPathCheck`,
        :class:`EnvVarCheck`, and :class:`PidFileCheck` instances.

        The output of ``.observe()`` is identical to the old hardcoded
        ``WitnessObserver(dep_paths=..., required_env_vars=..., pidfile_paths=...)``.
        """
        from src.protocols.runtime.witness.checks.fs import FilesystemPathCheck
        from src.protocols.runtime.witness.checks.env import EnvVarCheck
        from src.protocols.runtime.witness.checks.pid import PidFileCheck

        registry = CheckRegistry()
        for path in dep_paths:
            registry.register(FilesystemPathCheck(str(path)))
        for var in required_env_vars:
            registry.register(EnvVarCheck(var))
        for pidfile in pidfile_paths:
            registry.register(PidFileCheck(str(pidfile)))
        return cls(registry=registry, observation_source=observation_source)
