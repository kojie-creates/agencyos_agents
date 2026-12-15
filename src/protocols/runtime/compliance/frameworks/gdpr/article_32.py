# WQ-UNI-351
"""
EU GDPR Article 32 Control Definitions — WQ-UNI-351 Phase 1.

Provides GDPR Art 32 (Security of processing) control definitions mapped to
the internal control vocabulary.

IMPORTANT: This is standalone EU GDPR, distinct from UK GDPR (WQ-UNI-225).
EU GDPR applies to processing of personal data within the EU/EEA.

Art 32(1) requires controllers and processors to implement appropriate technical
and organisational measures to ensure a level of security appropriate to the risk:
  (a) pseudonymisation and encryption of personal data
  (b) ability to ensure ongoing confidentiality, integrity, availability
  (c) resilience of processing
  (d) ability to restore availability and access to personal data promptly
  (e) process for regular testing of security measures

Art 32(2) requires assessment of processor security measures.
Art 32(3) requires adherence to approved certification mechanisms.
"""

from __future__ import annotations

from typing import Dict, Tuple


# ---------------------------------------------------------------------------
# EU GDPR Art 32 control catalogue
# ---------------------------------------------------------------------------
#
# Key: article reference (e.g. "Art 32(1)(a)")
# Value: (internal_control_id, description, art32_relevance)
#
# art32_relevance is always True here since these are Art 32 controls.
# ---------------------------------------------------------------------------

GDPR_ART32_CONTROLS: Dict[str, Tuple[str, str, bool]] = {
    # --- Art 32(1)(a): pseudonymisation and encryption ---
    "Art 32(1)(a)": (
        "pseudonymisation",
        "Pseudonymisation and encryption of personal data — appropriate technical measures.",
        True,
    ),
    "Art 32(1)(a)_encryption": (
        "cryptographic_controls",
        "Encryption of personal data — protect data at rest and in transit.",
        True,
    ),

    # --- Art 32(1)(b): ongoing confidentiality, integrity, availability ---
    "Art 32(1)(b)": (
        "confidentiality_assurance",
        "Ongoing confidentiality, integrity, availability, and resilience of processing systems.",
        True,
    ),
    "Art 32(1)(b)_resilience": (
        "resilience",
        "Ability to restore availability and access to personal data in a timely manner.",
        True,
    ),

    # --- Art 32(1)(c): regular testing ---
    "Art 32(1)(c)": (
        "security_testing",
        "Regular testing of security measures — assess effectiveness of technical measures.",
        True,
    ),

    # --- Art 32(1)(d): breach notification process ---
    "Art 32(1)(d)": (
        "breach_notification",
        "Process for timely notification of personal data breaches to supervisory authority.",
        True,
    ),
    "Art 33": (
        "breach_notification",
        "Notification of personal data breaches to supervisory authority within 72 hours.",
        True,
    ),
    "Art 34": (
        "breach_notification",
        "Communication of personal data breaches to data subjects without undue delay.",
        True,
    ),

    # --- Art 32(2): processor measures ---
    "Art 32(2)": (
        "supply_chain",
        "Processor security measures — processors must provide sufficient guarantees.",
        True,
    ),

    # --- Art 32(3): certification ---
    "Art 32(3)": (
        "security_testing",
        "Adherence to approved certification mechanisms — demonstrate compliance.",
        True,
    ),
}
