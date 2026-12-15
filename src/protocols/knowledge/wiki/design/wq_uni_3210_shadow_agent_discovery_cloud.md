# WQ-UNI-3210 — Shadow AI Scanner: Cloud-Side Surfaces (Architect Design)

**Date:** 2026-05-08
**Author:** Architect
**Status:** Engineering-ready
**Lane:** A (new subsystem extension — `runtime/discovery/scanners/cloud/`)
**Parent:** WQ-UNI-3209 (closed) — host-process / api-key scanner
**IP boundary:** Kojie IP only — no EVF / PRISM coupling

## 1. Context audit

Existing surface (post WQ-UNI-3091 + WQ-UNI-3209):

- `runtime/discovery/scanner.py` — `ScannerProvider` ABC (`provider_name` + `scan(environment_id) -> list[DiscoveredAgent]`)
- `runtime/discovery/schema.py` — `DiscoveredAgent`, `ScanResult`, `RegistrationStatus`, `RiskClassification`
- `runtime/discovery/schema_extensions.py` — `HostProcessObservation`, `ApiKeyObservation`, `ReconciliationDiff` (3209)
- `runtime/discovery/scanners/` — `__init__.py`, `host_process.py`, `api_key_inventory.py`. **No `cloud/` subdir present** (audit confirmed).
- `runtime/discovery/witness_bridge.py` — `WitnessBridge.emit(agent)` (3091); reused, not extended.
- `runtime/discovery/persistence.py` — tenant partition `runtime_state/<tenant_id>/discovery/` (3209).

Note: `runtime/discovery/cloud_providers/` (3091) provides discovery-shaped *cloud connectors* used by `CloudAPIScanner` for ML-endpoint enumeration. WQ-UNI-3210 adds **agent-shaped workload** detection (Lambda + Bedrock invocations, Cloud Run + Vertex, Functions + Azure OpenAI), which is a different surface and lives under `runtime/discovery/scanners/cloud/` per PS handoff. We do NOT modify `cloud_providers/`.

## 2. Decisions (the seven required)

### 2.1 SDK choices (exact packages, pinned at requirements time by Engineering)

| Cloud | Packages | Notes |
|---|---|---|
| AWS | `boto3`, `botocore` | already transitively present via 3091 cloud_providers; reuse import surface |
| GCP | `google-cloud-run`, `google-cloud-functions`, `google-cloud-aiplatform`, `google-cloud-container`, `google-cloud-logging` | one client per surface; lazy-imported inside provider |
| Azure | `azure-mgmt-web`, `azure-mgmt-cognitiveservices`, `azure-mgmt-containerservice`, `azure-identity` | `azure-identity` for Managed Identity / SP credentials |

All SDK clients are constructed inside `CloudCredentialResolver.client(...)` so tests can swap them with `unittest.mock.MagicMock`. No live network in CI.

### 2.2 Detection signatures per cloud (MVP v1)

**AWS (`AwsCloudScanner`):**

| Surface | API call | Heuristic |
|---|---|---|
| Lambda | `lambda.list_functions` (paginated) → `lambda.get_function_configuration` per fn | Env vars match `OPENAI_API_KEY|ANTHROPIC_API_KEY|BEDROCK_*|AZURE_OPENAI_*`; layers/runtimes referencing `bedrock-runtime`, `langchain`, `anthropic`, `openai` |
| Bedrock (control-plane proof) | `bedrock.list_foundation_models` | Non-empty list = tenant has Bedrock access; recorded as `CloudWorkloadObservation(surface="bedrock_models")` |
| Bedrock (invocation proof) | `cloudtrail.lookup_events(EventName="InvokeModel")` time-bounded last 24h | Each principal seen invoking Bedrock → `DiscoveredAgent` |
| ECS | `ecs.list_task_definitions` → `ecs.describe_task_definition` | Container env / image references same SDK heuristics as Lambda |
| EKS | `eks.list_clusters` | Cluster surfaced; **pod-spec walk DEFERRED (out)** |

