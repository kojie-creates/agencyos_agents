"""Baseline adapter set + idempotent seeder — WQ-UI-113.

The pre-existing `AdapterRegistry` (WQ-UNI-3258) starts empty. The dashboard
Adapters page needs a non-empty list on first load. This module provides a
minimal baseline of integration contracts and an idempotent seeding helper.
"""
from __future__ import annotations

from typing import List

from src.protocols.runtime.adapters.errors import AdapterAlreadyRegistered
from src.protocols.runtime.adapters.registry import AdapterRegistry
from src.protocols.runtime.adapters.schema import (
    AdapterContract,
    AdapterIndustry,
    AuthorityLevel,
    ConsentEvidenceRequirements,
    ConsentLevel,
    IdentityAuthorityRequirements,
    IdentityLevel,
    RuntimeEnforcementMode,
    SourceSystemType,
)

BASELINE_ADAPTERS: List[AdapterContract] = [
    AdapterContract(
        adapter_id="baseline_healthcare_triage",
        name="Healthcare Triage Decision Support",
        version="1.0.0",
        industry=AdapterIndustry.HEALTHCARE,
        source_system_type=SourceSystemType.API,
        supported_action_types=("triage_decision", "escalation_recommendation"),
        input_event_schema={
            "patient_pseudonym_id": "string",
            "clinical_features": "object",
            "requesting_clinician_id": "string",
        },
        identity_authority_requirements=IdentityAuthorityRequirements(
            identity_level=IdentityLevel.VERIFIED,
            authority_level=AuthorityLevel.REGULATORY_VERIFIED,
        ),
        consent_evidence_requirements=ConsentEvidenceRequirements(
            consent_level=ConsentLevel.EXPLICIT_CONSENT,
            evidence_required=True,
            evidence_retention_days=2555,
        ),
        runtime_enforcement_mode=RuntimeEnforcementMode.BLOCKING,
    ),
    AdapterContract(
        adapter_id="baseline_finance_credit_decision",
        name="Finance Credit Decision Pipeline",
        version="1.0.0",
        industry=AdapterIndustry.FINANCE,
        source_system_type=SourceSystemType.EVENT_STREAM,
        supported_action_types=("credit_decision", "limit_change"),
        input_event_schema={
            "applicant_ref": "string",
            "decision_inputs": "object",
            "channel": "string",
        },
        identity_authority_requirements=IdentityAuthorityRequirements(
            identity_level=IdentityLevel.ATTESTED,
            authority_level=AuthorityLevel.THIRD_PARTY_ATTESTED,
        ),
        consent_evidence_requirements=ConsentEvidenceRequirements(
            consent_level=ConsentLevel.OPT_IN,
            evidence_required=True,
            evidence_retention_days=1825,
        ),
        runtime_enforcement_mode=RuntimeEnforcementMode.BLOCKING,
    ),
    AdapterContract(
        adapter_id="baseline_public_sector_benefits",
        name="Public Sector Benefits Eligibility",
        version="1.0.0",
        industry=AdapterIndustry.PUBLIC_SECTOR,
        source_system_type=SourceSystemType.WEBHOOK,
        supported_action_types=("eligibility_determination",),
        input_event_schema={
            "case_id": "string",
            "applicant_attributes": "object",
        },
        identity_authority_requirements=IdentityAuthorityRequirements(
            identity_level=IdentityLevel.VERIFIED,
            authority_level=AuthorityLevel.REGULATORY_VERIFIED,
        ),
        consent_evidence_requirements=ConsentEvidenceRequirements(
            consent_level=ConsentLevel.NOTICE,
            evidence_required=True,
            evidence_retention_days=3650,
        ),
        runtime_enforcement_mode=RuntimeEnforcementMode.ADVISORY,
    ),
]


def ensure_baseline_seeded(registry: AdapterRegistry) -> None:
    """Register every BASELINE_ADAPTERS contract not already in the registry.

    Idempotent: pre-existing adapter_ids are skipped silently.
    """
    for contract in BASELINE_ADAPTERS:
        try:
            registry.register(contract)
        except AdapterAlreadyRegistered:
            continue
