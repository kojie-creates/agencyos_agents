# WQ-UNI-3212 — IAM Capability Lookup (Architect Design)

**Date:** 2026-05-08
**Author:** Architect
**Status:** locked
**Parent:** WQ-UNI-3209 (closed) · **Siblings:** WQ-UNI-3210 (closed cloud scanner), WQ-UNI-3211 (closed SBOM scanner)

## §1 Rationale (compliance framing)

This module surfaces cloud principals (IAM users / roles / federated identities / service principals) holding effective permissions to invoke LLM endpoints, then cross-references the AgentRegistry to find principals with armed capability but no Witness registration.

- **SOC 2 CC6.1** — least-privilege: produces an authoritative list of identities with armed AI-invocation capability for periodic access review.
- **EU AI Act Art 26** — deployer due-diligence: enumerates which human/service principals can invoke deployed AI systems, satisfying the controllership-mapping obligation.
- **Witness tetrad alignment** — Deed-side capability surface; emits via existing WitnessBridge. No EVF/PRISM coupling (Kojie IP only).

## §2 Decision lock — all 8 PS-flagged decisions

1. **AWS approach: `iam:SimulatePrincipalPolicy`** (authoritative; correctly resolves `bedrock:*`, SCP boundaries, attached managed policies, inline policies). Wildcard correctness is non-negotiable per SOC 2 evidence value. Static policy walk REJECTED — fixture-testable but produces false negatives on wildcards (the most common production case). Tests mock `simulate_principal_policy` with canned `EvaluationResults` payloads; both ALLOW and DENY (and `EvalDecisionDetails` with implicit-deny) covered.
2. **GCP approach:** project-scope `getIamPolicy` (org/folder deferred — see §13). Members → role list. Roles expanded via `IAMClient.get_role` (predefined) and `IAMClient.get_role` on custom roles. `includedPermissions` is a flat list; no wildcard expansion needed (GCP does not wildcard permission strings).
3. **Azure approach:** `RoleAssignmentsClient.list_for_subscription` → `RoleDefinitionsClient.get_by_id` per assignment. Honour `permissions[].actions`, `dataActions`, `notActions`, `notDataActions`. Wildcard match in role-definition action strings (e.g. `Microsoft.CognitiveServices/*`) resolved by simple glob (`fnmatch`) since Azure uses `*` segments — NOT regex. `notActions`/`notDataActions` subtract from match set.
4. **Module location: Option B** (colocated). `runtime/discovery/scanners/cloud/iam.py` (single file with three provider classes + orchestrator). Justification: shares `auth.py` + `rate_limit.py` import paths without re-exporting; tests live alongside `tests/test_iam.py`; mirrors 3210 layout.
5. **Reuse contract: extend** `_aws_client` / `_gcp_client` / `_azure_client` in `auth.py` with new service values: `service="iam"` (boto3), `service="iam_admin"` (GCP `google.cloud.iam_admin_v1.IAMClient`), `service="resource_manager"` (GCP `google.cloud.resourcemanager_v3.ProjectsClient`), `service="authorization"` (Azure `azure.mgmt.authorization.AuthorizationManagementClient`). Engineering MUST extend existing methods; NOT introduce a parallel auth helper. (One additional auth-edit pragma may be needed only for `# pragma: no cover - lazy import` on the new SDK import lines if the SDK is not installed in CI; default = NO pragma; engineering writes mocks instead.)
6. **AgentRegistry cross-reference:** after capability extraction, call `AgentRegistry.list_registered(tenant_id)` and emit a `DiscoveredAgent` (via WitnessBridge.publish) for any principal with armed capability whose canonical principal-id is not present in the registered set. Match key: `agent_id == iam_principal:<cloud>:<principal_id>`.
7. **Output schema:** REUSE `DiscoveredAgent` (do NOT add new dataclass). New `IamCapabilityFinding` REJECTED — would fragment 3209 schema. Capability detail rides in `metadata`:
   ```
   DiscoveredAgent(
     agent_id          = f"iam_principal:{cloud}:{principal_id}",
     agent_name        = principal_display_name,
     agent_type        = "iam_principal",
     discovered_at     = ISO8601 UTC,
     source_provider   = "iam_capability",
     endpoint          = None,
     metadata          = {
       "cloud":             "aws"|"gcp"|"azure",
       "principal_id":      <arn|email|object_id>,
       "principal_kind":    "user"|"role"|"service_account"|"managed_identity"|"service_principal"|"group",
       "armed_permissions": [<canonical permission strings, sorted>],
       "granting_role_ids": [<role/policy ids, sorted>],
       "registered":        false,            # always false at emission time
       "tenant_id":         <tenant_id>,
       "scan_id":           <scan_id>,
       "evidence_kind":     "iam_capability_v1",
     }
   )
   ```
   Tenant_id ALSO duplicated in `metadata` (per 3210 contract) so persistence reader can partition without external context.
