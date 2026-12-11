"""Tests for the WQ-UNI-3212 additive extension of auth.py.

Covers the new GCP services (``iam_admin``, ``resource_manager``) and the
new Azure ``authorization`` service. Existing service contracts are not
changed by 3212 so are not retested here (covered in test_auth.py).
"""

from __future__ import annotations

import sys
import types
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.discovery.scanners.cloud.auth import (
    CloudCredentialError,
    CloudCredentialResolver,
)


_TEST_CONFIG = {
    "tenant-a": {
        "aws":   {"role_arn": "arn:aws:iam::1:role/r", "external_id": "x"},
        "gcp":   {"audience": "//x", "service_account_email": "x@y"},
        "azure": {"managed_identity": True},
    },
    "tenant-b": {
        "azure": {
            "tenant_id": "tid", "client_id": "cid", "client_secret": "shh",
        },
    },
}


def _install_fake_module(monkeypatch, name: str, attrs: dict):
    mod = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(mod, k, v)
    parts = name.split(".")
    for i in range(1, len(parts)):
        parent = ".".join(parts[:i])
        if parent not in sys.modules:
            monkeypatch.setitem(sys.modules, parent, types.ModuleType(parent))
    monkeypatch.setitem(sys.modules, name, mod)
    return mod


def test_gcp_client_iam_admin(monkeypatch):
    sentinel = MagicMock(name="iam_client")
    _install_fake_module(monkeypatch, "google.cloud.iam_admin_v1", {
        "IAMClient": MagicMock(return_value=sentinel),
    })
    r = CloudCredentialResolver(_TEST_CONFIG)
    out = r.client("tenant-a", "gcp", "iam_admin")
    assert out is sentinel


def test_gcp_client_resource_manager(monkeypatch):
    sentinel = MagicMock(name="rm_client")
    _install_fake_module(monkeypatch, "google.cloud.resourcemanager_v3", {
        "ProjectsClient": MagicMock(return_value=sentinel),
    })
    r = CloudCredentialResolver(_TEST_CONFIG)
    out = r.client("tenant-a", "gcp", "resource_manager")
    assert out is sentinel


def test_azure_client_authorization_managed_identity(monkeypatch):
    _install_fake_module(monkeypatch, "azure.identity", {
        "ManagedIdentityCredential": MagicMock(),
        "ClientSecretCredential": MagicMock(),
    })
    fake_auth = MagicMock(name="AuthorizationManagementClient")
    _install_fake_module(monkeypatch, "azure.mgmt.authorization", {
        "AuthorizationManagementClient": fake_auth,
    })
    r = CloudCredentialResolver(_TEST_CONFIG)
    out = r.client("tenant-a", "azure", "authorization", subscription_id="sub")
    assert out is fake_auth.return_value


def test_azure_client_authorization_service_principal(monkeypatch):
    _install_fake_module(monkeypatch, "azure.identity", {
        "ManagedIdentityCredential": MagicMock(),
        "ClientSecretCredential": MagicMock(),
    })
    fake_auth = MagicMock(name="AuthorizationManagementClient")
    _install_fake_module(monkeypatch, "azure.mgmt.authorization", {
        "AuthorizationManagementClient": fake_auth,
    })
    r = CloudCredentialResolver(_TEST_CONFIG)
    out = r.client("tenant-b", "azure", "authorization", subscription_id="sub")
    assert out is fake_auth.return_value


def test_gcp_unsupported_service_still_raises(monkeypatch):
    r = CloudCredentialResolver(_TEST_CONFIG)
    with pytest.raises(CloudCredentialError):
        r.client("tenant-a", "gcp", "no_such_service")


def test_azure_unsupported_service_still_raises(monkeypatch):
    _install_fake_module(monkeypatch, "azure.identity", {
        "ManagedIdentityCredential": MagicMock(),
        "ClientSecretCredential": MagicMock(),
    })
    r = CloudCredentialResolver(_TEST_CONFIG)
    with pytest.raises(CloudCredentialError):
        r.client("tenant-a", "azure", "no_such_service", subscription_id="sub")
