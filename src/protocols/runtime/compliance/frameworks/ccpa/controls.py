"""
WQ-UNI-3084 -- CCPA Control Definitions.

CCPA control definitions mapped to internal control vocabulary
per California Civil Code 1798.100 - 1798.199.100.
"""

# CCPA control definitions keyed by clause reference
# Each entry maps to internal control vocabulary.
CCPA_CONTROLS: dict = {
    # Right to Know
    "1798.100": {
        "internal_control_id": "UCL-042a",
        "title": "Right to Know — General Disclosure",
        "description": "Business must disclose categories of PI collected, sources, business purposes, and third parties in prior 12 months.",
        "status": "compliant",
        "art32_relevance": False,
    },
    "1798.110": {
        "internal_control_id": "UCL-042a",
        "title": "Right to Know — Categories of PI",
        "description": "Business must disclose specific categories of personal information collected.",
        "status": "compliant",
        "art32_relevance": False,
    },
    "1798.115": {
        "internal_control_id": "UCL-042a",
        "title": "Right to Know — Specific Pieces",
        "description": "Business must provide specific pieces of personal information on verified request.",
        "status": "compliant",
        "art32_relevance": False,
    },
    # Right to Delete
    "1798.105": {
        "internal_control_id": "UCL-042b",
        "title": "Right to Delete",
        "description": "Business must delete PI collected from consumer on verified request, subject to 9 statutory exceptions.",
        "status": "compliant",
        "art32_relevance": False,
    },
    # Right to Opt-Out
    "1798.120": {
        "internal_control_id": "UCL-042c",
        "title": "Right to Opt-Out of Sale/Sharing",
        "description": "Consumer has right to opt-out of sale of PI to third parties or sharing for cross-context behavioral advertising.",
        "status": "compliant",
        "art32_relevance": False,
    },
    # Right to Correct
    "1798.106": {
        "internal_control_id": "UCL-042d",
        "title": "Right to Correct Inaccurate PI",
        "description": "Consumer has right to correction of inaccurate personal information.",
        "status": "compliant",
        "art32_relevance": False,
    },
    # Right to Limit Use of Sensitive PI
    "1798.121": {
        "internal_control_id": "UCL-042e",
        "title": "Right to Limit Use of Sensitive PI",
        "description": "Consumer has right to limit use of sensitive personal information to essential purposes.",
        "status": "compliant",
        "art32_relevance": False,
    },
    # Right to Non-Discrimination
    "1798.125": {
        "internal_control_id": "UCL-042f",
        "title": "Right to Non-Discrimination",
        "description": "Business must not discriminate against consumer for exercising CCPA rights.",
        "status": "compliant",
        "art32_relevance": False,
    },
}
