"""
runtime.attribution — WQ-269 Multi-Actor Decision Attribution.

Exports:
    ActorAttribution   — single actor contributing to a decision
    AttributionRecord  — full attribution record for a decision
    AttributionWriter  — writes attribution events to ImmutableEventLog
"""

from src.protocols.runtime.attribution.schema import ActorAttribution, AttributionRecord
from src.protocols.runtime.attribution.writer import AttributionWriter

__all__ = ["ActorAttribution", "AttributionRecord", "AttributionWriter"]
