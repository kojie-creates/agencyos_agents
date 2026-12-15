"""
WQ-UNI-3083 — FedRAMP NIST SP 800-53 rev5 Control Catalogue.

Provides a representative set of NIST SP 800-53 rev5 controls across all 20
control families, with FedRAMP Low / Moderate / High baseline membership.

The full NIST SP 800-53 rev5 catalogue contains ~400+ controls and control
enhancements. This module defines a representative subset (~27 controls,
at least one per family) sufficient for cross-reference validation and
FedRAMP assessment engine testing.

To expand to the full catalogue, add entries to _FEDRAMP_CONTROLS following
the same structure, then update _LOW_BASELINE_IDS, _MODERATE_BASELINE_IDS,
and _HIGH_BASELINE_IDS tuples accordingly.

Baseline membership rules:
  - Low baseline controls are a subset of Moderate.
  - Moderate baseline controls are a subset of High.
  - Each baseline is a superset of lower baselines.
"""

from __future__ import annotations

from typing import Dict, FrozenSet, Tuple

from src.protocols.runtime.compliance.fedramp.schema import FedRAMPControl, FedRAMPControlFamily

# ---------------------------------------------------------------------------
# Representative NIST SP 800-53 rev5 control catalogue
# ---------------------------------------------------------------------------

