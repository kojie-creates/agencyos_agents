"""Per-framework article registry with severity and deadline lookup.

Provides the authoritative severity and corrective-action ``due_by`` values
for each regulatory Article / control reference.  These values are
article-driven — engineering must derive, not author, them (schema §3).

Each framework registry follows the same shape::

    {article_ref: {obligation, severity, notify_regulator_within, correct_by}}

Usage::

    >>> info = get_article_info("EU AI Act", "Art. 14")
    >>> info["severity"]
    'HIGH'
"""

from __future__ import annotations

from typing import Final

# ---------------------------------------------------------------------------
# 3.1 EU AI Act
# ---------------------------------------------------------------------------

EU_AI_ACT_REGISTRY: Final[dict[str, dict[str, str]]] = {
    "Art. 14": {
        "obligation": "Human oversight failure",
        "severity": "HIGH",
        "notify_regulator_within": "15 days (serious incident per Art 73)",
        "correct_by": "30 days",
    },
    "Art. 15": {
        "obligation": "Accuracy / robustness / cybersecurity",
        "severity": "HIGH",
        "notify_regulator_within": "15 days if serious incident (per Art 73)",
        "correct_by": "30 days",
    },
    "Art. 9": {
        "obligation": "Risk management system failure",
        "severity": "MEDIUM",
        "notify_regulator_within": "none unless cascade",
        "correct_by": "60 days",
    },
    "Art. 10": {
        "obligation": "Data governance failure",
        "severity": "HIGH (if rights impact) / MEDIUM otherwise",
        "notify_regulator_within": "per GDPR Art 33 if personal data",
        "correct_by": "30 days",
    },
    "Art. 11": {
        "obligation": "Technical documentation gap",
        "severity": "LOW",
        "notify_regulator_within": "none",
        "correct_by": "90 days",
    },
    "Art. 12": {
        "obligation": "Record-keeping failure",
        "severity": "MEDIUM",
        "notify_regulator_within": "none",
        "correct_by": "60 days",
    },
    "Art. 13": {
        "obligation": "Transparency failure",
        "severity": "MEDIUM",
        "notify_regulator_within": "none unless deployer-impact",
        "correct_by": "60 days",
    },
    "Art. 16": {
        "obligation": "Provider obligation breach",
        "severity": "HIGH",
        "notify_regulator_within": "EU AI Office — case by case",
        "correct_by": "30 days",
    },
    "Art. 26": {
        "obligation": "Deployer obligation breach",
        "severity": "MEDIUM",
        "notify_regulator_within": "none",
        "correct_by": "60 days",
    },
    "Art. 27": {
        "obligation": "FRIA missing for high-risk system",
        "severity": "HIGH",
        "notify_regulator_within": "per Art 73",
        "correct_by": "30 days",
    },
    "Art. 50": {
        "obligation": "Transparency to natural persons",
        "severity": "MEDIUM",
        "notify_regulator_within": "none unless mass",
        "correct_by": "60 days",
    },
    "Art. 72": {
        "obligation": "Post-market monitoring failure",
        "severity": "MEDIUM",
        "notify_regulator_within": "none",
        "correct_by": "60 days",
    },
    "Art. 73": {
        "obligation": "Serious incident",
        "severity": "HIGH",
        "notify_regulator_within": "15 days (immediate fatality: 2 days)",
        "correct_by": "30 days",
    },
}

# ---------------------------------------------------------------------------
# 3.2 GDPR
# ---------------------------------------------------------------------------

GDPR_REGISTRY: Final[dict[str, dict[str, str]]] = {
    "Art. 5": {
        "obligation": "Lawfulness / purpose limitation / data minimisation",
        "severity": "HIGH",
        "notify_regulator_within": "per Art 33 if personal data breach",
        "correct_by": "30 days",
    },
    "Art. 22": {
        "obligation": "Automated decision-making",
        "severity": "HIGH",
        "notify_regulator_within": "per Art 33",
        "correct_by": "30 days",
    },
    "Art. 25": {
        "obligation": "Data protection by design",
        "severity": "MEDIUM",
        "notify_regulator_within": "none",
        "correct_by": "60 days",
    },
    "Art. 32": {
        "obligation": "Security of processing",
        "severity": "HIGH",
        "notify_regulator_within": "per Art 33",
        "correct_by": "30 days",
    },
    "Art. 33": {
        "obligation": "Breach notification",
        "severity": "HIGH",
        "notify_regulator_within": "72 hours (DPA)",
        "correct_by": "n/a (this IS the notification)",
    },
    "Art. 34": {
        "obligation": "Subject notification",
        "severity": "HIGH",
        "notify_regulator_within": "without undue delay",
        "correct_by": "n/a",
    },
    "Art. 35": {
        "obligation": "DPIA missing",
        "severity": "MEDIUM",
        "notify_regulator_within": "none unless high risk",
        "correct_by": "30 days",
    },
}

