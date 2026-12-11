"""
Tests for runtime.discovery.activation.schema (WQ-UNI-3106).

Coverage target: 100% of schema.py lines.
"""

import pytest
from dataclasses import FrozenInstanceError

from src.protocols.runtime.discovery.activation.schema import (
    SCAN_MODE_ACTIVE,
    SCAN_MODE_PASSIVE,
    CLOUD_PROVIDER_AWS,
    CLOUD_PROVIDER_AZURE,
    CLOUD_PROVIDER_GCP,
    CLOUD_PROVIDER_ON_PREM,
    EnvironmentScope,
    AIRuntimeInventory,
    ScanAuthorization,
    LogSources,
    IdentityFabric,
    ExistingGovernance,
    DeploymentContext,
    DiscoveryActivationConfig,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_env_scope(**kwargs):
    defaults = dict(
        cidr_ranges=("10.0.0.0/8",),
        vpc_vnet_ids=("vpc-abc123",),
        envs_in_scope=("prod",),
    )
    defaults.update(kwargs)
    return EnvironmentScope(**defaults)


def _make_inventory(**kwargs):
    defaults = dict(
        known_ports=(443, 8080),
        custom_endpoints=("https://ai.internal/v1",),
        api_gateway_base_urls=("https://gateway.internal",),
    )
    defaults.update(kwargs)
    return AIRuntimeInventory(**defaults)


def _make_authorization(**kwargs):
    defaults = dict(
        scan_mode=SCAN_MODE_PASSIVE,
        authorized_by="Jane Smith",
        authorized_role="CISO",
        authorized_at="2026-04-30T12:00:00Z",
        scope_limit="Exclude HR systems",
    )
    defaults.update(kwargs)
    return ScanAuthorization(**defaults)


def _make_log_sources(**kwargs):
    defaults = dict(
        vpc_flow_logs=True,
        dns_query_logs=False,
        proxy_egress_logs=True,
        log_export_mechanism="S3",
    )
    defaults.update(kwargs)
    return LogSources(**defaults)


def _make_identity_fabric(**kwargs):
    defaults = dict(
        cloud_provider=CLOUD_PROVIDER_AWS,
        iam_credential_scope="ReadOnly",
    )
    defaults.update(kwargs)
    return IdentityFabric(**defaults)


def _make_existing_governance(**kwargs):
    defaults = dict(
        registered_agent_ids=("agent-001",),
        registration_export_format="json",
    )
    defaults.update(kwargs)
    return ExistingGovernance(**defaults)


def _make_deployment_context(**kwargs):
    defaults = dict(
        topology_tier=1,
        jurisdiction="UK",
        sovereign_constraints="Data must not leave UK",
    )
    defaults.update(kwargs)
    return DeploymentContext(**defaults)


def _make_full_config(**kwargs):
    return DiscoveryActivationConfig(
        environment_scope=kwargs.get("environment_scope", _make_env_scope()),
        ai_runtime_inventory=kwargs.get("ai_runtime_inventory", _make_inventory()),
        scan_authorization=kwargs.get("scan_authorization", _make_authorization()),
        log_sources=kwargs.get("log_sources", _make_log_sources()),
        identity_fabric=kwargs.get("identity_fabric", _make_identity_fabric()),
        existing_governance=kwargs.get("existing_governance", _make_existing_governance()),
        deployment_context=kwargs.get("deployment_context", _make_deployment_context()),
    )


# ---------------------------------------------------------------------------
# EnvironmentScope
# ---------------------------------------------------------------------------

class TestEnvironmentScope:
    def test_construction(self):
        s = _make_env_scope()
        assert s.cidr_ranges == ("10.0.0.0/8",)
        assert s.vpc_vnet_ids == ("vpc-abc123",)
        assert s.envs_in_scope == ("prod",)

    def test_frozen(self):
        s = _make_env_scope()
        with pytest.raises((FrozenInstanceError, AttributeError)):
            s.cidr_ranges = ("192.168.0.0/16",)  # type: ignore[misc]

    def test_empty_tuples_allowed(self):
        s = EnvironmentScope(cidr_ranges=(), vpc_vnet_ids=(), envs_in_scope=())
        assert s.cidr_ranges == ()

    def test_multiple_values(self):
        s = _make_env_scope(
            cidr_ranges=("10.0.0.0/8", "172.16.0.0/12"),
            envs_in_scope=("prod", "staging", "dev"),
        )
        assert len(s.cidr_ranges) == 2
        assert len(s.envs_in_scope) == 3


# ---------------------------------------------------------------------------
# AIRuntimeInventory
# ---------------------------------------------------------------------------

class TestAIRuntimeInventory:
    def test_construction(self):
        inv = _make_inventory()
        assert 443 in inv.known_ports
        assert "https://ai.internal/v1" in inv.custom_endpoints

    def test_frozen(self):
        inv = _make_inventory()
        with pytest.raises((FrozenInstanceError, AttributeError)):
            inv.known_ports = (80,)  # type: ignore[misc]

    def test_empty_tuples(self):
        inv = AIRuntimeInventory(known_ports=(), custom_endpoints=(), api_gateway_base_urls=())
        assert inv.known_ports == ()


# ---------------------------------------------------------------------------
# ScanAuthorization
# ---------------------------------------------------------------------------

class TestScanAuthorization:
    def test_active_mode(self):
        auth = _make_authorization(scan_mode=SCAN_MODE_ACTIVE)
        assert auth.scan_mode == "active"

    def test_passive_mode(self):
        auth = _make_authorization(scan_mode=SCAN_MODE_PASSIVE)
        assert auth.scan_mode == "passive"

    def test_invalid_scan_mode(self):
        with pytest.raises(ValueError, match="scan_mode must be one of"):
            _make_authorization(scan_mode="stealth")

    def test_frozen(self):
        auth = _make_authorization()
        with pytest.raises((FrozenInstanceError, AttributeError)):
            auth.scan_mode = "active"  # type: ignore[misc]

    def test_all_fields_stored(self):
        auth = _make_authorization()
        assert auth.authorized_by == "Jane Smith"
        assert auth.authorized_role == "CISO"
        assert auth.authorized_at == "2026-04-30T12:00:00Z"
        assert auth.scope_limit == "Exclude HR systems"


# ---------------------------------------------------------------------------
# LogSources
# ---------------------------------------------------------------------------

class TestLogSources:
    def test_construction(self):
        ls = _make_log_sources()
        assert ls.vpc_flow_logs is True
        assert ls.dns_query_logs is False
        assert ls.proxy_egress_logs is True
        assert ls.log_export_mechanism == "S3"

    def test_frozen(self):
        ls = _make_log_sources()
        with pytest.raises((FrozenInstanceError, AttributeError)):
            ls.vpc_flow_logs = False  # type: ignore[misc]

    def test_all_false(self):
        ls = LogSources(
            vpc_flow_logs=False,
            dns_query_logs=False,
            proxy_egress_logs=False,
            log_export_mechanism="none",
        )
        assert ls.vpc_flow_logs is False


# ---------------------------------------------------------------------------
# IdentityFabric
# ---------------------------------------------------------------------------

class TestIdentityFabric:
    def test_aws(self):
        f = _make_identity_fabric(cloud_provider=CLOUD_PROVIDER_AWS)
        assert f.cloud_provider == "aws"

    def test_azure(self):
        f = _make_identity_fabric(cloud_provider=CLOUD_PROVIDER_AZURE)
        assert f.cloud_provider == "azure"

    def test_gcp(self):
        f = _make_identity_fabric(cloud_provider=CLOUD_PROVIDER_GCP)
        assert f.cloud_provider == "gcp"

    def test_on_prem(self):
        f = _make_identity_fabric(cloud_provider=CLOUD_PROVIDER_ON_PREM)
        assert f.cloud_provider == "on_prem"

    def test_invalid_provider(self):
        with pytest.raises(ValueError, match="cloud_provider must be one of"):
            _make_identity_fabric(cloud_provider="oracle")

    def test_frozen(self):
        f = _make_identity_fabric()
        with pytest.raises((FrozenInstanceError, AttributeError)):
            f.cloud_provider = "gcp"  # type: ignore[misc]

    def test_iam_scope_stored(self):
        f = _make_identity_fabric(iam_credential_scope="FullAdmin")
        assert f.iam_credential_scope == "FullAdmin"


# ---------------------------------------------------------------------------
# ExistingGovernance
# ---------------------------------------------------------------------------

class TestExistingGovernance:
    def test_construction(self):
        g = _make_existing_governance()
        assert g.registered_agent_ids == ("agent-001",)
        assert g.registration_export_format == "json"

    def test_frozen(self):
        g = _make_existing_governance()
        with pytest.raises((FrozenInstanceError, AttributeError)):
            g.registration_export_format = "csv"  # type: ignore[misc]

    def test_empty_ids(self):
        g = ExistingGovernance(registered_agent_ids=(), registration_export_format="csv")
        assert g.registered_agent_ids == ()


# ---------------------------------------------------------------------------
# DeploymentContext
# ---------------------------------------------------------------------------

class TestDeploymentContext:
    def test_valid_tiers(self):
        for tier in (1, 2, 3, 4):
            ctx = _make_deployment_context(topology_tier=tier)
            assert ctx.topology_tier == tier

    def test_invalid_tier_zero(self):
        with pytest.raises(ValueError, match="topology_tier must be 1, 2, 3, or 4"):
            _make_deployment_context(topology_tier=0)

    def test_invalid_tier_five(self):
        with pytest.raises(ValueError, match="topology_tier must be 1, 2, 3, or 4"):
            _make_deployment_context(topology_tier=5)

    def test_frozen(self):
        ctx = _make_deployment_context()
        with pytest.raises((FrozenInstanceError, AttributeError)):
            ctx.topology_tier = 2  # type: ignore[misc]

    def test_all_fields_stored(self):
        ctx = _make_deployment_context(jurisdiction="EU", sovereign_constraints="GDPR applies")
        assert ctx.jurisdiction == "EU"
        assert ctx.sovereign_constraints == "GDPR applies"


# ---------------------------------------------------------------------------
# DiscoveryActivationConfig
# ---------------------------------------------------------------------------

class TestDiscoveryActivationConfig:
    def test_construction(self):
        config = _make_full_config()
        assert isinstance(config.environment_scope, EnvironmentScope)
        assert isinstance(config.ai_runtime_inventory, AIRuntimeInventory)
        assert isinstance(config.scan_authorization, ScanAuthorization)
        assert isinstance(config.log_sources, LogSources)
        assert isinstance(config.identity_fabric, IdentityFabric)
        assert isinstance(config.existing_governance, ExistingGovernance)
        assert isinstance(config.deployment_context, DeploymentContext)

    def test_frozen(self):
        config = _make_full_config()
        with pytest.raises((FrozenInstanceError, AttributeError)):
            config.environment_scope = _make_env_scope()  # type: ignore[misc]

    def test_all_sections_accessible(self):
        config = _make_full_config()
        assert config.scan_authorization.scan_mode == "passive"
        assert config.identity_fabric.cloud_provider == "aws"
        assert config.deployment_context.topology_tier == 1