_FEDRAMP_CONTROLS: Dict[str, FedRAMPControl] = {
    # =========================================================================
    # AC — Access Control (2 controls)
    # =========================================================================
    "AC-1": FedRAMPControl(
        control_id="AC-1",
        family=FedRAMPControlFamily.AC,
        title="Access Control Policy and Procedures",
        description="Develop, document, and disseminate an access control policy and procedures.",
        baseline_low=True,
        baseline_moderate=True,
        baseline_high=True,
        fedramp_enhancement=False,
    ),
    "AC-2": FedRAMPControl(
        control_id="AC-2",
        family=FedRAMPControlFamily.AC,
        title="Account Management",
        description="Manage identification, credentials, and authorizations for system accounts.",
        baseline_low=True,
        baseline_moderate=True,
        baseline_high=True,
        fedramp_enhancement=True,
        enhancement_notes="FedRAMP requires account review every 90 days.",
    ),
    "AC-6": FedRAMPControl(
        control_id="AC-6",
        family=FedRAMPControlFamily.AC,
        title="Least Privilege",
        description="Employ the principle of least privilege for user and privileged accounts.",
        baseline_low=False,
        baseline_moderate=True,
        baseline_high=True,
    ),
    # =========================================================================
    # AT — Awareness and Training (1 control)
    # =========================================================================
    "AT-1": FedRAMPControl(
        control_id="AT-1",
        family=FedRAMPControlFamily.AT,
        title="Awareness and Training Policy and Procedures",
        description="Develop and disseminate a security awareness and training policy.",
        baseline_low=True,
        baseline_moderate=True,
        baseline_high=True,
    ),
    # =========================================================================
    # AU — Audit and Accountability (2 controls)
    # =========================================================================
    "AU-1": FedRAMPControl(
        control_id="AU-1",
        family=FedRAMPControlFamily.AU,
        title="Audit and Accountability Policy and Procedures",
        description="Develop and disseminate an audit and accountability policy.",
        baseline_low=True,
        baseline_moderate=True,
        baseline_high=True,
    ),
    "AU-2": FedRAMPControl(
        control_id="AU-2",
        family=FedRAMPControlFamily.AU,
        title="Audit Events",
        description="Identify auditable events and coordinate audit logging across the system.",
        baseline_low=True,
        baseline_moderate=True,
        baseline_high=True,
        fedramp_enhancement=True,
        enhancement_notes="FedRAMP requires specific event types logged for CSP environments.",
    ),
    # =========================================================================
    # CA — Assessment, Authorization, and Monitoring (1 control)
    # =========================================================================
    "CA-2": FedRAMPControl(
        control_id="CA-2",
        family=FedRAMPControlFamily.CA,
        title="Control Assessments",
        description="Assess controls in the system and its environment of operation.",
        baseline_low=True,
        baseline_moderate=True,
        baseline_high=True,
        fedramp_enhancement=True,
        enhancement_notes="FedRAMP requires 3PAO assessment, not just self-assessment.",
    ),
    # =========================================================================
    # CM — Configuration Management (2 controls)
    # =========================================================================
    "CM-1": FedRAMPControl(
        control_id="CM-1",
        family=FedRAMPControlFamily.CM,
        title="Configuration Management Policy and Procedures",
        description="Develop and disseminate a configuration management policy.",
        baseline_low=True,
        baseline_moderate=True,
        baseline_high=True,
    ),
    "CM-2": FedRAMPControl(
        control_id="CM-2",
        family=FedRAMPControlFamily.CM,
        title="Baseline Configuration",
        description="Develop and maintain a baseline configuration of the system.",
        baseline_low=True,
        baseline_moderate=True,
        baseline_high=True,
    ),
    "CM-7": FedRAMPControl(
        control_id="CM-7",
        family=FedRAMPControlFamily.CM,
        title="Least Functionality",
        description="Configure systems to provide only essential capabilities.",
        baseline_low=False,
        baseline_moderate=True,
        baseline_high=True,
    ),
    # =========================================================================
    # CP — Contingency Planning (1 control)
    # =========================================================================
    "CP-1": FedRAMPControl(
        control_id="CP-1",
        family=FedRAMPControlFamily.CP,
        title="Contingency Planning Policy and Procedures",
        description="Develop and disseminate a contingency planning policy.",
        baseline_low=True,
        baseline_moderate=True,
        baseline_high=True,
    ),
    # =========================================================================
    # IA — Identification and Authentication (2 controls)
    # =========================================================================
    "IA-1": FedRAMPControl(
        control_id="IA-1",
        family=FedRAMPControlFamily.IA,
        title="Identification and Authentication Policy and Procedures",
        description="Develop and disseminate an identification and authentication policy.",
        baseline_low=True,
        baseline_moderate=True,
        baseline_high=True,
    ),
    "IA-2": FedRAMPControl(
        control_id="IA-2",
        family=FedRAMPControlFamily.IA,
        title="Identification and Authentication (Organizational Users)",
        description="Uniquely identify and authenticate organizational users.",
        baseline_low=True,
        baseline_moderate=True,
        baseline_high=True,
    ),
    # =========================================================================
    # IR — Incident Response (1 control)
    # =========================================================================
    "IR-1": FedRAMPControl(
        control_id="IR-1",
        family=FedRAMPControlFamily.IR,
        title="Incident Response Policy and Procedures",
        description="Develop and disseminate an incident response policy.",
        baseline_low=True,
        baseline_moderate=True,
        baseline_high=True,
    ),
    # =========================================================================
    # MA — Maintenance (1 control)
    # =========================================================================
    "MA-1": FedRAMPControl(
        control_id="MA-1",
        family=FedRAMPControlFamily.MA,
        title="System Maintenance Policy and Procedures",
        description="Develop and disseminate a system maintenance policy.",
        baseline_low=False,
        baseline_moderate=True,
        baseline_high=True,
    ),
    # =========================================================================
    # MP — Media Protection (1 control)
    # =========================================================================
    "MP-1": FedRAMPControl(
        control_id="MP-1",
        family=FedRAMPControlFamily.MP,
        title="Media Protection Policy and Procedures",
        description="Develop and disseminate a media protection policy.",
        baseline_low=True,
        baseline_moderate=True,
        baseline_high=True,
    ),
    # =========================================================================
    # PE — Physical and Environmental Protection (1 control)
    # =========================================================================
    "PE-1": FedRAMPControl(
        control_id="PE-1",
        family=FedRAMPControlFamily.PE,
        title="Physical and Environmental Protection Policy and Procedures",
        description="Develop and disseminate a physical and environmental protection policy.",
        baseline_low=True,
        baseline_moderate=True,
        baseline_high=True,
    ),
    # =========================================================================
    # PL — Planning (1 control)
    # =========================================================================
    "PL-1": FedRAMPControl(
        control_id="PL-1",
        family=FedRAMPControlFamily.PL,
        title="Security Planning Policy and Procedures",
        description="Develop and disseminate a security planning policy.",
        baseline_low=True,
        baseline_moderate=True,
        baseline_high=True,
    ),
    # =========================================================================
    # PM — Program Management (1 control)
    # =========================================================================
    "PM-1": FedRAMPControl(
        control_id="PM-1",
        family=FedRAMPControlFamily.PM,
        title="Information Security Program Plan",
        description="Develop and disseminate an information security program plan.",
        baseline_low=False,
        baseline_moderate=False,
        baseline_high=True,
    ),
    # =========================================================================
    # PS — Personnel Security (1 control)
    # =========================================================================
    "PS-1": FedRAMPControl(
        control_id="PS-1",
        family=FedRAMPControlFamily.PS,
        title="Personnel Security Policy and Procedures",
        description="Develop and disseminate a personnel security policy.",
        baseline_low=False,
        baseline_moderate=True,
        baseline_high=True,
    ),
    # =========================================================================
    # PT — PII Processing and Transparency (1 control)
    # =========================================================================
    "PT-1": FedRAMPControl(
        control_id="PT-1",
        family=FedRAMPControlFamily.PT,
        title="PII Processing and Transparency Policy and Procedures",
        description="Develop and disseminate a policy for processing personally identifiable information.",
        baseline_low=False,
        baseline_moderate=False,
        baseline_high=True,
    ),
    # =========================================================================
    # RA — Risk Assessment (1 control)
    # =========================================================================
    "RA-1": FedRAMPControl(
        control_id="RA-1",
        family=FedRAMPControlFamily.RA,
        title="Risk Assessment Policy and Procedures",
        description="Develop and disseminate a risk assessment policy.",
        baseline_low=True,
        baseline_moderate=True,
        baseline_high=True,
    ),
    # =========================================================================
    # SA — System and Services Acquisition (1 control)
    # =========================================================================
    "SA-1": FedRAMPControl(
        control_id="SA-1",
        family=FedRAMPControlFamily.SA,
        title="System and Services Acquisition Policy and Procedures",
        description="Develop and disseminate a system and services acquisition policy.",
        baseline_low=False,
        baseline_moderate=True,
        baseline_high=True,
    ),
    # =========================================================================
    # SC — System and Communications Protection (2 controls)
    # =========================================================================
    "SC-1": FedRAMPControl(
        control_id="SC-1",
        family=FedRAMPControlFamily.SC,
        title="System and Communications Protection Policy and Procedures",
        description="Develop and disseminate a system and communications protection policy.",
        baseline_low=True,
        baseline_moderate=True,
        baseline_high=True,
    ),
    "SC-8": FedRAMPControl(
        control_id="SC-8",
        family=FedRAMPControlFamily.SC,
        title="Transmission Confidentiality and Integrity",
        description="Protect the confidentiality and integrity of transmitted information.",
        baseline_low=True,
        baseline_moderate=True,
        baseline_high=True,
    ),
    # =========================================================================
    # SI — System and Information Integrity (2 controls)
    # =========================================================================
    "SI-1": FedRAMPControl(
        control_id="SI-1",
        family=FedRAMPControlFamily.SI,
        title="System and Information Integrity Policy and Procedures",
        description="Develop and disseminate a system and information integrity policy.",
        baseline_low=True,
        baseline_moderate=True,
        baseline_high=True,
    ),
    "SI-2": FedRAMPControl(
        control_id="SI-2",
        family=FedRAMPControlFamily.SI,
        title="Flaw Remediation",
        description="Identify, report, and correct system flaws in a timely manner.",
        baseline_low=True,
        baseline_moderate=True,
        baseline_high=True,
    ),
    # =========================================================================
    # SR — Supply Chain Risk Management (1 control)
    # =========================================================================
    "SR-1": FedRAMPControl(
        control_id="SR-1",
        family=FedRAMPControlFamily.SR,
        title="Supply Chain Risk Management Policy and Procedures",
        description="Develop and disseminate a supply chain risk management policy.",
        baseline_low=False,
        baseline_moderate=False,
        baseline_high=True,
    ),
}


