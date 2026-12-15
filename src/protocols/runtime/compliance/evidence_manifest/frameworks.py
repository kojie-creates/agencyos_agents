"""Framework registry — WQ-UNI-283.

Maps compliance framework identifiers to their requirement sets.
Each requirement names the artifact kinds / path patterns that satisfy it.

Supported frameworks at launch:
  SOC2_TSC        — Trust Services Criteria (CC / A / AV / C / PI)
  EU_AI_ACT_ART12 — Transparency obligations (Art. 12)
  EU_AI_ACT_ART14 — Human oversight (Art. 14)
  HIPAA           — Security Rule + Privacy Rule key controls
  LGPD            — Lei Geral de Proteção de Dados (BR)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence


@dataclass(frozen=True)
class FrameworkRequirement:
    """Single requirement within a compliance framework."""

    req_id: str
    """Canonical requirement identifier, e.g. 'CC6.1' or 'Art12-a'."""

    title: str
    """Short human-readable description."""

    artifact_kinds: tuple[str, ...]
    """Note kinds and/or filename glob patterns that can satisfy this requirement."""

    staleness_days: int = 90
    """Artifacts older than this are flagged stale. Default: 90 days."""


def _req(req_id: str, title: str, kinds: Sequence[str], staleness_days: int = 90) -> FrameworkRequirement:
    return FrameworkRequirement(
        req_id=req_id,
        title=title,
        artifact_kinds=tuple(kinds),
        staleness_days=staleness_days,
    )


# ---------------------------------------------------------------------------
# SOC 2 TSC
# ---------------------------------------------------------------------------
SOC2_TSC_REQUIREMENTS: list[FrameworkRequirement] = [
    _req("CC1.1", "Control Environment — COSO principles", ["audit", "rtk_audit"]),
    _req("CC1.2", "Board oversight of controls", ["audit", "rtk_audit"]),
    _req("CC2.1", "Communication of internal control information", ["audit", "qa_audit"]),
    _req("CC3.1", "Risk assessment process", ["audit", "rtk_audit"]),
    _req("CC4.1", "Monitoring activities", ["qa_audit", "rtk_audit"]),
    _req("CC5.1", "Control selection and development", ["audit", "qa_audit"]),
    _req("CC6.1", "Logical access controls", ["audit", "rtk_audit"]),
    _req("CC6.2", "Prior to issuing system credentials", ["audit"]),
    _req("CC6.3", "Role-based access", ["audit", "rtk_audit"]),
    _req("CC7.1", "System monitoring", ["qa_audit", "rtk_audit"]),
    _req("CC7.2", "Evaluation of security events", ["qa_audit", "rtk_audit"]),
    _req("CC8.1", "Change management", ["audit", "qa_audit"]),
    _req("CC9.1", "Risk mitigation", ["rtk_audit"]),
    _req("A1.1", "Availability commitments", ["rtk_audit"]),
    _req("C1.1", "Confidentiality policy", ["audit"]),
    _req("PI1.1", "Processing integrity", ["audit", "qa_audit"]),
]

# ---------------------------------------------------------------------------
# EU AI Act Art. 12 — Transparency
# ---------------------------------------------------------------------------
EU_AI_ACT_ART12_REQUIREMENTS: list[FrameworkRequirement] = [
    _req("Art12-a", "Technical documentation — system description", ["audit", "rtk_audit"]),
    _req("Art12-b", "Design specifications and training data", ["audit"]),
    _req("Art12-c", "Validation and testing procedures", ["qa_audit", "audit"]),
    _req("Art12-d", "Performance metrics achieved", ["qa_audit", "rtk_audit"]),
    _req("Art12-e", "Monitoring, functioning and control measures", ["rtk_audit"]),
    _req("Art12-f", "Foreseeable unintended outcomes", ["audit", "rtk_audit"]),
]

# ---------------------------------------------------------------------------
# EU AI Act Art. 14 — Human Oversight
# ---------------------------------------------------------------------------
EU_AI_ACT_ART14_REQUIREMENTS: list[FrameworkRequirement] = [
    _req("Art14-1", "Natural persons can oversee system during use", ["audit", "rtk_audit"]),
    _req("Art14-2", "Override / halt capability", ["audit", "qa_audit"]),
    _req("Art14-3", "Interpretability of outputs", ["audit", "rtk_audit"]),
    _req("Art14-4", "Discriminatory output monitoring", ["qa_audit", "rtk_audit"]),
    _req("Art14-5", "Human-oversight measures in instructions for use", ["audit"]),
]

# ---------------------------------------------------------------------------
# HIPAA Security Rule + Privacy Rule
# ---------------------------------------------------------------------------
HIPAA_REQUIREMENTS: list[FrameworkRequirement] = [
    _req("HIPAA-164.308(a)(1)", "Security management process", ["audit", "rtk_audit"]),
    _req("HIPAA-164.308(a)(3)", "Workforce security", ["audit"]),
    _req("HIPAA-164.308(a)(5)", "Security awareness training", ["audit"]),
    _req("HIPAA-164.310(a)(1)", "Facility access controls", ["rtk_audit"]),
    _req("HIPAA-164.312(a)(1)", "Access control — unique user ID", ["audit", "rtk_audit"]),
    _req("HIPAA-164.312(b)", "Audit controls", ["rtk_audit", "qa_audit"]),
    _req("HIPAA-164.312(d)", "Person authentication", ["audit"]),
    _req("HIPAA-164.312(e)(1)", "Transmission security", ["audit", "rtk_audit"]),
    _req("HIPAA-164.502(a)", "Permitted uses and disclosures", ["audit"]),
    _req("HIPAA-164.514(b)", "De-identification", ["audit", "rtk_audit"]),
]

# ---------------------------------------------------------------------------
# LGPD (Lei Geral de Proteção de Dados — Brazil)
# ---------------------------------------------------------------------------
LGPD_REQUIREMENTS: list[FrameworkRequirement] = [
    _req("LGPD-Art6", "Processing principles (purpose, adequacy, necessity)", ["audit"]),
    _req("LGPD-Art7", "Legal bases for processing", ["audit", "rtk_audit"]),
    _req("LGPD-Art9", "Consent — form and content", ["audit"]),
    _req("LGPD-Art18", "Data subject rights", ["audit", "rtk_audit"]),
    _req("LGPD-Art46", "Security measures", ["rtk_audit", "qa_audit"]),
    _req("LGPD-Art48", "Security incident notification", ["rtk_audit"]),
    _req("LGPD-Art50", "RIPD (data protection impact report)", ["audit", "rtk_audit"]),
]


# ---------------------------------------------------------------------------
# Central registry
# ---------------------------------------------------------------------------
FRAMEWORK_REGISTRY: dict[str, list[FrameworkRequirement]] = {
    "SOC2_TSC": SOC2_TSC_REQUIREMENTS,
    "EU_AI_ACT_ART12": EU_AI_ACT_ART12_REQUIREMENTS,
    "EU_AI_ACT_ART14": EU_AI_ACT_ART14_REQUIREMENTS,
    "HIPAA": HIPAA_REQUIREMENTS,
    "LGPD": LGPD_REQUIREMENTS,
}
