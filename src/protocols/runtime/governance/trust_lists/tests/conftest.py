"""
Pytest fixtures for trust_lists tests.

Generates the fixture bundle lazily if any file is missing; generation
is deterministic and idempotent. Generator code is in fixture_builder.py
and is intentionally outside the runtime/ import surface.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.protocols.runtime.governance.trust_lists.tests.fixture_builder import (
    build_all_fixtures,
)


FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session", autouse=True)
def _ensure_fixtures() -> Path:
    build_all_fixtures(FIXTURES_DIR)
    return FIXTURES_DIR


@pytest.fixture(scope="session")
def fixtures_dir() -> Path:
    build_all_fixtures(FIXTURES_DIR)
    return FIXTURES_DIR


@pytest.fixture(scope="session")
def test_ca_cert_pem(fixtures_dir: Path) -> bytes:
    return (fixtures_dir / "test_ca" / "ca.cert.pem").read_bytes()
