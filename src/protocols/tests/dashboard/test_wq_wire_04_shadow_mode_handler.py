"""WQ-WIRE-04 — dashboard /api/compliance/shadow-mode NON-DEMO handler tests.

Covers REQ-WIRE04-001 (real registry-derived controls), REQ-WIRE04-002 (real
env-driven global mode), REQ-WIRE04-003 (fail-loud 500 on exception, no silent {}),
REQ-WIRE04-007 (populated vs empty registry; forced exception -> 500).

These exercise the NON-DEMO path explicitly (DEMO_MODE patched False), per the
masking risk: the prior code called a non-existent ShadowControlRegistry.get_all()
behind a hasattr guard and silently returned {} in live mode.
"""
from __future__ import annotations

import json
import os
from unittest.mock import patch, MagicMock

import pytest

try:
    from dashboard.server import Handler
except ImportError as exc:  # pragma: no cover - import guard
    pytest.fail(f"Failed to import dashboard.server: {exc}")

from src.protocols.runtime.compliance.invariant.shadow_control_registry import (
    ShadowControlRegistry,
    EnforcementMode,
)


class _CapturingHandler:
    """Minimal stand-in exposing the real _handle_shadow_mode bound method
    plus capture hooks for _serve_json / _serve_error. Avoids spinning up an
    HTTP server while exercising the exact handler body."""

    def __init__(self):
        self.json_payload = None
        self.error_status = None
        self.error_payload = None

    def _serve_json(self, payload):
        self.json_payload = payload

    def _serve_error(self, status, payload):
        self.error_status = status
        self.error_payload = payload

    # Bind the real handler implementation onto this lightweight object.
    _handle_shadow_mode = Handler._handle_shadow_mode


def _seed_shadow_registry() -> ShadowControlRegistry:
    """Return a registry with one control put into real SHADOW mode."""
    reg = ShadowControlRegistry()
    reg.set_mode(
        "rate_limit_global",
        EnforcementMode.SHADOW,
        transitioned_by="test",
        reason="wq-wire-04",
    )
    return reg


def test_non_demo_renders_real_registry_controls():
    """REQ-WIRE04-001/-007: non-demo path returns controls populated from a
    real SHADOW registry entry (NOT the demo seed)."""
    reg = _seed_shadow_registry()
    h = _CapturingHandler()
    with patch("dashboard.server.DEMO_MODE", False), \
         patch(
             "runtime.compliance.invariant.shadow_control_registry.ShadowControlRegistry",
             return_value=reg,
         ), \
         patch.dict(os.environ, {"OBEXGATE_MODE": "enforce"}, clear=False):
        h._handle_shadow_mode()

    assert h.error_status is None, h.error_payload
    assert h.json_payload is not None
    assert h.json_payload["controls"] == {"rate_limit_global": "shadow"}
    assert h.json_payload["mode"] == "enforce"


def test_non_demo_mode_reflects_real_env_override():
    """REQ-WIRE04-002: global mode reflects the real env-driven ShadowModeConfig,
    not a hardcoded literal."""
    reg = _seed_shadow_registry()
    h = _CapturingHandler()
    with patch("dashboard.server.DEMO_MODE", False), \
         patch(
             "runtime.compliance.invariant.shadow_control_registry.ShadowControlRegistry",
             return_value=reg,
         ), \
         patch.dict(os.environ, {"OBEXGATE_MODE": "shadow"}, clear=False):
        h._handle_shadow_mode()

    assert h.error_status is None, h.error_payload
    assert h.json_payload["mode"] == "shadow"


def test_non_demo_empty_registry_renders_empty_controls():
    """REQ-WIRE04-007: an empty registry yields {} controls (real, not masked)
    while still succeeding with a real mode value."""
    empty = ShadowControlRegistry()
    h = _CapturingHandler()
    with patch("dashboard.server.DEMO_MODE", False), \
         patch(
             "runtime.compliance.invariant.shadow_control_registry.ShadowControlRegistry",
             return_value=empty,
         ), \
         patch.dict(os.environ, {"OBEXGATE_MODE": "enforce"}, clear=False):
        h._handle_shadow_mode()

    assert h.error_status is None, h.error_payload
    assert h.json_payload["controls"] == {}
    assert h.json_payload["mode"] == "enforce"


def test_non_demo_exception_yields_fail_loud_500():
    """REQ-WIRE04-003/-007: registry failure returns a real 500 (no silent {})."""
    h = _CapturingHandler()
    boom = MagicMock(side_effect=RuntimeError("registry down"))
    with patch("dashboard.server.DEMO_MODE", False), \
         patch(
             "runtime.compliance.invariant.shadow_control_registry.ShadowControlRegistry",
             boom,
         ):
        h._handle_shadow_mode()

    assert h.json_payload is None
    assert h.error_status == 500
    assert h.error_payload["code"] == "ERR_SHADOW_MODE"