8. **Compliance evidence framing** — covered above (§1). Engineering MUST include in implementation report: (a) sample emitted `DiscoveredAgent` JSON for one armed/unregistered AWS role; (b) verbatim mock fixture of a `simulate_principal_policy` ALLOW response; (c) attestation that no raw credential VALUES leave `auth.py`.

## §3 Capability targets (canonical permission set)

**AWS (action strings — pass to `simulate_principal_policy.ActionNames`):**
- `bedrock:InvokeModel`
- `bedrock:InvokeModelWithResponseStream`
- `sagemaker:InvokeEndpoint`
- `sagemaker:InvokeEndpointAsync`
- `sagemaker:CreateInferenceComponent`

**GCP (permission strings — match against role `includedPermissions`):**
- `aiplatform.endpoints.predict`
- `aiplatform.endpoints.streamGenerateContent`
- `aiplatform.endpoints.computeTokens`
- `ml.models.predict`
- `ml.versions.predict`

**Azure (action / dataAction patterns — `fnmatch` against role-definition entries, post-`notActions` subtraction):**
- `Microsoft.CognitiveServices/accounts/OpenAI/deployments/*/inference/*` (dataAction)
- `Microsoft.CognitiveServices/accounts/*/listKeys/action` (action — armed via key-issuance)
- `Microsoft.MachineLearningServices/workspaces/onlineEndpoints/*/score/action` (dataAction)
- Any `Microsoft.CognitiveServices/*` dataAction (broad-match flag)

Permission set is a frozen tuple per cloud at module top — no per-tenant overlay (that is P2 and explicitly out-of-scope).

## §4 Module layout

```
runtime/discovery/scanners/cloud/
  iam.py                          NEW (single file; AwsIamCapabilityProvider,
                                       GcpIamCapabilityProvider,
                                       AzureIamCapabilityProvider,
                                       IamCapabilityOrchestrator)
  iam_targets.py                  NEW (frozen permission target tuples per cloud)
  auth.py                         EDIT (extend _aws/_gcp/_azure_client switches —
                                        ADDITIVE only)
runtime/discovery/scanners/cloud/tests/
  test_iam.py                     NEW
  test_iam_auth_extension.py      NEW (covers the auth.py extension paths)
  fixtures/iam/aws/
    simulate_allow.json           NEW
    simulate_deny.json            NEW
    list_users.json               NEW
    list_roles.json               NEW
  fixtures/iam/gcp/
    project_iam_policy.json       NEW
    role_definition_predefined.json  NEW
    role_definition_custom.json   NEW
  fixtures/iam/azure/
    role_assignments.json         NEW
    role_definition_with_notactions.json  NEW
    role_definition_wildcard.json NEW
```

Persistence: `runtime_state/<tenant_id>/discovery/iam_capability/<cloud>/inventory.json` — written by orchestrator; reuses 3210 atomic-write pattern (write tmp + rename).

## §5 Provider contract

```python
class IamCapabilityProvider(Protocol):
    cloud: str  # "aws" | "gcp" | "azure"
    def scan(self, tenant_id: str, scan_id: str) -> tuple[DiscoveredAgent, ...]: ...
```

Each provider:
1. Acquires SDK client via `CloudCredentialResolver.client(tenant_id, cloud, service=...)`.
2. Gates every list/get call through `default_bucket(cloud).acquire()`.
3. Enumerates principals → resolves effective permissions → filters against capability targets.
4. Returns `tuple[DiscoveredAgent, ...]` (only principals with ≥1 armed permission).

