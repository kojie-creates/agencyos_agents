# coding: utf-8
# WQ-UNI-3069
"""
runtime/compliance/eu_ai_act/art55_71_penalties_schema.py -- WQ-UNI-3069

EU AI Act Articles 55-71 penalties, enforcement, governance framework schema.

Defines the frozen dataclasses for:
    - PenaltyTier             Closed taxonomy of penalty severity tiers
    - ActionType              Closed taxonomy of enforcement action types
    - EnforcementStatus       Closed taxonomy of enforcement action statuses
    - PenaltyRecord           Record of a financial penalty imposed
    - EnforcementAction       Record of an enforcement action issued
    - GovernanceOversight     Record of governance board oversight activity

Regulatory basis:
    - Regulation (EU) 2024/1689 (EU AI Act), Articles 55-71
    - Article 99: penalties for non-compliance (up to 7% of annual worldwide
      turnover or EUR 35 million, whichever is higher)
    - Article 100: administrative fines for SMEs
    - Article 101: penalties for providing incorrect information
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# PenaltyTier -- Article 99-101 severity classification
# ---------------------------------------------------------------------------

class PenaltyTier(str, Enum):
    """
    Severity tier for EU AI Act penalties.

    Maps to Articles 99-101:
        MINOR       — procedural infringements, documentation gaps
        MODERATE    — transparency/oversight failures without material harm
        SIGNIFICANT — compliance failures with measurable adverse impact
        SEVERE      — prohibited practices, systemic failures, recurring violations
    """
    MINOR = "minor"
    MODERATE = "moderate"
    SIGNIFICANT = "significant"
    SEVERE = "severe"


# ---------------------------------------------------------------------------
# ActionType -- enforcement measures available to authorities
# ---------------------------------------------------------------------------

class ActionType(str, Enum):
    """
    Enforcement actions available to market surveillance authorities.

    Per EU AI Act Articles 55-71 and 78-81:
        warning     — formal written warning with corrective action timeline
        penalty     — administrative fine (financial penalty)
        remedy      — order to take corrective measures
        suspension  — suspension of placing on market or putting into service
        withdrawal  — withdrawal or recall of the AI system from the market
    """
    WARNING = "warning"
    PENALTY = "penalty"
    REMEDY = "remedy"
    SUSPENSION = "suspension"
    WITHDRAWAL = "withdrawal"


# ---------------------------------------------------------------------------
# EnforcementStatus -- lifecycle of an enforcement action
# ---------------------------------------------------------------------------

class EnforcementStatus(str, Enum):
    """
    Lifecycle states for an enforcement action.

        active      — action is currently in effect
        resolved    — action has been fulfilled or complied with
        expired     — deadline passed without resolution
        appealed    — action is under appeal
    """
    ACTIVE = "active"
    RESOLVED = "resolved"
    EXPIRED = "expired"
    APPEALED = "appealed"


# ---------------------------------------------------------------------------
# Valid article references for Articles 55-71
# ---------------------------------------------------------------------------

VALID_ARTICLE_REFS: frozenset[str] = frozenset(
    {
        "55", "56", "57", "58", "59", "60",
        "61", "62", "63", "64", "65", "66",
        "67", "68", "69", "70", "71",
    }
)


# ---------------------------------------------------------------------------
# PenaltyRecord
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PenaltyRecord:
    """
    Immutable record of an EU AI Act financial penalty imposed.

    Fields:
        penalty_id      — Unique identifier for the penalty
        article_ref     — EU AI Act article reference (one of "55"-"71")
        tier            — PenaltyTier severity classification
        amount_eur      — Penalty amount in euros (non-negative)
        grounds         — Legal and factual grounds for the penalty
        appeal_deadline — ISO 8601 date by which an appeal must be filed
        imposed_at      — ISO 8601 UTC datetime when the penalty was imposed
    """
    penalty_id: str
    article_ref: str
    tier: str
    amount_eur: float
    grounds: str
    appeal_deadline: str
    imposed_at: str


# ---------------------------------------------------------------------------
# EnforcementAction
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class EnforcementAction:
    """
    Immutable record of an enforcement action issued by a competent authority.

    Fields:
        action_id    — Unique identifier for the enforcement action
        authority    — Name of the issuing authority
        action_type  — ActionType value (warning/penalty/remedy/suspension/withdrawal)
        details      — Description of the action and requirements
        deadline     — ISO 8601 date for compliance or response
        status       — EnforcementStatus value (active/resolved/expired/appealed)
    """
    action_id: str
    authority: str
    action_type: str
    details: str
    deadline: str
    status: str


# ---------------------------------------------------------------------------
# GovernanceOversight
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GovernanceOversight:
    """
    Immutable record of governance board oversight activity.

    Fields:
        board_id               — Identifier for the governance board
        meeting_schedule_last  — ISO 8601 date of the most recent meeting
        findings_published     — Whether oversight findings have been published
        transparency_report_url — URL to the published transparency report, if any
    """
    board_id: str
    meeting_schedule_last: str
    findings_published: bool
    transparency_report_url: Optional[str] = None
