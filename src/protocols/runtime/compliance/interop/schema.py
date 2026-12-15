# coding: utf-8
"""
Interoperability Schema — WQ-UNI-280.

Dataclasses for PQC/Hybrid interoperability test results:
  - InteropResult   — single handshake test result
  - InteropEvidenceBundle — full wave sweep evidence bundle

Design contract: team/handoffs/WQ-UNI-280_architect_design.md
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Protocol / algorithm constants
# ---------------------------------------------------------------------------

SUPPORTED_PROTOCOLS: frozenset[str] = frozenset({
    "TLS 1.3",
    "SSH 2.0",
    "PKI/X.509",
})

SUPPORTED_ALGORITHMS: frozenset[str] = frozenset({
    "ML-KEM-768",
    "ML-DSA-44",
    "hybrid(TLS+AESGCM)",
    "ECDHE-P256",  # classical fallback
})

SUPPORTED_COUNTERPARTY_TYPES: frozenset[str] = frozenset({
    "internal",
    "external",
})

PROTOCOL_ALGORITHM_MAP: Dict[str, Tuple[str, ...]] = {
    "TLS 1.3": ("ML-KEM-768", "hybrid(TLS+AESGCM)", "ECDHE-P256"),
    "SSH 2.0": ("ML-KEM-768", "ECDHE-P256"),
    "PKI/X.509": ("ML-DSA-44",),
}


# ---------------------------------------------------------------------------
# Failure mode constants
# ---------------------------------------------------------------------------

FAILURE_MODES: frozenset[str] = frozenset({
    "handshake_timeout",
    "version_mismatch",
    "algorithm_mismatch",
    "cbom_mismatch",
    "network_error",
    "certificate_expired",
    "unauthorized",
})


# ---------------------------------------------------------------------------
# InteropResult — per contract §Core Interface
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class InteropResult:
    """
    Result of a single PQC/hybrid handshake test against a counterparty.

    Fields (per contract §Core Interface):
        counterparty        — Counterparty identifier (e.g. "openSsl-3.3.0", "cloudflare")
        protocol            — Protocol tested (e.g. "TLS 1.3", "SSH 2.0", "PKI/X.509")
        algorithm           — Algorithm tested (e.g. "ML-KEM-768", "hybrid(TLS+AESGCM)")
        fallback_exercised  — True if a fallback path was taken
        fallback_path       — Fallback algorithm used if fallback_exercised is True
        latency_ms          — Handshake latency in milliseconds
        failure_mode        — Failure type if handshake failed; None if passed
        timestamp           — ISO8601 UTC when test ran
        evidence_ref        — Path to evidence artifact for this result

    Invariants:
        - If failure_mode is not None, the handshake did not succeed.
        - If fallback_exercised is True, fallback_path must be non-empty.
    """

    counterparty: str
    protocol: str
    algorithm: str
    fallback_exercised: bool
    fallback_path: Optional[str]
    latency_ms: float
    failure_mode: Optional[str]
    timestamp: str
    evidence_ref: str

    def __post_init__(self) -> None:
        """Validate invariants."""
        if self.fallback_exercised and not self.fallback_path:
            raise ValueError(
                "fallback_exercised=True requires fallback_path to be non-empty"
            )
        if self.failure_mode and self.failure_mode not in FAILURE_MODES:
            raise ValueError(
                f"failure_mode {self.failure_mode!r} is not in known failure modes: "
                f"{sorted(FAILURE_MODES)}"
            )
        if self.latency_ms < 0:
            raise ValueError(f"latency_ms must be non-negative; got {self.latency_ms}")

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "counterparty": self.counterparty,
            "protocol": self.protocol,
            "algorithm": self.algorithm,
            "fallback_exercised": self.fallback_exercised,
            "fallback_path": self.fallback_path,
            "latency_ms": self.latency_ms,
            "failure_mode": self.failure_mode,
            "timestamp": self.timestamp,
            "evidence_ref": self.evidence_ref,
        }


# ---------------------------------------------------------------------------
# InteropEvidenceBundle — per contract §Core Interface
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class InteropEvidenceBundle:
    """
    Full interoperability sweep evidence bundle for a wave.

    Produced by PQCInteropTestHarness.run_sweep() and consumed by the
    wave orchestrator (WQ-UNI-278) to determine wave closure.

    Fields (per contract §Core Interface):
        wave_id     — Wave identifier this bundle was generated for
        generated_at — ISO8601 UTC when the bundle was generated
        results     — List of individual InteropResult records
        summary     — Dict with "total", "passed", "failed" counts
        enforcement_signal — True if any result shows a downgrade from PQC
                           (blocks wave closure per WQ-UNI-278)

    Invariants:
        - len(results) == summary["total"]
        - summary["passed"] + summary["failed"] == summary["total"]
        - All results belong to the same wave_id
    """

    wave_id: str
    generated_at: str
    results: Tuple[InteropResult, ...]
    summary: Dict[str, int]
    enforcement_signal: bool = False

    def __post_init__(self) -> None:
        """Validate bundle invariants."""
        total = len(self.results)
        if self.summary.get("total", total) != total:
            raise ValueError(
                f"summary['total'] ({self.summary.get('total')}) != len(results) ({total})"
            )
        passed = self.summary.get("passed", 0)
        failed = self.summary.get("failed", 0)
        if passed + failed != total:
            raise ValueError(
                f"summary['passed'] ({passed}) + summary['failed'] ({failed}) "
                f"!= summary['total'] ({total})"
            )

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "wave_id": self.wave_id,
            "generated_at": self.generated_at,
            "results": [r.to_dict() for r in self.results],
            "summary": dict(self.summary),
            "enforcement_signal": self.enforcement_signal,
        }

    def to_json(self) -> str:
        """Serialize to JSON string with deterministic key ordering."""
        return json.dumps(self.to_dict(), sort_keys=True, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Schema validation helpers
# ---------------------------------------------------------------------------

def validate_interop_result_schema(data: dict) -> List[str]:
    """
    Validate a dict against InteropResult schema.

    Returns a list of validation error messages (empty if valid).
    """
    errors: List[str] = []
    required_fields = {
        "counterparty", "protocol", "algorithm", "fallback_exercised",
        "fallback_path", "latency_ms", "failure_mode", "timestamp", "evidence_ref",
    }
    for field_name in required_fields:
        if field_name not in data:
            errors.append(f"missing required field: {field_name}")

    if not errors:
        # Check types
        if not isinstance(data.get("counterparty"), str):
            errors.append("counterparty must be a string")
        if not isinstance(data.get("protocol"), str):
            errors.append("protocol must be a string")
        if not isinstance(data.get("algorithm"), str):
            errors.append("algorithm must be a string")
        if not isinstance(data.get("fallback_exercised"), bool):
            errors.append("fallback_exercised must be a bool")
        if data.get("fallback_exercised") and not isinstance(data.get("fallback_path"), str):
            errors.append("fallback_exercised=True requires fallback_path to be a string")
        if not isinstance(data.get("latency_ms"), (int, float)):
            errors.append("latency_ms must be a number")
        elif data["latency_ms"] < 0:
            errors.append("latency_ms must be non-negative")
        if data.get("failure_mode") is not None and not isinstance(data.get("failure_mode"), str):
            errors.append("failure_mode must be a string or null")
        if not isinstance(data.get("timestamp"), str):
            errors.append("timestamp must be a string")
        if not isinstance(data.get("evidence_ref"), str):
            errors.append("evidence_ref must be a string")

    return errors


def validate_evidence_bundle_schema(data: dict) -> List[str]:
    """
    Validate a dict against InteropEvidenceBundle schema.

    Returns a list of validation error messages (empty if valid).
    """
    errors: List[str] = []
    required_fields = {"wave_id", "generated_at", "results", "summary"}
    for field_name in required_fields:
        if field_name not in data:
            errors.append(f"missing required field: {field_name}")

    if not errors:
        if not isinstance(data.get("wave_id"), str):
            errors.append("wave_id must be a string")
        if not isinstance(data.get("generated_at"), str):
            errors.append("generated_at must be a string")
        if not isinstance(data.get("results"), list):
            errors.append("results must be a list")
        else:
            for i, result in enumerate(data["results"]):
                result_errors = validate_interop_result_schema(result)
                for err in result_errors:
                    errors.append(f"results[{i}]: {err}")
        if not isinstance(data.get("summary"), dict):
            errors.append("summary must be a dict")
        else:
            summary = data["summary"]
            for key in ("total", "passed", "failed"):
                if key not in summary:
                    errors.append(f"summary missing required key: {key}")
                elif not isinstance(summary[key], int):
                    errors.append(f"summary[{key}] must be an int")
            total = summary.get("total", -1)
            passed = summary.get("passed", -1)
            failed = summary.get("failed", -1)
            if total >= 0 and passed >= 0 and failed >= 0:
                if passed + failed != total:
                    errors.append(
                        f"summary['passed'] ({passed}) + summary['failed'] ({failed}) "
                        f"!= summary['total'] ({total})"
                    )

    return errors


def compute_result_hash(result: InteropResult) -> str:
    """
    Compute a deterministic SHA256 hash for an InteropResult.

    Used for evidence deduplication and tamper evidence.
    """
    canonical = json.dumps(result.to_dict(), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def compute_bundle_hash(bundle: InteropEvidenceBundle) -> str:
    """
    Compute a deterministic SHA256 hash for an InteropEvidenceBundle.

    Used for tamper evidence at the bundle level.
    """
    canonical = bundle.to_json()
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Public exports
# ---------------------------------------------------------------------------

__all__ = [
    "SUPPORTED_PROTOCOLS",
    "SUPPORTED_ALGORITHMS",
    "SUPPORTED_COUNTERPARTY_TYPES",
    "PROTOCOL_ALGORITHM_MAP",
    "FAILURE_MODES",
    "InteropResult",
    "InteropEvidenceBundle",
    "validate_interop_result_schema",
    "validate_evidence_bundle_schema",
    "compute_result_hash",
    "compute_bundle_hash",
]
