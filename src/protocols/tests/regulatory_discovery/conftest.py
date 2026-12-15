"""Shared fixtures for regulatory_discovery tests."""

from __future__ import annotations

from typing import Any, Dict

import pytest

from src.protocols.runtime.regulatory_discovery.pack import PackVersion, RegulatoryPack


def make_pack(
    *,
    pack_id: str = "eu-ai-act",
    jurisdiction: str = "EU",
    regime_family: str = "ai",
    rules=None,
    signature: str = "placeholder-sig",
) -> RegulatoryPack:
    return RegulatoryPack(
        pack_id=pack_id,
        pack_version=PackVersion.parse("2026.4.23+art52"),
        schema_version=PackVersion.parse("1.0.0"),
        jurisdiction=jurisdiction,
        regime_family=regime_family,
        effective_from="2026-04-23",
        effective_until=None,
        applicability_rules=tuple(rules or [{"field": "deployment_jurisdictions",
                                              "op": "contains", "value": "EU"}]),
        precedence_hints={},
        controls_ref="runtime/compliance/eu_ai_act/",
        signature=signature,
        provenance={"source_url": "https://example.invalid", "author": "test"},
    )


@pytest.fixture
def eu_pack():
    return make_pack()


@pytest.fixture
def uk_pack():
    return make_pack(
        pack_id="uk-ai-reg",
        jurisdiction="UK",
        rules=[{"field": "deployment_jurisdictions", "op": "contains", "value": "UK"}],
    )


@pytest.fixture
def base_intake() -> Dict[str, Any]:
    return {
        "tenant_jurisdiction": "EU",
        "data_subject_jurisdictions": ["EU"],
        "deployment_jurisdictions": ["EU"],
        "sector": "health",
        "data_classes": ["personal"],
        "deployment_model": "on_prem",
        "user_population_includes_eu": True,
        "user_population_includes_uk": False,
        "indigenous_data_in_scope": False,
        "agentic_capability_present": True,
    }