**GCP (`GcpCloudScanner`):**

| Surface | API call | Heuristic |
|---|---|---|
| Cloud Run | `run_v2.ServicesClient.list_services` per region | Container env vars + image string; SDK heuristics |
| Cloud Functions | `functions_v2.FunctionServiceClient.list_functions` | Env vars + source-archive metadata |
| Vertex AI (proof) | `aiplatform_v1.EndpointServiceClient.list_endpoints` | Each endpoint = `DiscoveredAgent(surface="vertex_endpoint")` |
| Vertex AI (invocation proof) | `logging_v2.LoggingServiceV2Client.list_log_entries` filter `resource.type="aiplatform.googleapis.com/Endpoint"` 24h | Principal seen calling Vertex |
| GKE | `container_v1.ClusterManagerClient.list_clusters` | Cluster surfaced; **workload walk DEFERRED** |

**Azure (`AzureCloudScanner`):**

| Surface | API call | Heuristic |
|---|---|---|
| App Service / Functions | `WebSiteManagementClient.web_apps.list` → `list_application_settings` | App settings (env) match SDK heuristics |
| Azure OpenAI | `CognitiveServicesManagementClient.accounts.list` filter `kind == "OpenAI"` | Each account = `DiscoveredAgent(surface="azure_openai_account")` |
| AKS | `ContainerServiceClient.managed_clusters.list` | Cluster surfaced; **workload walk DEFERRED** |

### 2.3 Read-only IAM specs (sample policies — design-doc required)

**AWS** (assume-role target policy, customer-attached):
```json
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
```
No `Create*`, `Update*`, `Delete*`, `Put*`, `kms:Decrypt`, `secretsmanager:GetSecretValue`. Trust policy uses `sts:ExternalId` per AWS confused-deputy guidance.

**GCP** (custom role bound to WIF principal):
```
run.services.list
cloudfunctions.functions.list
aiplatform.endpoints.list
container.clusters.list
logging.entries.list
```

**Azure** (custom RBAC role):
```
Microsoft.Web/sites/read
Microsoft.Web/sites/config/list/action      # required for app settings; read-flavoured
Microsoft.CognitiveServices/accounts/read
Microsoft.ContainerService/managedClusters/read
```

### 2.4 Auth model

| Cloud | Primary | Fallback |
|---|---|---|
| AWS | `sts:AssumeRole` with `RoleArn` + `ExternalId` (per-tenant) | Static access-key pair (test fixtures only; never in prod config schema) |
| GCP | Workload Identity Federation (no long-lived keys) | Service-account JSON file path (per-tenant) |
| Azure | System-assigned Managed Identity (when running in Azure) | Service-principal client-credentials (`tenant_id`, `client_id`, `client_secret`) |

`CloudCredentialResolver.resolve(tenant_id, cloud)` returns an opaque credential object the per-cloud scanner passes into its SDK client factory. **Credentials are NEVER persisted to discovery output, NEVER logged, and never round-tripped through `DiscoveredAgent` evidence.** Test asserts on log-capture + persisted JSON.

### 2.5 Rate limiting + pagination

- Per-cloud token-bucket in `runtime/discovery/scanners/cloud/rate_limit.py`. Default rates (architect-locked, override via config):
  - AWS: 5 rps, burst 10
  - GCP: 10 rps, burst 20
  - Azure: 5 rps, burst 10
- Each list call paginates to completion using SDK-native paginators (`boto3` `get_paginator`, GCP `pages` iterator, Azure `by_page()`).
- On rate-limit exception (`ThrottlingException` / `429` / `TooManyRequests`), exponential backoff with jitter, max 3 retries; on persistent failure, return `ScanResult(status="partial", reason=...)` — partial scans are valid output, not failures.

### 2.6 Mock-SDK test pattern

