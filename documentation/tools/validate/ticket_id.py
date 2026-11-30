"""Canonical lifecycle ticket-id pattern (WQ-TOOL-001).

Single source of truth for matching/extracting AGENCYOS ticket ids. Widened from the
digit-only `WQ-[A-Z]+-\\d+` form, which failed on alpha-suffixed ids (e.g. WQ-INTEL-A1b,
WQ-INTEL-A2) and silently skipped design-coverage in verify_artifacts.

Matches: WQ-UNI-3479, WQ-INTEL-A1b, WQ-INTEL-A2, WQ-INTEL-UMBRELLA, WQ-CC-007, MOCK-JW-008.
The suffix is alphanumeric; underscore/space terminate it, so filenames like
`WQ-INTEL-A1b_architect_design.md` match exactly `WQ-INTEL-A1b`.

The 3 lifecycle validators (verify_artifacts, structural_sanity, handoff_complete) import
from here so the pattern cannot drift between them again.
"""

from __future__ import annotations

import re

TICKET_ID_PATTERN = r"(?:WQ|MOCK)-[A-Z]+-[A-Za-z0-9]+"
TICKET_ID_RE = re.compile(TICKET_ID_PATTERN)


def extract_ticket_id(text: str) -> str | None:
    """Return the first ticket id found in *text*, or None."""
    m = TICKET_ID_RE.search(text or "")
    return m.group(0) if m else None
