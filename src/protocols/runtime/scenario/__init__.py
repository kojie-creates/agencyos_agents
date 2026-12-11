"""
runtime.scenario -- Scenario simulator primitives for governed action testing.

Exports:
    ScenarioDef       -- frozen dataclass: scenario definition
    ScenarioResult    -- frozen dataclass: scenario execution result
    ScenarioCatalog   -- in-memory scenario store
"""

from src.protocols.runtime.scenario.schema import ScenarioDef, ScenarioResult
from src.protocols.runtime.scenario.catalog import ScenarioCatalog

__all__ = [
    "ScenarioDef",
    "ScenarioResult",
    "ScenarioCatalog",
]