- AWS: prefer `moto` where the surface is covered (Lambda, ECS, EKS, CloudTrail `lookup_events` mocked manually). For Bedrock (no moto coverage), use `unittest.mock.MagicMock` returning fixture JSON from `tests/fixtures/aws_bedrock_*.json`.
- GCP: pure `unittest.mock`; fixture files at `tests/fixtures/gcp_<surface>_*.json`. Each Google client constructor is patched at the import site inside the scanner module.
- Azure: pure `unittest.mock`; fixture files at `tests/fixtures/azure_<surface>_*.json`.
- **No live network calls in any test.** A pytest marker `@pytest.mark.live_cloud` is reserved for human-run smoke tests; CI never selects it.

### 2.7 MVP scope per cloud (v1 in-scope vs deferred)

| Cloud | v1 in | v1 out (deferred) |
|---|---|---|
| AWS | Lambda, Bedrock control + CloudTrail invoke lookup, ECS, EKS cluster surface | EKS pod-spec walk; SageMaker; Bedrock Agents resource type; Step Functions |
| GCP | Cloud Run, Cloud Functions, Vertex Endpoints + log filter, GKE cluster surface | GKE workload walk; Workflows; Document AI; Dialogflow |
| Azure | App Service / Functions, Azure OpenAI accounts, AKS cluster surface | AKS workload walk; ML Workspaces; Container Apps; Logic Apps |

## 3. Module layout

```
runtime/discovery/scanners/cloud/
  __init__.py
  auth.py                  # CloudCredentialResolver
  rate_limit.py            # TokenBucket, per-cloud defaults
  aws.py                   # AwsCloudScanner(ScannerProvider)
  gcp.py                   # GcpCloudScanner(ScannerProvider)
  azure.py                 # AzureCloudScanner(ScannerProvider)
runtime/discovery/scanners/cloud/tests/
  __init__.py
  test_auth.py
  test_rate_limit.py
  test_aws.py
  test_gcp.py
  test_azure.py
  fixtures/
    aws_lambda_list.json
    aws_bedrock_models.json
    aws_cloudtrail_invoke.json
    aws_ecs_taskdefs.json
    aws_eks_clusters.json
    gcp_run_services.json
    gcp_functions_list.json
    gcp_vertex_endpoints.json
    gcp_logging_entries.json
    gcp_gke_clusters.json
    azure_webapps_list.json
    azure_webapp_appsettings.json
    azure_cognitive_accounts.json
    azure_aks_clusters.json
runtime/discovery/schema_extensions.py    # AMENDED — add CloudWorkloadObservation
```

`schema_extensions.py` gets one additive dataclass; existing 3209 dataclasses are NOT modified.

```python
@dataclass(frozen=True)
class CloudWorkloadObservation:
    cloud: str                     # "aws" | "gcp" | "azure"
    surface: str                   # e.g. "lambda" | "cloud_run" | "azure_openai_account"
    resource_id: str               # ARN / fully-qualified resource name / Azure resource ID
    region: str
    detected_sdks: tuple[str, ...]
    env_var_names: tuple[str, ...] # names only — values NEVER captured
    first_seen: str                # ISO8601 UTC
    last_seen: str
```

## 4. Scanner signatures (must match exactly)

