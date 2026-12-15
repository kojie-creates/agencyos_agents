"""
Canonical speculative-language pattern list — WQ-UNI-241c.

Authority: context/governance/consequence_ownership_contract.md §1.3

Single authoritative definition of the 9-entry pattern list used to reject
speculative ownership-basis language across all consequence-ownership surfaces.
All consumers must import from this module; local copies are prohibited.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Canonical constant — do not duplicate; import this symbol directly.
# ---------------------------------------------------------------------------

#: 9-entry speculative-language patterns rejected on ownership-basis fields.
#: Frozen so iteration order is deterministic and the collection is immutable.
SPECULATIVE_PATTERNS: tuple[str, ...] = (
    "derived from",
    "inferred",
    "assumed",
    "likely",
    "presumed",
    "probably",
    "default owner",
    "fallback",
    "submitter",
)
