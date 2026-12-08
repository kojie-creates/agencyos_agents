"""
runtime.scenario -- Scenario simulator primitives for governed action testing.

Exports:
    ScenarioDef       -- frozen dataclass: scenario definition
    ScenarioResult    -- frozen dataclass: scenario execution result
    ScenarioCatalog   -- in-memory scenario store
"""

from runtime.scenario.schema import ScenarioDef, ScenarioResult
from runtime.scenario.catalog import ScenarioCatalog

__all__ = [
    "ScenarioDef",
    "ScenarioResult",
    "ScenarioCatalog",
]