# ---------------------------------------------------------------------------
# 3.3 NIS2
# ---------------------------------------------------------------------------

NIS2_REGISTRY: Final[dict[str, dict[str, str]]] = {
    "Art. 23": {
        "obligation": "Significant incident",
        "severity": "HIGH",
        "notify_regulator_within": "24h early warning + 72h notification + 1 month final",
        "correct_by": "per CSIRT",
    },
}

# ---------------------------------------------------------------------------
# 3.4 SOC 2 (Trust Services Criteria)
# ---------------------------------------------------------------------------

SOC2_REGISTRY: Final[dict[str, dict[str, str]]] = {
    "CC7.4": {
        "obligation": "Incident management",
        "severity": "HIGH",
        "notify_regulator_within": "none",
        "correct_by": "30 days",
    },
}

# ---------------------------------------------------------------------------
# 3.5 UK SMCR / FCA / PRA
# ---------------------------------------------------------------------------

UK_SMCR_REGISTRY: Final[dict[str, dict[str, str]]] = {
    "SYSC 4.1": {
        "obligation": "Effective control",
        "severity": "HIGH",
        "notify_regulator_within": "none",
        "correct_by": "30 days",
    },
    "SMCR SMF": {
        "obligation": "Senior Manager accountability breach",
        "severity": "HIGH",
        "notify_regulator_within": "none",
        "correct_by": "per FCA case",
    },
    "UK GDPR Art. 22": {
        "obligation": "Automated decision-making",
        "severity": "HIGH",
        "notify_regulator_within": "none",
        "correct_by": "per ICO",
    },
}

# ---------------------------------------------------------------------------
# 3.6 ISO 42001
# ---------------------------------------------------------------------------

ISO42001_REGISTRY: Final[dict[str, dict[str, str]]] = {
    "6.1": {
        "obligation": "Risk assessment",
        "severity": "MEDIUM",
        "notify_regulator_within": "none",
        "correct_by": "per cycle",
    },
    "6.2": {
        "obligation": "AI objectives",
        "severity": "MEDIUM",
        "notify_regulator_within": "none",
        "correct_by": "per cycle",
    },
    "8.1": {
        "obligation": "Operational planning and control",
        "severity": "HIGH",
        "notify_regulator_within": "none",
        "correct_by": "30 days",
    },
    "10": {
        "obligation": "Improvement / nonconformity",
        "severity": "HIGH",
        "notify_regulator_within": "none",
        "correct_by": "30 days",
    },
}

# ---------------------------------------------------------------------------
# Master mapping: framework_name -> registry dict
# ---------------------------------------------------------------------------

FRAMEWORK_REGISTRIES: Final[dict[str, dict[str, dict[str, str]]]] = {
    "EU AI Act": EU_AI_ACT_REGISTRY,
    "GDPR": GDPR_REGISTRY,
    "NIS2": NIS2_REGISTRY,
    "SOC 2": SOC2_REGISTRY,
    "UK SMCR": UK_SMCR_REGISTRY,
    "ISO 42001": ISO42001_REGISTRY,
}


def get_article_info(framework: str, article_ref: str) -> dict | None:
    """Look up severity, deadline, and obligation for a given article.

    Parameters
    ----------
    framework : str
        One of the keys in ``FRAMEWORK_REGISTRIES``, e.g. ``"EU AI Act"``,
        ``"GDPR"``, ``"NIS2"``, ``"SOC 2"``, ``"UK SMCR"``, ``"ISO 42001"``.
    article_ref : str
        Article or control reference as it appears in the registry, e.g.
        ``"Art. 14"``, ``"CC7.4"``, ``"SYSC 4.1"``.

    Returns
    -------
    dict or None
        A dict with keys ``obligation``, ``severity``,
        ``notify_regulator_within``, ``correct_by`` if found, or ``None`` if
        the framework or article is unknown.
    """
    registry = FRAMEWORK_REGISTRIES.get(framework)
    if registry is None:
        return None
    return registry.get(article_ref)
