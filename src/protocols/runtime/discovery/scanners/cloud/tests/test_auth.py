"""Tests for runtime.discovery.scanners.cloud.auth (WQ-UNI-3210).

Validates:
  - per-cloud credential classification (assume-role / WIF / managed identity / SP)
  - cross-tenant resolution raises CloudCredentialError
  - unsupported cloud / unrecognised credential shape raises
  - raw credential VALUES never leak into log capture
  - SDK client construction lazy-imports SDKs and never logs raw secrets
"""

from __future__ import annotations

import logging
import sys
import types
from unittest.mock import MagicMock, patch

import pytest

from src.protocols.runtime.discovery.scanners.cloud.auth import (
    CloudCredentialError,
    CloudCredentialResolver,
)


_TEST_CONFIG = {
    "tenant-a": {
        "aws":   {"role_arn": "arn:aws:iam::111:role/r", "external_id": "EXTID"},
        "gcp":   {"audience": "//iam.googleapis.com/wif", "service_account_email": "x@y"},
        "azure": {"managed_identity": True},
    },
    "tenant-b": {
        "aws":   {"access_key_id": "AKIA_TESTONLY", "secret_access_key": "S3CR3T_TESTONLY"},
        "gcp":   {"service_account_json_path": "/tmp/sa.json"},
        "azure": {"tenant_id": "tid", "client_id": "cid", "client_secret": "shh-TESTONLY"},
    },
}


def test_resolve_aws_assume_role():
    r = CloudCredentialResolver(_TEST_CONFIG)
    cred = r.resolve("tenant-a", "aws")
    assert cred.kind == "aws_assume_role"
    assert dict(cred.metadata)["role_arn"] == "arn:aws:iam::111:role/r"


def test_resolve_aws_static_keys():
    r = CloudCredentialResolver(_TEST_CONFIG)
    cred = r.resolve("tenant-b", "aws")
    assert cred.kind == "aws_static_keys"
    # Static-key path returns no public metadata at all (no leak).
    assert cred.metadata == ()


def test_resolve_gcp_wif():
    cred = CloudCredentialResolver(_TEST_CONFIG).resolve("tenant-a", "gcp")
    assert cred.kind == "gcp_wif"


def test_resolve_gcp_sa_json():
    cred = CloudCredentialResolver(_TEST_CONFIG).resolve("tenant-b", "gcp")
    assert cred.kind == "gcp_sa_json"


def test_resolve_azure_managed_identity():
    cred = CloudCredentialResolver(_TEST_CONFIG).resolve("tenant-a", "azure")
    assert cred.kind == "azure_managed_identity"


def test_resolve_azure_service_principal():
    cred = CloudCredentialResolver(_TEST_CONFIG).resolve("tenant-b", "azure")
    assert cred.kind == "azure_service_principal"


def test_unsupported_cloud_raises():
    with pytest.raises(CloudCredentialError):
        CloudCredentialResolver(_TEST_CONFIG).resolve("tenant-a", "alibaba")


def test_unknown_tenant_raises():
    with pytest.raises(CloudCredentialError):
        CloudCredentialResolver(_TEST_CONFIG).resolve("ghost", "aws")


def test_missing_cloud_for_tenant_raises():
    cfg = {"tenant-a": {"aws": {"role_arn": "x"}}}
    with pytest.raises(CloudCredentialError):
        CloudCredentialResolver(cfg).resolve("tenant-a", "gcp")


def test_unrecognised_credential_shape_raises():
    cfg = {"t": {"aws": {"unknown_key": "x"}}}
    with pytest.raises(CloudCredentialError):
        CloudCredentialResolver(cfg).resolve("t", "aws")
    cfg2 = {"t": {"gcp": {"unknown_key": "x"}}}
    with pytest.raises(CloudCredentialError):
        CloudCredentialResolver(cfg2).resolve("t", "gcp")
    cfg3 = {"t": {"azure": {"unknown_key": "x"}}}
    with pytest.raises(CloudCredentialError):
        CloudCredentialResolver(cfg3).resolve("t", "azure")


