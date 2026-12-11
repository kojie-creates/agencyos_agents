# coding: utf-8
"""
runtime.compliance.interop — PQC/Hybrid Interoperability Test Harness.

Provides:
  - WQ-UNI-280: PQC/Hybrid Interoperability Protocol Test Harness

Exercises PQC and hybrid-PQC handshakes against counterparties and produces
structured interop evidence bundles for wave orchestrator (WQ-UNI-278) consumption.

Design contract: team/handoffs/WQ-UNI-280_architect_design.md
"""

from __future__ import annotations

from src.protocols.runtime.compliance.interop.schema import (
    SUPPORTED_PROTOCOLS,
    SUPPORTED_ALGORITHMS,
    SUPPORTED_COUNTERPARTY_TYPES,
    PROTOCOL_ALGORITHM_MAP,
    FAILURE_MODES,
    InteropResult,
    InteropEvidenceBundle,
    validate_interop_result_schema,
    validate_evidence_bundle_schema,
    compute_result_hash,
    compute_bundle_hash,
)

from src.protocols.runtime.compliance.interop.pqc_test_harness import (
    PQCInteropTestHarness,
)

__all__ = [
    # Schema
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
    # Harness
    "PQCInteropTestHarness",
]
