"""Deprecated import path. Use runtime.compliance.eu_ai_act.art72_post_market_assessment.

EU AI Act Regulation (EU) 2024/1689 numbers post-market monitoring as Article 72,
not Article 49 (the draft numbering). The WQ-UNI-210 engine occupies the
`art72_post_market_monitoring` slot for live monitoring (plans / telemetry /
Art-73 incident reports). The WQ-UNI-3185 engine -- a stateless adequacy
assessment -- has been relocated to `art72_post_market_assessment` under a
clear vocabulary distinction (monitoring vs assessment).

This shim re-exports the renamed engine + dataclasses under their legacy
Art-49 names with DeprecationWarning. Scheduled for removal after one release.

WQ-UNI-3467 relocation reference: team/handoffs/WQ-UNI-3467_architect_design.md
"""
import warnings

warnings.warn(
    "runtime.compliance.eu_ai_act.art49_post_market_monitoring is deprecated; "
    "use runtime.compliance.eu_ai_act.art72_post_market_assessment. "
    "EU AI Act Regulation 2024/1689 numbers this Article 72; the engine has "
    "been renamed to ART72PostMarketAssessmentEngine to distinguish from the "
    "WQ-UNI-210 ART72PostMarketMonitoringEngine (live monitoring + Art-73 "
    "incident reporting).",
    DeprecationWarning,
    stacklevel=2,
)

from src.protocols.runtime.compliance.eu_ai_act.art72_post_market_assessment import (  # noqa: F401,E402
    ART72PostMarketAssessmentInput as ART49PostMarketMonitoringInput,
    ART72PostMarketAssessment as ART49PostMarketMonitoringAssessment,
    ART72PostMarketAssessmentEngine as ART49PostMarketMonitoringEngine,
)
