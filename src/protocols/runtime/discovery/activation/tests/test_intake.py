"""
Tests for runtime.discovery.activation.intake (WQ-UNI-3106).

Coverage target: 100% of intake.py lines.
"""

import pytest

from src.protocols.runtime.discovery.activation.schema import (
    SCAN_MODE_PASSIVE,
    CLOUD_PROVIDER_AWS,
    EnvironmentScope,
    AIRuntimeInventory,
    ScanAuthorization,
    LogSources,
    IdentityFabric,
    ExistingGovernance,
    DeploymentContext,
    DiscoveryActivationConfig,
)
from src.protocols.runtime.discovery.activation.intake import submit_activation


def _make_config() -> DiscoveryActivationConfig:
    return DiscoveryActivationConfig(
        environment_scope=EnvironmentScope(
            cidr_ranges=("10.0.0.0/8",),
            vpc_vnet_ids=("vpc-test",),
            envs_in_scope=("prod",),
        ),
        ai_runtime_inventory=AIRuntimeInventory(
            known_ports=(443,),
            custom_endpoints=("https://ai.internal",),
            api_gateway_base_urls=("https://gw.internal",),
        ),
        scan_authorization=ScanAuthorization(
            scan_mode=SCAN_MODE_PASSIVE,
            authorized_by="Test User",
            authorized_role="CISO",
            authorized_at="2026-04-30T00:00:00Z",
            scope_limit="None",
        ),
        log_sources=LogSources(
            vpc_flow_logs=True,
            dns_query_logs=True,
            proxy_egress_logs=False,
            log_export_mechanism="CloudWatch",
        ),
        identity_fabric=IdentityFabric(
            cloud_provider=CLOUD_PROVIDER_AWS,
            iam_credential_scope="ReadOnly",
        ),
        existing_governance=ExistingGovernance(
            registered_agent_ids=(),
            registration_export_format="json",
        ),
        deployment_context=DeploymentContext(
            topology_tier=2,
            jurisdiction="US",
            sovereign_constraints="None",
        ),
    )


class TestSubmitActivation:
    def test_confirmed_true_returns_config(self):
        config = _make_config()
        result = submit_activation(config, confirmed_by_practitioner=True)
        assert result is config

    def test_confirmed_false_raises(self):
        config = _make_config()
        with pytest.raises(ValueError, match="practitioner confirmation required"):
            submit_activation(config, confirmed_by_practitioner=False)

    def test_confirmed_required_as_keyword(self):
        """confirmed_by_practitioner must be passed as a keyword argument."""
        config = _make_config()
        # Positional call should raise TypeError (keyword-only enforcement)
        with pytest.raises(TypeError):
            submit_activation(config, True)  # type: ignore[call-arg]

    def test_return_value_is_identical_object(self):
        config = _make_config()
        result = submit_activation(config, confirmed_by_practitioner=True)
        assert result is config

    def test_config_unchanged_after_submit(self):
        config = _make_config()
        result = submit_activation(config, confirmed_by_practitioner=True)
        assert result.deployment_context.topology_tier == 2
        assert result.scan_authorization.scan_mode == "passive"
