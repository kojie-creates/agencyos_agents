"""
Regulatory Refs Bridge — WQ-UNI-3095.

Parses flat `regulatory_refs` strings (from PRISM ControlEvaluation) into
structured FrameworkCitation objects using prefix conventions.

This is the **Option B** bridge: it operates entirely in Kojie's IP boundary
(runtime/compliance/) and requires no changes to `runtime/prism/schema.py`
(Niti Logic IP).

Known framework prefix map (extensible via KNOWN_FRAMEWORK_PREFIXES):
  "EU AI Act Art. 9"      -> FrameworkCitation("EU_AI_ACT", "EU AI Act", "Art. 9")
  "NIST AC-12"             -> FrameworkCitation("NIST_SP_800_53", "NIST SP 800-53", "AC-12")
  "SOC 2 CC2.1"            -> FrameworkCitation("SOC_2", "SOC 2", "CC2.1")
  "LGPD Art. 38"           -> FrameworkCitation("LGPD", "LGPD", "Art. 38")
  "ISO 27001 A.9.1.2"      -> FrameworkCitation("ISO_27001", "ISO 27001", "A.9.1.2")
  "PL-2338/2023 Art. 15-18"-> FrameworkCitation("PL_2338_2023", "PL 2338/2023", "Art. 15-18")
  "ANPD Res 19/2024"       -> FrameworkCitation("ANPD", "ANPD", "Res 19/2024")
"""

from __future__ import annotations

from typing import NamedTuple


# ---------------------------------------------------------------------------
# Known framework prefix registry
# ---------------------------------------------------------------------------

FrameworkPrefixEntry = NamedTuple("FrameworkPrefixEntry", [
    ("prefix", str),
    ("framework_id", str),
    ("framework_name", str),
])

# Ordered by longest prefix first so that "EU AI Act" matches before "EU"
KNOWN_FRAMEWORK_PREFIXES: list[FrameworkPrefixEntry] = [
    FrameworkPrefixEntry("EU AI Act", "EU_AI_ACT", "EU AI Act"),
    FrameworkPrefixEntry("NIST SP 800-53", "NIST_SP_800_53", "NIST SP 800-53"),
    FrameworkPrefixEntry("NIST", "NIST_SP_800_53", "NIST SP 800-53"),
    FrameworkPrefixEntry("SOC 2", "SOC_2", "SOC 2"),
    FrameworkPrefixEntry("ISO 42001", "ISO_42001", "ISO 42001"),
    FrameworkPrefixEntry("ISO 27001", "ISO_27001", "ISO 27001"),
    FrameworkPrefixEntry("ISO 27701", "ISO_27701", "ISO 27701"),
    FrameworkPrefixEntry("AICPA TSC", "AICPA_TSC", "AICPA TSC"),
    FrameworkPrefixEntry("HIPAA", "HIPAA", "HIPAA"),
    FrameworkPrefixEntry("GDPR", "GDPR", "GDPR"),
    FrameworkPrefixEntry("LGPD", "LGPD", "LGPD"),
    FrameworkPrefixEntry("CCPA", "CCPA", "CCPA"),
    FrameworkPrefixEntry("PCI DSS", "PCI_DSS", "PCI DSS"),
    FrameworkPrefixEntry("FedRAMP", "FedRAMP", "FedRAMP"),
    FrameworkPrefixEntry("PL-2338", "PL_2338_2023", "PL 2338/2023"),
    FrameworkPrefixEntry("ANPD", "ANPD", "ANPD"),
    FrameworkPrefixEntry("CRA", "CRA", "CRA"),
    FrameworkPrefixEntry("UK AI Act", "UK_AI_ACT", "UK AI Act"),
]


def _resolve_prefix(raw: str) -> FrameworkPrefixEntry | None:
    """
    Find the matching framework prefix for a raw regulatory reference string.

    Returns the first matching FrameworkPrefixEntry, or None if no known
    prefix matches. Matching is case-insensitive at the start of the string.
    """
    raw_lower = raw.lower().strip()
    for entry in KNOWN_FRAMEWORK_PREFIXES:
        if raw_lower.startswith(entry.prefix.lower()):
            return entry
    return None


def parse_regulatory_ref(raw: str) -> FrameworkPrefixEntry | None:
    """
    Parse a single raw regulatory reference string into a FrameworkPrefixEntry.

    The reference portion is the remainder of the string after the framework
    prefix. If the prefix is not recognised, None is returned.

    Args:
        raw: A flat regulatory reference string (e.g. "NIST AC-12").

    Returns:
        A FrameworkPrefixEntry with prefix/framework_id/framework_name, or None
        if the prefix is not recognised.
    """
    entry = _resolve_prefix(raw)
    if entry is None:
        return None
    return entry


def parse_regulatory_refs(refs: list[str]) -> list[dict[str, str]]:
    """
    Parse a list of flat regulatory reference strings into structured citations.

    Each recognised string produces a dict with keys:
      framework_id, framework_name, reference

    Unrecognised strings are returned verbatim with reference set to the full
    raw string and framework_id/framework_name set to "UNKNOWN".

    Args:
        refs: List of flat regulatory reference strings.

    Returns:
        List of structured citation dicts.
    """
    result: list[dict[str, str]] = []
    for raw in refs:
        entry = _resolve_prefix(raw)
        if entry is None:
            result.append({
                "framework_id": "UNKNOWN",
                "framework_name": "Unknown",
                "reference": raw,
            })
        else:
            reference = raw[len(entry.prefix):].strip().lstrip(",").strip()
            result.append({
                "framework_id": entry.framework_id,
                "framework_name": entry.framework_name,
                "reference": reference,
            })
    return result
