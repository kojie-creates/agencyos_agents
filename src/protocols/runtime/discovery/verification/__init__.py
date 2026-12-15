"""Finding-Verification Gate (WQ-HARNESS-03) — public surface.

Every AI-reasoned harness finding passes verify_finding() before it may
enter a report. See gate.py for the contract.
"""
from src.protocols.runtime.discovery.verification.gate import (
    EvidenceRef,
    Finding,
    Resolver,
    TriageResult,
    VerificationResult,
    VerificationVerdict,
    triage_findings,
    verify_finding,
)

__all__ = [
    "EvidenceRef",
    "Finding",
    "Resolver",
    "TriageResult",
    "VerificationResult",
    "VerificationVerdict",
    "triage_findings",
    "verify_finding",
]