def test_no_secret_value_in_log_capture(caplog):
    caplog.set_level(logging.DEBUG, logger="runtime.discovery.scanners.cloud.auth")
    r = CloudCredentialResolver(_TEST_CONFIG)
    r.resolve("tenant-b", "aws")
    r.resolve("tenant-b", "azure")
    blob = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "AKIA_TESTONLY" not in blob
    assert "S3CR3T_TESTONLY" not in blob
    assert "shh-TESTONLY" not in blob


def test_public_metadata_excludes_secrets():
    r = CloudCredentialResolver(_TEST_CONFIG)
    blob_a = repr(r.resolve("tenant-a", "azure"))
    blob_b = repr(r.resolve("tenant-b", "azure"))
    blob_static = repr(r.resolve("tenant-b", "aws"))
    for hay in (blob_a, blob_b, blob_static):
        assert "shh-TESTONLY" not in hay
        assert "S3CR3T_TESTONLY" not in hay
        assert "AKIA_TESTONLY" not in hay


# ---------------------------------------------------------------------- #
# client() — lazy SDK construction. We patch the import sites.
# ---------------------------------------------------------------------- #

def test_aws_client_assume_role_constructs_sts_then_service():
    fake_sts = MagicMock()
    fake_sts.assume_role.return_value = {
        "Credentials": {
            "AccessKeyId": "TEMP_AK",
            "SecretAccessKey": "TEMP_SK",
            "SessionToken": "TOK",
        }
    }
    fake_service = MagicMock(name="lambda_client")
    fake_boto3 = types.SimpleNamespace(
        client=MagicMock(side_effect=[fake_sts, fake_service])
    )
    with patch.dict(sys.modules, {"boto3": fake_boto3}):
        r = CloudCredentialResolver(_TEST_CONFIG)
        out = r.client("tenant-a", "aws", "lambda", region_name="us-east-1")
    assert out is fake_service
    fake_sts.assume_role.assert_called_once()


def test_aws_client_static_keys():
    fake_service = MagicMock(name="lambda_client")
    fake_boto3 = types.SimpleNamespace(client=MagicMock(return_value=fake_service))
    with patch.dict(sys.modules, {"boto3": fake_boto3}):
        r = CloudCredentialResolver(_TEST_CONFIG)
        out = r.client("tenant-b", "aws", "lambda", region_name="us-east-1")
    assert out is fake_service


def _install_fake_module(monkeypatch, name: str, attrs: dict):
    mod = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(mod, k, v)
    # google.cloud.X modules need parent packages
    parts = name.split(".")
    for i in range(1, len(parts)):
        parent = ".".join(parts[:i])
        if parent not in sys.modules:
            monkeypatch.setitem(sys.modules, parent, types.ModuleType(parent))
    monkeypatch.setitem(sys.modules, name, mod)
    return mod


@pytest.mark.parametrize(
    "service,module_name,attr",
    [
        ("cloud_run",         "google.cloud.run_v2",         "ServicesClient"),
        ("cloud_functions",   "google.cloud.functions_v2",   "FunctionServiceClient"),
        ("vertex_endpoints",  "google.cloud.aiplatform_v1",  "EndpointServiceClient"),
        ("logging",           "google.cloud.logging_v2",     "LoggingServiceV2Client"),
        ("container",         "google.cloud.container_v1",   "ClusterManagerClient"),
    ],
)
def test_gcp_client_each_service(monkeypatch, service, module_name, attr):
    sentinel = MagicMock(name=service)
    _install_fake_module(monkeypatch, module_name, {attr: MagicMock(return_value=sentinel)})
    r = CloudCredentialResolver(_TEST_CONFIG)
    out = r.client("tenant-a", "gcp", service)
    assert out is sentinel


def test_gcp_client_unsupported_service_raises(monkeypatch):
    r = CloudCredentialResolver(_TEST_CONFIG)
    with pytest.raises(CloudCredentialError):
        r.client("tenant-a", "gcp", "nope")