```python
# runtime/discovery/scanners/cloud/auth.py
class CloudCredentialResolver:
    def __init__(self, config: Mapping[str, Any]) -> None: ...
    def resolve(self, tenant_id: str, cloud: str) -> Any: ...
    def client(self, tenant_id: str, cloud: str, service: str, **kwargs: Any) -> Any: ...

# runtime/discovery/scanners/cloud/rate_limit.py
class TokenBucket:
    def __init__(self, rate_per_second: float, burst: int) -> None: ...
    def acquire(self) -> None: ...   # blocking; deterministic in tests via injected clock

# runtime/discovery/scanners/cloud/aws.py
class AwsCloudScanner(ScannerProvider):
    def __init__(self, resolver: CloudCredentialResolver, tenant_id: str,
                 regions: tuple[str, ...], rate_limit: TokenBucket | None = None) -> None: ...
    @property
    def provider_name(self) -> str: ...   # "cloud_aws"
    def scan(self, environment_id: str) -> list[DiscoveredAgent]: ...

# runtime/discovery/scanners/cloud/gcp.py
class GcpCloudScanner(ScannerProvider):
    def __init__(self, resolver: CloudCredentialResolver, tenant_id: str,
                 project_id: str, regions: tuple[str, ...],
                 rate_limit: TokenBucket | None = None) -> None: ...
    @property
    def provider_name(self) -> str: ...   # "cloud_gcp"
    def scan(self, environment_id: str) -> list[DiscoveredAgent]: ...

# runtime/discovery/scanners/cloud/azure.py
class AzureCloudScanner(ScannerProvider):
    def __init__(self, resolver: CloudCredentialResolver, tenant_id: str,
                 subscription_id: str,
                 rate_limit: TokenBucket | None = None) -> None: ...
    @property
    def provider_name(self) -> str: ...   # "cloud_azure"
    def scan(self, environment_id: str) -> list[DiscoveredAgent]: ...
```

## 5. Schema reuse contract (NON-NEGOTIABLE)

- All cloud scanners produce `DiscoveredAgent` from `runtime/discovery/schema.py`. They MUST NOT define a new top-level agent type.
- Per-resource evidence is attached as `evidence=[CloudWorkloadObservation(...)]`. Multiple observations for one workload are combined into one `DiscoveredAgent` via deterministic fingerprint = sha256(`cloud|resource_id`).
- Emission via existing `WitnessBridge.emit(agent)`. No new bridge, no new event kind.

## 6. Persistence

Inventory output written via existing 3209 `runtime/discovery/persistence.write_inventory(tenant_id, agents)`. New cloud-specific path nesting:

`runtime_state/<tenant_id>/discovery/cloud/<cloud>/inventory.jsonl`

Tenant partition enforcement is unchanged from 3209: cross-tenant read MUST raise. Cloud sub-partition is additive.

## 7. Rate limiting + pagination details

- `TokenBucket.acquire()` accepts an injected `clock` callable for tests; default `time.monotonic`.
- Each scanner wraps every paginated call in `rate_limit.acquire()` + retry-with-jitter (max 3, base 0.5s).
- On terminal failure: `ScanResult(status="partial", reason="rate_limited:<surface>")`; the partial result is still emitted.

## 8. Multi-tenant isolation

- `tenant_id` is a constructor argument on every cloud scanner; it is stamped onto every `DiscoveredAgent` and `CloudWorkloadObservation` indirectly via the WitnessBridge tenant context.
- `CloudCredentialResolver` rejects requests for credentials outside the calling tenant scope.
- Tenant isolation tests required per cloud (mirror 3209 `test_persistence` pattern).

## 9. Test strategy

- 100% strict coverage per `feedback_coverage_policy`.
- All SDK clients mocked. Pytest fixtures load JSON from `tests/fixtures/` and return them via `MagicMock` `.return_value`/`.side_effect` for paginators.
- Each cloud test covers: success, pagination ≥2 pages, throttling-then-recovery, terminal-failure → partial ScanResult, no-secret-in-output assertion, tenant-isolation assertion.
- `test_auth.py`: each cred path (assume-role / WIF / managed identity / SP fallback) exercised; raw cred values never appear in log capture.
- `test_rate_limit.py`: deterministic via injected clock; no real `time.sleep` in CI.

## 10. IP / coupling constraints

- No imports from `runtime/evf/` or PRISM modules.
- No modification of `runtime/discovery/cloud_providers/` (3091 surface).
- No new event kinds on `WitnessBridge`.
- Frozen dataclasses, ISO8601 UTC timestamps everywhere.
- Raw secrets / credentials NEVER persisted, NEVER logged. Test asserts on log capture and persisted JSONL.

## 11. Acceptance criteria (engineering)

