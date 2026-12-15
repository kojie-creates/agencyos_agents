"""
runtime.config — WQ-354, WQ-366, WQ-UNI-3205

Configuration schema and startup env-variable validation for the InnerLight runtime.

Public API:
    ConfigSchema            — dataclass describing every env var the runtime consumes
    ConfigurationError      — raised on missing or invalid required config
    validate_config()       — reads env vars, validates, raises on first violation
    load_config()           — validate and return a ConfigSchema instance
    TestDataGuard           — blocks test-flagged data in prod-tier deployments (WQ-366)
    TestDataInProductionError — raised by TestDataGuard when test data reaches prod
    OrinSettings            — pydantic-settings schema for runtime env vars (WQ-UNI-3205)
    DashboardSettings       — pydantic-settings schema for VITE_* dashboard vars (WQ-UNI-3205)
    DriftReport             — frozen dataclass for config-drift detection (WQ-UNI-3205)
    compute_drift()         — compare declared schema against live env (WQ-UNI-3205)
    emit_drift_event()      — emit DriftReport through injected sink (WQ-UNI-3205)

Migration note (WQ-UNI-3205):
    Tools/tests still use legacy schema.py (WQ-354) for INNERLIGHT_* runtime startup.
    New pydantic-settings schema at env_settings.py for CD-pipeline validation.
    Callsite migration of 45 os.getenv sites deferred to WQ-UNI-3206.
"""

from src.protocols.runtime.config.schema import ConfigSchema
from src.protocols.runtime.config.validator import ConfigurationError, validate_config, load_config
from src.protocols.runtime.config.test_data_guard import TestDataGuard, TestDataInProductionError
from src.protocols.runtime.config.env_settings import OrinSettings, DashboardSettings
from src.protocols.runtime.config.drift import DriftReport, compute_drift, emit_drift_event

__all__ = [
    "ConfigSchema",
    "ConfigurationError",
    "validate_config",
    "load_config",
    "TestDataGuard",
    "TestDataInProductionError",
    "OrinSettings",
    "DashboardSettings",
    "DriftReport",
    "compute_drift",
    "emit_drift_event",
]