def test_azure_client_managed_identity_web(monkeypatch):
    fake_cred_class = MagicMock(name="ManagedIdentityCredential")
    fake_sp_class = MagicMock(name="ClientSecretCredential")
    _install_fake_module(monkeypatch, "azure.identity", {
        "ManagedIdentityCredential": fake_cred_class,
        "ClientSecretCredential": fake_sp_class,
    })
    fake_web = MagicMock(name="WebSiteManagementClient")
    _install_fake_module(monkeypatch, "azure.mgmt.web", {
        "WebSiteManagementClient": fake_web,
    })
    r = CloudCredentialResolver(_TEST_CONFIG)
    out = r.client("tenant-a", "azure", "web", subscription_id="sub")
    assert out is fake_web.return_value
    fake_cred_class.assert_called_once()
    fake_sp_class.assert_not_called()


def test_azure_client_service_principal_cognitive(monkeypatch):
    fake_cred_class = MagicMock(name="ManagedIdentityCredential")
    fake_sp_class = MagicMock(name="ClientSecretCredential")
    _install_fake_module(monkeypatch, "azure.identity", {
        "ManagedIdentityCredential": fake_cred_class,
        "ClientSecretCredential": fake_sp_class,
    })
    fake_cog = MagicMock(name="CognitiveServicesManagementClient")
    _install_fake_module(monkeypatch, "azure.mgmt.cognitiveservices", {
        "CognitiveServicesManagementClient": fake_cog,
    })
    r = CloudCredentialResolver(_TEST_CONFIG)
    out = r.client("tenant-b", "azure", "cognitive", subscription_id="sub")
    assert out is fake_cog.return_value
    fake_sp_class.assert_called_once()


def test_azure_client_container(monkeypatch):
    _install_fake_module(monkeypatch, "azure.identity", {
        "ManagedIdentityCredential": MagicMock(),
        "ClientSecretCredential": MagicMock(),
    })
    fake_aks = MagicMock(name="ContainerServiceClient")
    _install_fake_module(monkeypatch, "azure.mgmt.containerservice", {
        "ContainerServiceClient": fake_aks,
    })
    r = CloudCredentialResolver(_TEST_CONFIG)
    out = r.client("tenant-a", "azure", "container", subscription_id="sub")
    assert out is fake_aks.return_value


def test_opaque_credential_repr_is_non_sensitive():
    r = CloudCredentialResolver(_TEST_CONFIG)
    cred = r.resolve("tenant-a", "aws")
    text = repr(cred)
    assert text.startswith("<_OpaqueCredential")
    assert "cloud=aws" in text
    assert "tenant=tenant-a" in text
    assert "kind=aws_assume_role" in text


def test_client_unsupported_cloud_raises_after_resolve_bypass(monkeypatch):
    """Exercise the final `raise` in client() by neutralising resolve()'s guard.

    The raise is defence-in-depth: under normal flow resolve() rejects unknown
    clouds first. We bypass resolve() to reach the trailing branch and confirm
    it still raises CloudCredentialError.
    """
    cfg = dict(_TEST_CONFIG)
    cfg["tenant-a"] = dict(cfg["tenant-a"])
    cfg["tenant-a"]["alibaba"] = {"some": "shape"}
    r = CloudCredentialResolver(cfg)
    monkeypatch.setattr(r, "resolve", lambda tenant_id, cloud: None)
    with pytest.raises(CloudCredentialError, match="unsupported cloud"):
        r.client("tenant-a", "alibaba", "service")


def test_azure_client_unsupported_service(monkeypatch):
    _install_fake_module(monkeypatch, "azure.identity", {
        "ManagedIdentityCredential": MagicMock(),
        "ClientSecretCredential": MagicMock(),
    })
    r = CloudCredentialResolver(_TEST_CONFIG)
    with pytest.raises(CloudCredentialError):
        r.client("tenant-a", "azure", "nope", subscription_id="sub")
