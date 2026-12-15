"""
conftest.py — WQ-UNI-295.4 ledger test fixtures.

Imports all shared fixtures from tests/dispatch/gate/conftest.py so they
are available to tests in tests/dispatch/ledger/ without requiring an
explicit import path change.
"""

from __future__ import annotations

# Re-export all shared fixtures from gate conftest.
from tests.dispatch.gate.conftest import *  # noqa: F401, F403