1. `runtime/discovery/scanners/cloud/__init__.py` exists; package importable.
2. `runtime/discovery/scanners/cloud/auth.py` exposes `CloudCredentialResolver` with `resolve` + `client`; supports AWS assume-role, GCP WIF + SA-JSON fallback, Azure Managed Identity + SP fallback; raw credential values never appear in log capture (test asserts via `caplog`) nor in any persisted artifact.
3. `runtime/discovery/scanners/cloud/rate_limit.py` exposes `TokenBucket(rate_per_second, burst)` with deterministic `acquire()` under injected clock; per-cloud defaults documented in module docstring.
4. `runtime/discovery/scanners/cloud/aws.py` exposes `AwsCloudScanner(ScannerProvider)` covering Lambda + Bedrock control + CloudTrail invoke + ECS + EKS-cluster surfaces per §2.2; `provider_name == "cloud_aws"`; emits `DiscoveredAgent` with `CloudWorkloadObservation` evidence; pagination + throttling-retry behaviour exercised in tests.
5. `runtime/discovery/scanners/cloud/gcp.py` exposes `GcpCloudScanner(ScannerProvider)` covering Cloud Run + Cloud Functions + Vertex endpoints + log-filter + GKE-cluster surfaces; `provider_name == "cloud_gcp"`; same evidence + pagination + throttling guarantees.
6. `runtime/discovery/scanners/cloud/azure.py` exposes `AzureCloudScanner(ScannerProvider)` covering App Service / Functions + Azure OpenAI accounts + AKS-cluster surfaces; `provider_name == "cloud_azure"`; same evidence + pagination + throttling guarantees.
7. `runtime/discovery/schema_extensions.py` is amended additively with `CloudWorkloadObservation` (frozen dataclass, ISO8601 fields); existing `HostProcessObservation`, `ApiKeyObservation`, `ReconciliationDiff` are unmodified (verify with diff).
8. Persistence writes via existing `runtime/discovery/persistence.write_inventory`; cloud output lands at `runtime_state/<tenant_id>/discovery/cloud/<cloud>/inventory.jsonl`; cross-tenant read raises (test asserts).
9. No live cloud network calls in any test — pytest run with network disabled passes; all SDK clients mocked. Sample IAM policies from §2.3 included verbatim in module docstrings or `docs/`.
10. Strict 100% coverage for every new module; verbatim `pytest` summary line and verbatim `coverage report` lines per new module quoted in implementation report; no waivers without explicit `# pragma: no cover` justification per line.

## 12. Out-of-scope (explicit)

- EKS / GKE / AKS pod-spec or workload walks (different trust model, in-cluster agent required) — separate ticket.
- CloudTrail / GCP audit-log streaming — poll-only `lookup_events` / `list_log_entries` in MVP.
- Secret-manager scraping (Vault, AWS Secrets Manager, GCP Secret Manager, Azure Key Vault) — separate ticket.
- Container-image scanning.
- Cross-cloud federation (each cloud is an independent provider).
- Real-time push transport.
- SageMaker / Bedrock Agents resource type / Step Functions / Workflows / Logic Apps / Container Apps / ML Workspaces / Document AI / Dialogflow.

## 13. Evidence-block requirements (carried forward from 3209)

The implementation report MUST include:

1. File creation evidence — `wc -l` line count + first 3 lines verbatim for every new file.
2. Test pass evidence — verbatim `pytest` summary line.
3. Coverage evidence — verbatim `coverage report` line for each new module showing 100% (or explicit `# pragma: no cover` per line with justification).
4. No-secret-leak attestation — grep evidence that no test fixture, log capture, or persisted JSONL contains raw cloud credentials.
5. Tenant-isolation attestation — quote from per-cloud test showing cross-tenant read is rejected.
6. No-live-network attestation — quote from pytest run showing network-disabled mode passes.

## 14. Pattern continuity with 3209

- `ScannerProvider` ABC reused; one provider class per cloud.
- `WitnessBridge.emit` reused; no new event kinds.
- Persistence partition reused; cloud sub-namespacing additive.
- Evidence-block specificity matched to 3209 handoff.
