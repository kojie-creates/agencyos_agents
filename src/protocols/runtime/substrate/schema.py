from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class SubstrateManifest:
    source_channel: str
    source_id: str
    submitted_at: str
    checksum_sha256: str | None = None
    schema_version: str = "1.0"


class GateVerdict(str, enum.Enum):
    PASS = "pass"
    BLOCK = "block"
    FLAG = "flag"


@dataclass(frozen=True)
class StageResult:
    stage: str
    passed: bool
    detail: str
    context: dict = field(default_factory=dict)


@dataclass(frozen=True)
class IntegrityReport:
    verdict: GateVerdict
    stage_results: tuple[StageResult, ...]
    blocked_at: str | None
    evaluated_at: str
    manifest: SubstrateManifest
    witness_event_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "verdict": self.verdict.value,
            "stage_results": [
                {
                    "stage": sr.stage,
                    "passed": sr.passed,
                    "detail": sr.detail,
                    "context": dict(sr.context),
                }
                for sr in self.stage_results
            ],
            "blocked_at": self.blocked_at,
            "evaluated_at": self.evaluated_at,
            "manifest": {
                "source_channel": self.manifest.source_channel,
                "source_id": self.manifest.source_id,
                "submitted_at": self.manifest.submitted_at,
                "checksum_sha256": self.manifest.checksum_sha256,
                "schema_version": self.manifest.schema_version,
            },
        }
        if self.witness_event_id is not None:
            d["witness_event_id"] = self.witness_event_id
        return d


class SubstrateIntegrityError(Exception):
    """Raised when substrate integrity check produces a BLOCK verdict.

    Carries the IntegrityReport for downstream escalation.
    """

    def __init__(self, message: str, report: IntegrityReport) -> None:
        super().__init__(message)
        self.report = report


@dataclass(frozen=True)
class EpistemicContext:
    """How the data was obtained — provenance metadata for epistemic checks."""

    observation_timestamp: str
    observation_system: str
    provenance_chain: tuple[dict[str, str], ...] = ()
    observation_log_ref: str | None = None


@dataclass(frozen=True)
class SourceVerificationResult:
    """Result of verifying a source's identity and accessibility."""

    verified: bool
    detail: str
    source_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class IntegrityToken:
    """Token issued when substrate passes L1 integrity verification.

    Presented to downstream consumers (field-ID mapper, EVF) as proof
    of integrity verification.
    """

    token_id: str
    manifest_hash: str
    verdict: GateVerdict
    issued_at: str
    expires_at: str


@dataclass(frozen=True)
class WitnessObservation:
    """Independent observation by Witness, not derived from gate output.

    Produced by WitnessObserver.observe(). Gate consumes this at evaluate()
    time. BLOCK verdict overrides any gate PASS — Witness must independently
    verify system state before execution proceeds.
    """
    verdict: GateVerdict
    observed_at: str
    checks: tuple[tuple[str, bool], ...] = ()
    reasons: tuple[str, ...] = ()
    source: str = "witness_observer"


@dataclass(frozen=True)
class SubstrateIntegrityRequest:
    """Input to the L1 substrate integrity gate."""

    manifest: SubstrateManifest
    system_id: str
    schema_id: str
    payload: dict[str, Any]
    epistemic_context: EpistemicContext | None = None


@dataclass(frozen=True)
class SubstrateIntegrityResult:
    """Output from the L1 substrate integrity gate."""

    verdict: GateVerdict
    stage_results: tuple[StageResult, ...]
    blocked_at: str | None
    evaluated_at: str
    manifest: SubstrateManifest
    integrity_token: IntegrityToken | None = None