Orchestrator:
- Composes enabled providers; runs each; cross-references `AgentRegistry.list_registered(tenant_id)`; filters down to UNREGISTERED principals; calls `WitnessBridge.publish(...)` for each; persists `inventory.json` atomically.

## §6 AWS algorithm (locked)

1. `iam.list_users(PaginationConfig=...)` → user ARNs.
2. `iam.list_roles(PaginationConfig=...)` → role ARNs.
3. For each principal ARN, call `iam.simulate_principal_policy(PolicySourceArn=arn, ActionNames=AWS_TARGETS)`.
4. Collect `EvaluationResults` where `EvalDecision == "allowed"`. Skip `implicitDeny`/`explicitDeny`.
5. Map ARN → list of allowed actions; emit `DiscoveredAgent`.
6. `principal_kind` derived from ARN segment (`user/` vs `role/`). Federated identity = role with `AssumeRolePolicyDocument` containing `Federated` (read via `iam.get_role` only when needed; MVP skips this enrichment — flagged as P2 in §13).

## §7 GCP algorithm (locked)

1. `ProjectsClient.get_iam_policy(resource=f"projects/{project_id}")` → bindings (`role`, `members`).
2. For each unique `role`, resolve permissions:
   - Predefined (e.g. `roles/aiplatform.user`): `IAMClient.get_role(name=role)` → `included_permissions`.
   - Custom (`projects/<p>/roles/<r>` or `organizations/<o>/roles/<r>`): same call.
3. Match `included_permissions ∩ GCP_TARGETS` (set intersection — no wildcard).
4. For each member with ≥1 armed permission, emit `DiscoveredAgent`.
5. `principal_kind` derived from member prefix (`user:` / `serviceAccount:` / `group:` / `domain:`).

Project list source: `tenant_cfg["gcp"]["projects"]` (config-driven — orchestrator reads from `CloudCredentialResolver._config`; engineering exposes via narrow accessor, NOT direct dict access).

## §8 Azure algorithm (locked)

1. `AuthorizationManagementClient.role_assignments.list_for_subscription(filter="atScope()")` → assignments.
2. For each unique `role_definition_id`, `role_definitions.get_by_id(...)` → permissions tuple.
3. Compute effective action set: `(actions ∪ dataActions) − notActions − notDataActions` with `fnmatch` glob expansion against AZURE_TARGETS.
4. If non-empty intersection: emit `DiscoveredAgent` for `principal_id`.
5. `principal_kind` derived from `principal_type` field (`User`, `ServicePrincipal`, `Group`).

Subscription scope source: `tenant_cfg["azure"]["subscription_id"]` — orchestrator reads via narrow accessor.

## §9 Test strategy

All SDK calls mocked via `unittest.mock.patch` at the import site inside `auth.py._<cloud>_client`. NO live network. Fixtures listed in §4.

**Required test classes:**
- `TestAwsIamCapabilityProvider` — list+simulate paginated; ALLOW emission; DENY filtered; wildcard `bedrock:*` expansion (mocked simulate response with `bedrock:InvokeModel` allowed); empty result on no principals.
- `TestGcpIamCapabilityProvider` — predefined role expansion; custom role expansion; member-kind classification; multi-binding deduplication.
- `TestAzureIamCapabilityProvider` — `notActions` subtraction; `dataActions` matching; wildcard role-definition match; non-matching skip.
- `TestIamCapabilityOrchestrator` — registered principal filtered out; unregistered emitted; tenant-scoped persistence path; cross-tenant rejection (mirror 3210 — call with `tenant_a` then attempt read at `tenant_b` path → assert FileNotFoundError or explicit reject).
- `TestAuthExtension` — `_aws_client(service="iam", ...)` returns a mocked boto3 client; `_gcp_client(service="iam_admin"...)` etc; unsupported service raises `CloudCredentialError`.

**Coverage target:** strict 100% (per `feedback_coverage_policy`).

## §10 Pragma policy — ZERO by default

**Default = NO `# pragma: no cover` lines.** Engineering writes tests instead.

