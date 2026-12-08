# WQ-UNI-351
"""
PCI DSS Control Definitions — WQ-UNI-351 Phase 1.

Provides the PCI DSS v4.0 control definitions mapped to internal control vocabulary.

PCI DSS Requirements covered in Phase 1:
  Req 3  — Protect stored cardholder data
  Req 4  — Encrypt transmission of cardholder data
  Req 6  — Maintain vulnerability management program
  Req 7  — Restrict access to cardholder data
  Req 10 — Track and monitor all access to network resources
  Req 12 — Support information security with policies and programs
"""

from __future__ import annotations

from typing import Dict, Tuple


# ---------------------------------------------------------------------------
# PCI DSS control catalogue
# ---------------------------------------------------------------------------
#
# Key: requirement reference (e.g. "Req 3", "Req 7")
# Value: (internal_control_id, description, art32_relevance)
# ---------------------------------------------------------------------------

PCI_DSS_CONTROLS: Dict[str, Tuple[str, str, bool]] = {
    # --- Req 3: Protect stored cardholder data ---
    "Req 3": (
        "encryption_at_rest",
        "Protect stored cardholder data using strong cryptography.",
        True,   # Art 32(1)(a): encryption of personal data at rest
    ),
    "Req 3.1": (
        "encryption_at_rest",
        "Keep cardholder data storage to minimum — do not store unnecessary data.",
        True,   # Art 32(1)(a): encryption of personal data at rest
    ),
    "Req 3.2": (
        "encryption_at_rest",
        "Protect stored cardholder data using strong cryptography.",
        True,
    ),
    "Req 3.3": (
        "pseudonymisation",
        "Mask PAN when displayed — show only last four digits.",
        True,   # Art 32(1)(a): pseudonymisation
    ),
    "Req 3.4": (
        "encryption_at_rest",
        "Render PAN unreadable — encryption, truncation, or hashing.",
        True,
    ),

    # --- Req 4: Encrypt transmission of cardholder data ---
    "Req 4": (
        "encryption_in_transit",
        "Encrypt cardholder data during transmission over open, public networks.",
        True,   # Art 32(1)(a): encryption in transit
    ),
    "Req 4.1": (
        "encryption_in_transit",
        "Encrypt cardholder data during transmission over open networks.",
        True,   # Art 32(1)(a): encryption in transit
    ),
    "Req 4.2": (
        "encryption_in_transit",
        "Protect cardholder data during transmission — use strong cryptography.",
        True,
    ),

    # --- Req 6: Maintain vulnerability management program ---
    "Req 6": (
        "vulnerability_management",
        "Maintain vulnerability management program — identify and remediate security vulnerabilities.",
        True,   # Art 32(1)(c): regular testing of security measures
    ),
    "Req 6.1": (
        "vulnerability_management",
        "Establish process to identify and assign risk ratings to new security vulnerabilities.",
        True,   # Art 32(1)(c): regular testing of security measures
    ),
    "Req 6.2": (
        "vulnerability_management",
        "Ensure all system components are protected from known vulnerabilities.",
        True,
    ),
    "Req 6.3": (
        "security_testing",
        "Develop internal and external software securely — follow secure coding guidelines.",
        True,   # Art 32(1)(c)
    ),
    "Req 6.4": (
        "vulnerability_management",
        "Ensure public-facing web applications are protected from known attacks.",
        True,
    ),

    # --- Req 7: Restrict access to cardholder data ---
    "Req 7": (
        "access_control",
        "Restrict access to system components and cardholder data to only necessary individuals.",
        True,   # Art 32(1)(a): access control
    ),
    "Req 7.1": (
        "access_control",
        "Limit access to system components and cardholder data to only necessary individuals.",
        True,   # Art 32(1)(a): access control
    ),
    "Req 7.2": (
        "access_control",
        "Establish a formal access control system — deny all unless expressly allowed.",
        True,
    ),

    # --- Req 10: Track and monitor all access to network resources ---
    "Req 10": (
        "logging_monitoring",
        "Track and monitor all access to system components and cardholder data.",
        True,   # Art 32(1)(b): ongoing monitoring
    ),
    "Req 10.1": (
        "logging_monitoring",
        "Implement audit trails to link all access to system components to each individual user.",
        True,   # Art 32(1)(b): ongoing monitoring
    ),
    "Req 10.2": (
        "logging_monitoring",
        "Automate audit trails for all system components.",
        True,
    ),
    "Req 10.3": (
        "logging_monitoring",
        "Protect audit trail files from unauthorised modifications.",
        True,
    ),
    "Req 10.7": (
        "logging_monitoring",
        "Detect and alert on failures of audit trail mechanisms.",
        True,
    ),

    # --- Req 12: Support information security with policies and programs ---
    "Req 12": (
        "incident_response",
        "Support information security with policies, programs, and incident response plans.",
        True,   # Art 32(1)(d): process for timely notification of breaches
    ),
    "Req 12.10": (
        "incident_response",
        "Implement an incident response plan — be prepared to respond to system breaches.",
        True,   # Art 32(1)(d): process for timely notification of breaches
    ),
    "Req 12.10.1": (
        "incident_response",
        "Test the incident response plan at least annually.",
        True,
    ),
    "Req 12.10.4": (
        "resilience",
        "Include alerts from security monitoring systems in incident response process.",
        True,   # Art 32(1)(b): resilience
    ),
}
