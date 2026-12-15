"""
WQ-UNI-3110 — Sidecar engine→jurisdictions registry.

Per design §9 file 5: Engineering may use a sidecar registry instead of
backfilling `applicable_jurisdictions` on every engine instance. This module
is that sidecar.

Mapping is keyed by `framework_id` (the canonical orchestrator-facing
identifier the tenant config opts into). Values are frozenset[str] of
jurisdiction tags that the framework applies to. The engine selector's
stage 2 intersects this set with the decision's jurisdiction tag.

The registry is ADDITIVE METADATA ONLY. No engine behavior changes.
Frameworks not present in the registry default to "no jurisdiction known"
(empty frozenset), which the selector treats as not-applicable. This keeps
the registry the single source of truth for jurisdiction routing.
"""

from __future__ import annotations

from typing import Mapping


JURISDICTION_REGISTRY: Mapping[str, frozenset[str]] = {
    # EU AI Act family
    "eu_ai_act_art4": frozenset({"EU"}),
    "eu_ai_act_art5": frozenset({"EU"}),
    "eu_ai_act_art6_15": frozenset({"EU"}),
    "eu_ai_act_art9": frozenset({"EU"}),
    "eu_ai_act_art10": frozenset({"EU"}),
    "eu_ai_act_art11": frozenset({"EU"}),
    "eu_ai_act_art12": frozenset({"EU"}),
    "eu_ai_act_art13": frozenset({"EU"}),
    "eu_ai_act_art14": frozenset({"EU"}),
    "eu_ai_act_art15": frozenset({"EU"}),
    "eu_ai_act_art26": frozenset({"EU"}),
    "eu_ai_act_art52": frozenset({"EU"}),
    "eu_ai_act_gpai": frozenset({"EU"}),
    "eu_ai_act_art72": frozenset({"EU"}),
    # GDPR
    "gdpr_art5": frozenset({"EU"}),
    "gdpr_art9": frozenset({"EU"}),
    "gdpr_art13": frozenset({"EU"}),
    "gdpr_art22": frozenset({"EU", "UK"}),
    "gdpr_art25": frozenset({"EU"}),
    "gdpr_art32": frozenset({"EU"}),
    # UK
    "uk_smcr": frozenset({"UK"}),
    "uk_gdpr": frozenset({"UK"}),
    "uk_duaa": frozenset({"UK"}),
    "uk_fca": frozenset({"UK"}),
    "uk_pra": frozenset({"UK"}),
    # Asia-Pacific
    "sg_pdpa": frozenset({"SG"}),
    "sg_mas": frozenset({"SG"}),
    "au_app": frozenset({"AU"}),
    "au_ndb": frozenset({"AU"}),
    "nz_ipps": frozenset({"NZ"}),
    # Americas
    "ccpa": frozenset({"US-CA"}),
    "lgpd_art20": frozenset({"BR"}),
    "lgpd_art33": frozenset({"BR"}),
    "pipeda": frozenset({"CA"}),
    # Sector
    "hipaa": frozenset({"US"}),
    "fda_samd": frozenset({"US"}),
    "ftc_section5": frozenset({"US"}),
    "eidas": frozenset({"EU"}),
}


def jurisdictions_for(framework_id: str) -> frozenset[str]:
    """Return the registered jurisdiction set for a framework_id.

    Unknown framework_id returns empty frozenset (selector treats as
    not-applicable; the orchestrator never silently runs an engine with
    unknown jurisdiction).
    """
    return JURISDICTION_REGISTRY.get(framework_id, frozenset())
