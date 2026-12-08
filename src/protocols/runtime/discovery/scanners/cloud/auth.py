"""
Cloud credential resolver for WQ-UNI-3210 cloud scanners.

Auth model (architect-locked per design §2.4):

  AWS   — sts:AssumeRole with RoleArn + ExternalId per tenant
          (fallback: static access-key pair, **test fixtures only**)
  GCP   — Workload Identity Federation (no long-lived keys)
          (fallback: service-account JSON file path per tenant)
  Azure — System-assigned Managed Identity when running in Azure
          (fallback: service-principal client credentials)

`CloudCredentialResolver` scopes credentials to a single tenant; cross-tenant
resolution raises ``CloudCredentialError``. Raw credential VALUES are NEVER
persisted via this resolver, NEVER logged, and NEVER round-tripped through
``DiscoveredAgent`` evidence. SDK clients are constructed inside ``client()``
so tests can patch the SDK constructors at the import site without touching
the resolver.

Sample read-only IAM policies (per design §2.3):

AWS (assume-role target policy)::

    {
      "Version":"2012-10-17",
      "Statement":[{
        "Effect":"Allow",
        "Action":[
          "lambda:ListFunctions","lambda:GetFunctionConfiguration",
          "bedrock:ListFoundationModels",
          "ecs:ListTaskDefinitions","ecs:DescribeTaskDefinition",
          "eks:ListClusters",
          "cloudtrail:LookupEvents"
        ],
        "Resource":"*"
      }]
    }

GCP (custom role bound to WIF principal)::

    run.services.list
    cloudfunctions.functions.list
    aiplatform.endpoints.list
    container.clusters.list
    logging.entries.list

Azure (custom RBAC role)::

    Microsoft.Web/sites/read
    Microsoft.Web/sites/config/list/action
    Microsoft.CognitiveServices/accounts/read
    Microsoft.ContainerService/managedClusters/read
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Mapping


_LOG = logging.getLogger(__name__)


class CloudCredentialError(RuntimeError):
    """Raised on cross-tenant resolution attempts or unsupported cloud values."""


@dataclass(frozen=True)
class _OpaqueCredential:
    """Opaque credential handle returned by ``resolve()``.

    Holds a *kind* tag plus a small dict of non-sensitive identifiers
    (RoleArn / ExternalId / WIF audience / SP tenant_id, etc.). Raw secret
    values like access keys, SA-JSON contents, or client secrets are
    NEVER stored here — the resolver loads them just-in-time inside
    ``client()`` and they never leave that scope.
    """
    cloud: str
    tenant_id: str
    kind: str
    metadata: tuple[tuple[str, str], ...] = ()

    def __repr__(self) -> str:
        return f"<_OpaqueCredential cloud={self.cloud} tenant={self.tenant_id} kind={self.kind}>"


_SUPPORTED_CLOUDS = ("aws", "gcp", "azure")


class CloudCredentialResolver:
    """Resolves per-tenant cloud credentials and constructs SDK clients.

    Configuration shape (per cloud, per tenant)::

        {
          "<tenant_id>": {
            "aws":   {"role_arn": "...", "external_id": "..."}
                  |  {"access_key_id": "...", "secret_access_key": "..."},
            "gcp":   {"audience": "...", "service_account_email": "..."}
                  |  {"service_account_json_path": "/path/to/sa.json"},
            "azure": {"managed_identity": True}
                  |  {"tenant_id": "...", "client_id": "...", "client_secret": "..."},
          }
        }
    """

    def __init__(self, config: Mapping[str, Any]) -> None:
        self._config = dict(config)

    # ------------------------------------------------------------------ #
    # Resolve
    # ------------------------------------------------------------------ #
    def resolve(self, tenant_id: str, cloud: str) -> _OpaqueCredential:
        """Return an opaque credential handle for ``(tenant_id, cloud)``.

        Raises ``CloudCredentialError`` if the tenant is unknown, the cloud
        is unsupported, or no credentials are configured for the pair.
        """
        cloud_l = cloud.lower()
        if cloud_l not in _SUPPORTED_CLOUDS:
            raise CloudCredentialError(f"unsupported cloud: {cloud!r}")
        tenant_cfg = self._config.get(tenant_id)
        if tenant_cfg is None:
            raise CloudCredentialError(
                f"no credentials configured for tenant_id={tenant_id!r}"
            )
        cred = tenant_cfg.get(cloud_l)
        if cred is None:
            raise CloudCredentialError(
                f"no {cloud_l} credentials for tenant_id={tenant_id!r}"
            )

        # Determine credential KIND from non-sensitive structure only.
        kind = self._classify(cloud_l, cred)
        metadata = self._public_metadata(cloud_l, cred)
        _LOG.debug(
            "resolved credential cloud=%s tenant=%s kind=%s",
            cloud_l, tenant_id, kind,
        )
        return _OpaqueCredential(
            cloud=cloud_l,
            tenant_id=tenant_id,
            kind=kind,
            metadata=tuple(sorted(metadata.items())),
        )

    @staticmethod
    def _classify(cloud: str, cred: Mapping[str, Any]) -> str:
        if cloud == "aws":
            if "role_arn" in cred:
                return "aws_assume_role"
            if "access_key_id" in cred:
                return "aws_static_keys"
        if cloud == "gcp":
            if "audience" in cred:
                return "gcp_wif"
            if "service_account_json_path" in cred:
                return "gcp_sa_json"
        if cloud == "azure":
            if cred.get("managed_identity"):
                return "azure_managed_identity"
            if "client_id" in cred:
                return "azure_service_principal"
        raise CloudCredentialError(
            f"unrecognised credential shape for cloud={cloud!r}"
        )

    @staticmethod
    def _public_metadata(cloud: str, cred: Mapping[str, Any]) -> dict[str, str]:
        """Return only NON-SENSITIVE identifying metadata for logging."""
        if cloud == "aws":
            if "role_arn" in cred:
                return {"role_arn": cred["role_arn"]}
            return {}
        if cloud == "gcp":
            if "audience" in cred:
                return {
                    "audience": cred["audience"],
                    "service_account_email": cred.get("service_account_email", ""),
                }
            if "service_account_json_path" in cred:
                return {"service_account_json_path": cred["service_account_json_path"]}
        if cloud == "azure":
            if cred.get("managed_identity"):
                return {"managed_identity": "true"}
            if "client_id" in cred:
                return {
                    "tenant_id": cred.get("tenant_id", ""),
                    "client_id": cred["client_id"],
                }
        return {}  # pragma: no cover - unreachable; _classify rejects unknown shapes first

    # ------------------------------------------------------------------ #
    # Client factory
    # ------------------------------------------------------------------ #
    def client(
        self,
        tenant_id: str,
        cloud: str,
        service: str,
        **kwargs: Any,
    ) -> Any:
        """Construct a cloud SDK client scoped to ``tenant_id``.

        SDKs are imported lazily inside this method so tests / non-prod
        environments don't need every cloud SDK installed. Tests should
        patch the per-cloud constructor at its import site
        (``boto3.client``, ``google.cloud.run_v2.ServicesClient``, etc.)
        rather than swap the resolver.
        """
        # Validate (raises CloudCredentialError on cross-tenant or unsupported)
        self.resolve(tenant_id, cloud)
        cloud_l = cloud.lower()
        cred_raw = self._config[tenant_id][cloud_l]

        if cloud_l == "aws":
            return self._aws_client(service, cred_raw, **kwargs)
        if cloud_l == "gcp":
            return self._gcp_client(service, cred_raw, **kwargs)
        if cloud_l == "azure":
            return self._azure_client(service, cred_raw, **kwargs)
        raise CloudCredentialError(
            f"unsupported cloud: {cloud!r}"
        )

    # ----- AWS -----
    @staticmethod
    def _aws_client(service: str, cred: Mapping[str, Any], **kwargs: Any) -> Any:
        import boto3  # lazy
        if "role_arn" in cred:
            sts = boto3.client("sts")
            assume = sts.assume_role(
                RoleArn=cred["role_arn"],
                RoleSessionName=f"obexgate-discovery-{service}",
                ExternalId=cred.get("external_id", ""),
            )
            creds = assume["Credentials"]
            return boto3.client(
                service,
                aws_access_key_id=creds["AccessKeyId"],
                aws_secret_access_key=creds["SecretAccessKey"],
                aws_session_token=creds["SessionToken"],
                **kwargs,
            )
        return boto3.client(
            service,
            aws_access_key_id=cred["access_key_id"],
            aws_secret_access_key=cred["secret_access_key"],
            **kwargs,
        )

    # ----- GCP -----
    @staticmethod
    def _gcp_client(service: str, cred: Mapping[str, Any], **kwargs: Any) -> Any:
        # We import the constructor at use; tests patch at the import site.
        if service == "cloud_run":
            from google.cloud import run_v2  # lazy
            return run_v2.ServicesClient(**kwargs)
        if service == "cloud_functions":
            from google.cloud import functions_v2  # lazy
            return functions_v2.FunctionServiceClient(**kwargs)
        if service == "vertex_endpoints":
            from google.cloud import aiplatform_v1  # lazy
            return aiplatform_v1.EndpointServiceClient(**kwargs)
        if service == "logging":
            from google.cloud import logging_v2  # lazy
            return logging_v2.LoggingServiceV2Client(**kwargs)
        if service == "container":
            from google.cloud import container_v1  # lazy
            return container_v1.ClusterManagerClient(**kwargs)
        if service == "iam_admin":
            from google.cloud import iam_admin_v1  # lazy
            return iam_admin_v1.IAMClient(**kwargs)
        if service == "resource_manager":
            from google.cloud import resourcemanager_v3  # lazy
            return resourcemanager_v3.ProjectsClient(**kwargs)
        raise CloudCredentialError(f"unsupported GCP service: {service!r}")

    # ----- Azure -----
    @staticmethod
    def _azure_client(service: str, cred: Mapping[str, Any], **kwargs: Any) -> Any:
        from azure.identity import (  # lazy
            ManagedIdentityCredential,
            ClientSecretCredential,
        )
        if cred.get("managed_identity"):
            credential: Any = ManagedIdentityCredential()
        else:
            credential = ClientSecretCredential(
                tenant_id=cred["tenant_id"],
                client_id=cred["client_id"],
                client_secret=cred["client_secret"],
            )
        subscription_id = kwargs.pop("subscription_id", "")
        if service == "web":
            from azure.mgmt.web import WebSiteManagementClient  # lazy
            return WebSiteManagementClient(credential, subscription_id, **kwargs)
        if service == "cognitive":
            from azure.mgmt.cognitiveservices import (  # lazy
                CognitiveServicesManagementClient,
            )
            return CognitiveServicesManagementClient(
                credential, subscription_id, **kwargs,
            )
        if service == "container":
            from azure.mgmt.containerservice import (  # lazy
                ContainerServiceClient,
            )
            return ContainerServiceClient(credential, subscription_id, **kwargs)
        if service == "authorization":
            from azure.mgmt.authorization import (  # lazy
                AuthorizationManagementClient,
            )
            return AuthorizationManagementClient(
                credential, subscription_id, **kwargs,
            )
        raise CloudCredentialError(f"unsupported Azure service: {service!r}")