**Pre-approved exceptions (the ONLY ones permitted without architect re-approval):**
- NONE.

If engineering encounters a branch they believe is unreachable:
- STOP, do not add a pragma.
- File question in implementation report under "blockers" with file:line + reason.
- Architect rules during QA gate.

Lazy SDK imports (`import boto3`, `from google.cloud import iam_admin_v1`, `from azure.mgmt.authorization import ...`) MUST be tested via `unittest.mock.patch` at import path, NOT pragma'd out. 3211 set this bar; 3212 holds it.

## §11 Acceptance criteria (10, numbered)

1. `runtime/discovery/scanners/cloud/iam.py` exists with `AwsIamCapabilityProvider`, `GcpIamCapabilityProvider`, `AzureIamCapabilityProvider`, `IamCapabilityOrchestrator` classes; each emits only `DiscoveredAgent` (no new dataclass introduced).
2. `runtime/discovery/scanners/cloud/iam_targets.py` exposes `AWS_TARGETS`, `GCP_TARGETS`, `AZURE_TARGETS` as frozen tuples matching §3 verbatim.
3. `runtime/discovery/scanners/cloud/auth.py` extended (additive only) with new `service` values per §2(5); existing service values unchanged; `CloudCredentialError` raised on unknown service unchanged.
4. AWS provider uses `simulate_principal_policy`; verified by mock-call assertion in `test_iam.py`.
5. Azure provider correctly applies `notActions` / `notDataActions` subtraction; verified by `test_role_definition_with_notactions` fixture-driven test.
6. Cross-reference filters out principals registered in `AgentRegistry.list_registered(tenant_id)`; emits only unregistered.
7. Output written atomically to `runtime_state/<tenant_id>/discovery/iam_capability/<cloud>/inventory.json`; cross-tenant read attempt rejected (test asserts).
8. Every list/get call gated by `default_bucket(cloud).acquire()`; verified by mock-call-count assertion.
9. Strict 100% coverage on all new files; ZERO undeclared pragmas (any pragma must be enumerated in §10 — currently NONE).
10. `pytest` summary + `coverage report` + first-3-lines + line counts of every new file quoted verbatim in implementation report; `python tools/validate/run_gate.py qa <impl_report>` AND `python tools/validate/verify_artifacts.py <impl_report>` both pass.

## §12 Evidence requirements (engineering implementation report)

- Verbatim `pytest` summary line.
- Verbatim `coverage report` line for `runtime/discovery/scanners/cloud/iam.py`, `iam_targets.py`, and the auth.py extension delta.
- `wc -l` (or PowerShell `Measure-Object -Line`) for every NEW file + first 3 lines.
- Sample emitted `DiscoveredAgent` JSON for an unregistered AWS role.
- Attestation: no raw credentials persisted; no live network calls; tenant isolation enforced.
- Clean-env attestation per `feedback_attestation_clean_env_pattern`: `clean_env_verified=true`, `clean_env_scope=["pytest", "coverage"]`.

## §13 Out of scope (explicit)

- IAM remediation / mutation (read-only ONLY — no `iam:Put*`/`iam:Attach*`/`Update*`).
- AWS Permissions Boundary / SCP / org-policy modelling beyond what `simulate_principal_policy` returns.
- AWS federated-identity AssumeRolePolicyDocument enrichment (P2).
- AWS `iam:GetAccessKeyLastUsed` / credential-report last-used timestamps (P2).
- AWS `Condition` block evaluation beyond simulate's empty-context behaviour (documented MVP limit).
- GCP folder/org-scope `getIamPolicy` (project-scope only in MVP; folder/org P2).
- Azure PIM eligible-vs-active assignments (P2).
- Cross-cloud principal correlation / federation graph.
- Per-tenant capability-target overlays.
- New event kinds in WitnessBridge (reuse only).
- Editing `runtime/discovery/schema.py`.

## §14 Invariants (carry forward from 3209/3210)

- Frozen dataclasses; ISO8601 UTC.
- Multi-tenant: every emitted record includes `tenant_id`.
- No raw secret persistence or logging.
- Lazy SDK imports.
- Kojie IP only — no `runtime/evf/` or PRISM imports.