# ---------------------------------------------------------------------------
# Baseline membership (control_id lists)
# ---------------------------------------------------------------------------
# These lists define which controls belong to each FedRAMP baseline.
# Low is subset of Moderate is subset of High.

_LOW_BASELINE_IDS: Tuple[str, ...] = tuple(
    ctrl.control_id
    for ctrl in _FEDRAMP_CONTROLS.values()
    if ctrl.baseline_low
)

_MODERATE_BASELINE_IDS: Tuple[str, ...] = tuple(
    ctrl.control_id
    for ctrl in _FEDRAMP_CONTROLS.values()
    if ctrl.baseline_moderate
)

_HIGH_BASELINE_IDS: Tuple[str, ...] = tuple(
    ctrl.control_id
    for ctrl in _FEDRAMP_CONTROLS.values()
    if ctrl.baseline_high
)

# ---------------------------------------------------------------------------
# FedRAMP+ enhancement overlay
# ---------------------------------------------------------------------------
# Controls where FedRAMP adds parameterization beyond the NIST baseline.

FEDRAMP_ENHANCEMENTS: Dict[str, str] = {
    ctrl.control_id: ctrl.enhancement_notes
    for ctrl in _FEDRAMP_CONTROLS.values()
    if ctrl.fedramp_enhancement
}

