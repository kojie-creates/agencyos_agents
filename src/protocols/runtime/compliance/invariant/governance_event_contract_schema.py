"""
GovernanceEventContract schema — WQ-UNI-239 (GAP-207-2 CI gate foundation).

Waiver registry dataclasses for the GovernedEventContract.

Architect design: team/handoffs/WQ-UNI-239_architect_design.md
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional


# ---------------------------------------------------------------------------
# Re-exported for convenience
# ---------------------------------------------------------------------------

from src.protocols.runtime.compliance.invariant.governance_event_contract import (
    WaiverEntry,
    WaiverRegistry,
    get_waiver_registry,
    GOVERNANCE_EVENT_CATEGORIES,
    UCL_GOV_001_VIOLATION,
    GovernanceEventContractError,
    GovernedEventContract,
    get_contract,
)

__all__ = [
    "WaiverEntry",
    "WaiverRegistry",
    "get_waiver_registry",
    "GOVERNANCE_EVENT_CATEGORIES",
    "UCL_GOV_001_VIOLATION",
    "GovernanceEventContractError",
    "GovernedEventContract",
    "get_contract",
]