# WQ-UNI-3208
"""
SOC 2 Trust Services Criteria (Common Criteria) — WQ-UNI-3208 Phase 1.

Static catalogue of SOC 2 Common Criteria (CC1–CC9) mapped to the internal
control vocabulary used by ISO 27001 / PCI DSS / GDPR / CCPA mappers.

Cross-reference: see also
`context/governance/rule_framework_mappings_tsc.json` — that auxiliary file
maps rules-engine UCL-### rule_ids onto TSC control_ids; this file maps the
TSC control_ids onto framework-agnostic internal_control_ids. The two
bridges are orthogonal and complementary; do not collapse them.

Out-of-scope for v1: A1.x (Availability), C1.x (Confidentiality),
PI1.x (Processing Integrity), P1.x–P8.x (Privacy). Deferred ticket to follow.
"""

from __future__ import annotations

from typing import Dict, Tuple


# ---------------------------------------------------------------------------
# SOC 2 Common Criteria (CC1–CC9) catalogue
# ---------------------------------------------------------------------------
#
# Key: TSC clause reference (e.g. "CC6.1")
# Value: (internal_control_id, description, art32_relevance)
#
# Art 32-relevance is True when the criterion semantically aligns with
# GDPR Art 32 (Security of processing). SOC 2 is a US-origin framework
# but many CC criteria align directly with Art 32 themes.
# ---------------------------------------------------------------------------

SOC_2_CONTROLS: Dict[str, Tuple[str, str, bool]] = {
    # --- CC1 Control Environment ---
    "CC1.1": (
        "regulatory_compliance",
        "COSO Principle 1 — entity demonstrates commitment to integrity and ethical values.",
        False,
    ),
    "CC1.4": (
        "regulatory_compliance",
        "COSO Principle 4 — entity demonstrates commitment to attract, develop, and retain competent individuals.",
        False,
    ),

    # --- CC2 Communication and Information ---
    "CC2.1": (
        "logging_monitoring",
        "COSO Principle 13 — entity obtains or generates relevant, quality information to support internal control.",
        True,
    ),

    # --- CC3 Risk Assessment ---
    "CC3.2": (
        "vulnerability_management",
        "COSO Principle 7 — entity identifies risks to the achievement of its objectives across the entity.",
        True,
    ),

    # --- CC4 Monitoring Activities ---
    "CC4.1": (
        "logging_monitoring",
        "COSO Principle 16 — entity selects, develops, and performs ongoing/separate evaluations of internal controls.",
        True,
    ),

    # --- CC5 Control Activities ---
    "CC5.2": (
        "change_management",
        "COSO Principle 11 — entity selects and develops general control activities over technology.",
        False,
    ),

    # --- CC6 Logical and Physical Access Controls ---
    "CC6.1": (
        "access_control",
        "Logical access security — entity implements logical access security software, infrastructure, and architectures over protected information assets.",
        True,
    ),
    "CC6.2": (
        "access_control",
        "User registration and authorisation — entity authorises, modifies, or removes access to protected information assets based on roles and least privilege.",
        True,
    ),
    "CC6.3": (
        "access_control",
        "Role-based access — entity authorises access to information assets based on identified roles and segregation of duties.",
        True,
    ),
    "CC6.6": (
        "network_security",
        "External boundary protections — entity implements logical access security measures to protect against threats from sources outside its system boundaries.",
        True,
    ),
    "CC6.7": (
        "encryption_in_transit",
        "Restricted transmission of information — entity restricts the transmission, movement, and removal of information to authorised internal and external users using encryption.",
        True,
    ),
    "CC6.8": (
        "vulnerability_management",
        "Malware/unauthorised software — entity implements controls to prevent or detect and act upon the introduction of unauthorised or malicious software.",
        True,
    ),

    # --- CC7 System Operations ---
    "CC7.1": (
        "vulnerability_management",
        "Detection of configuration drift / vulnerabilities — entity uses detection and monitoring procedures to identify changes to configurations.",
        True,
    ),
    "CC7.2": (
        "logging_monitoring",
        "System monitoring — entity monitors system components for anomalies that are indicative of security events.",
        True,
    ),
    "CC7.3": (
        "incident_response",
        "Security event evaluation — entity evaluates security events to determine whether they constitute a security incident.",
        True,
    ),
    "CC7.4": (
        "incident_management",
        "Security incident response — entity responds to identified security incidents by executing a defined incident response programme.",
        True,
    ),
    "CC7.5": (
        "breach_notification",
        "Recovery and notification — entity identifies, develops, and implements activities to recover from identified security incidents and notify affected parties.",
        True,
    ),

    # --- CC8 Change Management ---
    "CC8.1": (
        "change_management",
        "Change management — entity authorises, designs, develops, configures, documents, tests, approves, and implements changes to infrastructure, data, software, and procedures.",
        False,
    ),

    # --- CC9 Risk Mitigation ---
    "CC9.1": (
        "resilience",
        "Business disruption risk mitigation — entity identifies, selects, and develops risk mitigation activities for risks arising from potential business disruptions.",
        True,
    ),
    "CC9.2": (
        "supply_chain",
        "Vendor and business partner risk — entity assesses and manages risks associated with vendors and business partners.",
        True,
    ),
}