# ---------------------------------------------------------------------------
# Accessors
# ---------------------------------------------------------------------------

CONTROLS_BY_ID: Dict[str, FedRAMPControl] = dict(_FEDRAMP_CONTROLS)


def get_control(control_id: str) -> FedRAMPControl:
    """
    Look up a control by its NIST SP 800-53 control_id.

    Args:
        control_id: NIST SP 800-53 control identifier (e.g. "AC-1", "AU-2").

    Returns:
        The matching FedRAMPControl.

    Raises:
        KeyError: If control_id is not in the catalogue.
    """
    if control_id not in CONTROLS_BY_ID:
        raise KeyError(
            f"Unknown FedRAMP/NIST control_id: {control_id!r}. "
            f"Known controls: {sorted(CONTROLS_BY_ID.keys())}"
        )
    return CONTROLS_BY_ID[control_id]


def get_controls_for_baseline(
    baseline: str,
) -> Tuple[FedRAMPControl, ...]:
    """
    Get all controls belonging to a given FedRAMP baseline.

    Args:
        baseline: One of "low", "moderate", "high".

    Returns:
        Tuple of FedRAMPControl entries in the baseline.

    Raises:
        ValueError: If baseline is not a recognised value.
    """
    baseline_lower = baseline.lower()
    if baseline_lower == "low":
        ids = _LOW_BASELINE_IDS
    elif baseline_lower == "moderate":
        ids = _MODERATE_BASELINE_IDS
    elif baseline_lower == "high":
        ids = _HIGH_BASELINE_IDS
    else:
        raise ValueError(
            f"Unknown baseline: {baseline!r}. Must be one of: low, moderate, high."
        )
    return tuple(CONTROLS_BY_ID[cid] for cid in ids)


def get_control_families() -> FrozenSet[FedRAMPControlFamily]:
    """Return the set of all control families present in the catalogue."""
    return frozenset(ctrl.family for ctrl in _FEDRAMP_CONTROLS.values())


def get_controls_by_family(
    family: FedRAMPControlFamily,
) -> Tuple[FedRAMPControl, ...]:
    """Get all controls belonging to a specific control family."""
    return tuple(
        ctrl for ctrl in _FEDRAMP_CONTROLS.values() if ctrl.family == family
    )


__all__ = [
    "FEDRAMP_ENHANCEMENTS",
    "CONTROLS_BY_ID",
    "get_control",
    "get_controls_for_baseline",
    "get_control_families",
    "get_controls_by_family",
    "_LOW_BASELINE_IDS",
    "_MODERATE_BASELINE_IDS",
    "_HIGH_BASELINE_IDS",
]
