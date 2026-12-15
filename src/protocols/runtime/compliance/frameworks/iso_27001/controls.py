# WQ-UNI-351
"""
ISO 27001 Annex A Control Definitions — WQ-UNI-351 Phase 1.

Provides the canonical ISO 27001:2022 Annex A control definitions
mapped to internal control vocabulary.

Controls are drawn from ISO/IEC 27001:2022 Annex A.
Each control maps to an internal control_id used by the compliance engine.
"""

from __future__ import annotations

from typing import Dict, Tuple


# ---------------------------------------------------------------------------
# ISO 27001 Annex A control catalogue
# ---------------------------------------------------------------------------
#
# Key: clause reference (e.g. "A.9.1.1")
# Value: (internal_control_id, description, art32_relevance)
#
# Art 32-relevance is True when the control maps to GDPR Art 32
# (Security of processing).
# ---------------------------------------------------------------------------

ISO_27001_CONTROLS: Dict[str, Tuple[str, str, bool]] = {
    # --- A.9 Access Controls ---
    "A.9.1.1": (
        "access_control",
        "Policy for access control — documented rules governing access rights.",
        True,   # Art 32: access control is central to security of processing
    ),
    "A.9.2.1": (
        "access_control",
        "User registration and de-registration — procedures for provisioning and revoking access.",
        True,
    ),
    "A.9.4.3": (
        "access_control",
        "Password management — enforce secure password requirements.",
        True,
    ),

    # --- A.10 Cryptography ---
    "A.10.1.1": (
        "cryptographic_controls",
        "Policy on use of cryptographic controls — document cryptographic approach.",
        True,   # Art 32: encryption of personal data
    ),

    # --- A.12 Operations Security ---
    "A.12.1.1": (
        "change_management",
        "Change management procedures — formal change review and approval process.",
        False,  # Not specific to Art 32
    ),
    "A.12.1.2": (
        "change_management",
        "Separation of development, testing, and production environments.",
        False,
    ),
    "A.12.4.1": (
        "logging_monitoring",
        "Event logging — record security-relevant events.",
        True,   # Art 32: ongoing monitoring
    ),
    "A.12.4.2": (
        "logging_monitoring",
        "Protection of log information — prevent tampering.",
        True,
    ),

    # --- A.8 Communications Security ---
    "A.8.2.1": (
        "pseudonymisation",
        "Information exchange policies and procedures — protect information shared between organisations.",
        True,   # Art 32(1)(a): pseudonymisation
    ),
    "A.13.1.1": (
        "network_security",
        "Network controls — protect information on shared networks.",
        True,
    ),

    # --- A.14 System Acquisition / Development ---
    "A.14.2.1": (
        "secure_development",
        "Secure development policy — rules for software and system development.",
        True,   # Art 32: security testing during development
    ),
    "A.14.2.3": (
        "security_testing",
        "Testing during development — security functionality tested.",
        True,   # Art 32(1)(c): regular testing of security measures
    ),

    # --- A.15 Supplier Relationships ---
    "A.15.1.1": (
        "supply_chain",
        "Security in supplier relationships — document and agree on security requirements.",
        True,   # Art 32: third-party risk
    ),
    "A.15.2.1": (
        "supply_chain",
        "Supplier service management — monitor and review supplier services.",
        True,
    ),

    # --- A.16 Incident Management ---
    "A.16.1.1": (
        "incident_management",
        "Incident management procedures — documented process for security incidents.",
        True,   # Art 32(1)(d): process for timely notification of breaches
    ),
    "A.16.1.4": (
        "incident_response",
        "Assessment and decision on security events — determine if event is a breach.",
        True,
    ),
    "A.16.1.6": (
        "breach_notification",
        "Actions in response to security incidents — breach notification procedures.",
        True,   # Art 33/34: notification of breaches
    ),

    # --- A.17 Business Continuity ---
    "A.17.1.1": (
        "resilience",
        "Business continuity management — maintain essential business processes.",
        True,   # Art 32(1)(b): resilience of processing
    ),
    "A.17.1.2": (
        "resilience",
        "Business continuity planning — documented continuity plans.",
        True,
    ),

    # --- A.18 Compliance ---
    "A.18.1.1": (
        "regulatory_compliance",
        "Identification of applicable legislation — know regulatory obligations.",
        False,
    ),
    "A.18.1.3": (
        "security_testing",
        "Technical compliance review — verify technical controls against policy.",
        True,   # Art 32(1)(c): regular testing of security measures
    ),
}
