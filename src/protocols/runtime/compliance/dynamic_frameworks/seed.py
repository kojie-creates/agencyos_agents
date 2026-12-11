"""Seed dynamic_framework tables from existing static framework metadata.

Usage:
    python -c "from src.protocols.runtime.compliance.dynamic_frameworks.seed import seed_from_static; from src.protocols.runtime.compliance.dynamic_frameworks.factory import get_framework_store; r = seed_from_static(get_framework_store()); print(r)"
"""
from src.protocols.runtime.compliance.dynamic_frameworks.interfaces import FrameworkStore
from src.protocols.runtime.compliance.frameworks.schema import ComplianceFramework


def _normalize_controls(raw: dict) -> dict[str, tuple[str, str, str]]:
    """Normalize control entries to a uniform {article_ref: (ctrl_id, desc, relevance)} format.

    Two formats exist across static data sources:

    - Tuple format (GDPR, ISO 27001, PCI DSS)::
        {"Art 32(1)(a)": ("pseudonymisation", "description text", True)}

    - Dict format (CCPA)::
        {"1798.100": {"internal_control_id": "UCL-042a", "title": "...", "description": "...", "status": "...", "art32_relevance": False}}

    This function detects the format and converts dict-format entries to the
    uniform tuple format.
    """
    normalized = {}
    for ref, val in raw.items():
        if isinstance(val, dict):
            # Dict format: extract fields needed for article creation
            ctrl_id = val.get("internal_control_id", "")
            desc = val.get("description", "") or val.get("title", "")
            relevance = str(val.get("art32_relevance", False))
            normalized[ref] = (ctrl_id, desc, relevance)
        else:
            # Tuple format: passthrough
            normalized[ref] = val
    return normalized


def seed_from_static(store: FrameworkStore, org_id: str = "default") -> dict[str, int]:
    """Insert all Phase 1 frameworks + their articles into dynamic tables.

    Skips frameworks already seeded (idempotent).
    Returns dict of framework_id -> article count.
    """
    from src.protocols.runtime.compliance.frameworks.gdpr.article_32 import GDPR_ART32_CONTROLS
    from src.protocols.runtime.compliance.frameworks.iso_27001.controls import ISO_27001_CONTROLS
    from src.protocols.runtime.compliance.frameworks.pci_dss.controls import PCI_DSS_CONTROLS
    from src.protocols.runtime.compliance.frameworks.ccpa.controls import CCPA_CONTROLS

    FRAMEWORK_META = {
        ComplianceFramework.ISO_27001.value:  {"name": "ISO 27001", "jurisdiction": "GLOBAL"},
        ComplianceFramework.PCI_DSS.value:    {"name": "PCI DSS", "jurisdiction": "GLOBAL"},
        ComplianceFramework.EU_GDPR.value:    {"name": "EU General Data Protection Regulation", "jurisdiction": "EU"},
        ComplianceFramework.CCPA.value:       {"name": "California Consumer Privacy Act", "jurisdiction": "US-CA"},
    }

    CONTROL_DICT = {
        ComplianceFramework.ISO_27001.value: ISO_27001_CONTROLS,
        ComplianceFramework.PCI_DSS.value: PCI_DSS_CONTROLS,
        ComplianceFramework.EU_GDPR.value: GDPR_ART32_CONTROLS,
        ComplianceFramework.CCPA.value: CCPA_CONTROLS,
    }

    results = {}
    for fw_id, meta in FRAMEWORK_META.items():
        existing = store.get_framework(org_id, fw_id)
        if existing:
            results[fw_id] = 0
            continue

        store.create_framework(
            org_id, fw_id,
            name=meta["name"],
            jurisdiction=meta["jurisdiction"],
            category="regulation",
        )

        controls = _normalize_controls(CONTROL_DICT.get(fw_id, {}))
        for i, (article_ref, (ctrl_id, desc, _)) in enumerate(controls.items()):
            store.create_article(
                org_id, fw_id,
                article_ref=article_ref,
                title=desc[:200] if desc else ctrl_id,
                body=desc,
                sort_order=(i + 1) * 10,
            )

        results[fw_id] = len(controls)

    return results
