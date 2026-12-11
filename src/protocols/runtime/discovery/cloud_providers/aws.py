"""
AWS Cloud Provider scanner implementation.

Discovers unregistered AI agents in AWS infrastructure by querying:
- Bedrock Agents and Knowledge Bases
- SageMaker endpoints
- Lambda functions with AI-related tags
- ECS tasks with AI workload tags
- Step Functions invoking Bedrock or SageMaker agents

Uses boto3 with assume-role credentials passed via IdentityFabric.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.discovery.cloud_providers.base import CloudProvider, DiscoveryQuotaError
from src.protocols.runtime.discovery.fingerprints import AWS_FINGERPRINTS, CloudFingerprint
from src.protocols.runtime.discovery.schema import DiscoveredAgent


class AWSProvider(CloudProvider):
    """AWS cloud provider scanner.

    Credentials are passed as a JSON-encoded dict with keys:
        - aws_access_key_id (optional)
        - aws_secret_access_key (optional)
        - role_arn (optional, preferred over access keys)
        - region (optional, default "us-east-1")
        - external_id (optional, for cross-account assume-role)

    If role_arn is provided, the provider uses STS assume-role to obtain
    temporary credentials. Otherwise, it attempts to use the provided
    access keys or falls back to the default credential chain.

    The credentials are used in-memory only during scan() and are never
    persisted or logged.
    """

    def __init__(self) -> None:
        self._boto3 = None  # Lazy import; set during scan()

    @property
    def provider_name(self) -> str:
        return "aws"

    @property
    def fingerprints(self) -> tuple[CloudFingerprint, ...]:
        return AWS_FINGERPRINTS

    def discover_regions(self, credentials: str) -> tuple[str, ...]:
        """Return all available AWS regions via the EC2 DescribeRegions API."""
        try:
            import boto3
        except ImportError:
            return ("us-east-1", "us-west-2", "eu-west-1")

        session = self._build_session(credentials)
        try:
            ec2 = session.client("ec2", region_name="us-east-1")
            regions = ec2.describe_regions(AllRegions=False)
            return tuple(
                r["RegionName"]
                for r in regions.get("Regions", [])
                if r["RegionName"] != "us-east-1"  # Already default
            )
        except Exception:
            return ("us-east-1", "us-west-2", "eu-west-1")

    def scan(self, region: str, credentials: str) -> list[DiscoveredAgent]:
        """Run AWS discovery in a single region.

        Args:
            region: AWS region string (e.g. 'us-east-1').
            credentials: JSON-encoded credential dict.

        Returns:
            List of DiscoveredAgent records.

        Raises:
            DiscoveryQuotaError: On AWS API quota/rate-limit errors.
        """
        try:
            import boto3
        except ImportError as exc:
            raise DiscoveryQuotaError(
                "boto3 is required for AWS cloud scanning"
            ) from exc

        session = self._build_session(credentials)
        discovered: list[DiscoveredAgent] = []
        now = datetime.now(timezone.utc).isoformat()

        # --- Bedrock Agents ---
        try:
            bedrock = session.client("bedrock-agent", region_name=region)
            agents = bedrock.list_agents()
            for summary in agents.get("agentSummaries", []):
                agent_id = summary.get("agentId", "")
                if not agent_id:
                    continue
                discovered.append(DiscoveredAgent(
                    agent_id=self.build_agent_id(region, "bedrock-agent", agent_id),
                    agent_name=summary.get("agentName", agent_id),
                    agent_type="llm",
                    discovered_at=now,
                    source_provider="cloud_api",
                    source_label="live_cloud",
                    endpoint=None,
                    metadata={
                        "cloud_provider": "aws",
                        "region": region,
                        "service": "bedrock-agent",
                        "agent_status": summary.get("agentStatus", ""),
                        "created_at": str(summary.get("createdAt", "")),
                    },
                ))
        except Exception as exc:
            self._handle_exception(exc, "bedrock-agent", region)

        # --- Bedrock Knowledge Bases ---
        try:
            kb_agents = bedrock.list_knowledge_bases()
            for kb in kb_agents.get("knowledgeBaseSummaries", []):
                kb_id = kb.get("knowledgeBaseId", "")
                if not kb_id:
                    continue
                discovered.append(DiscoveredAgent(
                    agent_id=self.build_agent_id(region, "bedrock-knowledge-base", kb_id),
                    agent_name=kb.get("name", kb_id),
                    agent_type="rag",
                    discovered_at=now,
                    source_provider="cloud_api",
                    source_label="live_cloud",
                    endpoint=None,
                    metadata={
                        "cloud_provider": "aws",
                        "region": region,
                        "service": "bedrock-knowledge-base",
                        "kb_status": kb.get("status", ""),
                    },
                ))
        except Exception as exc:
            self._handle_exception(exc, "bedrock-knowledge-base", region)

        # --- SageMaker Endpoints ---
        try:
            sagemaker = session.client("sagemaker", region_name=region)
            endpoints = sagemaker.list_endpoints()
            for ep in endpoints.get("Endpoints", []):
                ep_name = ep.get("EndpointName", "")
                if not ep_name:
                    continue
                discovered.append(DiscoveredAgent(
                    agent_id=self.build_agent_id(region, "sagemaker-endpoint", ep_name),
                    agent_name=ep_name,
                    agent_type="llm",
                    discovered_at=now,
                    source_provider="cloud_api",
                    source_label="live_cloud",
                    endpoint=ep.get("EndpointArn", ""),
                    metadata={
                        "cloud_provider": "aws",
                        "region": region,
                        "service": "sagemaker-endpoint",
                        "endpoint_status": ep.get("EndpointStatus", ""),
                        "instance_type": str(ep.get("ProductionVariants", [{}])[0].get("InstanceType", ""))
                        if ep.get("ProductionVariants") else "",
                    },
                ))
        except Exception as exc:
            self._handle_exception(exc, "sagemaker", region)

        # --- Lambda Functions (filtered by AI tags) ---
        try:
            lam = session.client("lambda", region_name=region)
            functions = lam.list_functions()
            for fn in functions.get("Functions", []):
                fn_name = fn.get("FunctionName", "")
                if not fn_name:
                    continue
                # Check for AI-relevant tags
                try:
                    tags = lam.list_tags(Resource=fn["FunctionArn"]).get("Tags", {})
                    if not (
                        "ai:runtime" in tags
                        or "ai:framework" in tags
                        or any(k.startswith("bedrock") for k in tags)
                    ):
                        # Not tagged as AI -- skip unless runtime looks LLM-capable
                        runtime = fn.get("Runtime", "")
                        if "python" not in runtime and "nodejs" not in runtime:
                            continue
                except Exception:
                    pass  # No tags = skip
                discovered.append(DiscoveredAgent(
                    agent_id=self.build_agent_id(region, "lambda-function", fn_name),
                    agent_name=fn_name,
                    agent_type="workflow",
                    discovered_at=now,
                    source_provider="cloud_api",
                    source_label="live_cloud",
                    endpoint=fn.get("FunctionArn", ""),
                    metadata={
                        "cloud_provider": "aws",
                        "region": region,
                        "service": "lambda-function",
                        "runtime": fn.get("Runtime", ""),
                        "memory": str(fn.get("MemorySize", 0)),
                        "timeout": str(fn.get("Timeout", 0)),
                    },
                ))
        except Exception as exc:
            self._handle_exception(exc, "lambda", region)

        # --- ECS Tasks (filtered by workload tags) ---
        try:
            ecs = session.client("ecs", region_name=region)
            clusters = ecs.list_clusters()
            for cluster_arn in clusters.get("clusterArns", []):
                cluster_name = cluster_arn.split("/")[-1]
                try:
                    tasks = ecs.list_tasks(cluster=cluster_name)
                    for task_arn in tasks.get("taskArns", []):
                        task_id = task_arn.split("/")[-1]
                        discovered.append(DiscoveredAgent(
                            agent_id=self.build_agent_id(region, "ecs-task", task_id),
                            agent_name=f"ecs-task/{task_id}",
                            agent_type="workflow",
                            discovered_at=now,
                            source_provider="cloud_api",
                    source_label="live_cloud",
                            endpoint=task_arn,
                            metadata={
                                "cloud_provider": "aws",
                                "region": region,
                                "service": "ecs-task",
                                "cluster": cluster_name,
                            },
                        ))
                except Exception:
                    continue
        except Exception as exc:
            self._handle_exception(exc, "ecs", region)

        # --- Step Functions ---
        try:
            sfn = session.client("stepfunctions", region_name=region)
            machines = sfn.list_state_machines()
            for sm in machines.get("stateMachines", []):
                sm_name = sm.get("name", "")
                if not sm_name:
                    continue
                discovered.append(DiscoveredAgent(
                    agent_id=self.build_agent_id(region, "step-function", sm_name),
                    agent_name=sm_name,
                    agent_type="workflow",
                    discovered_at=now,
                    source_provider="cloud_api",
                    source_label="live_cloud",
                    endpoint=sm.get("stateMachineArn", ""),
                    metadata={
                        "cloud_provider": "aws",
                        "region": region,
                        "service": "step-function",
                        "status": sm.get("status", ""),
                        "type": sm.get("type", ""),
                    },
                ))
        except Exception as exc:
            self._handle_exception(exc, "stepfunctions", region)

        return discovered

    def _build_session(self, credentials: str) -> Any:
        """Build a boto3 Session from the credential string.

        Args:
            credentials: JSON-encoded dict with credential fields.

        Returns:
            boto3.Session instance.
        """
        import boto3  # noqa: F811
        from botocore.config import Config as BotoConfig

        _FAST_TIMEOUT = BotoConfig(
            connect_timeout=3,
            read_timeout=5,
            retries={"max_attempts": 1},
        )

        creds = json.loads(credentials) if credentials else {}

        aws_access_key_id = creds.get("aws_access_key_id")
        aws_secret_access_key = creds.get("aws_secret_access_key")
        role_arn = creds.get("role_arn")
        region = creds.get("region", "us-east-1")
        external_id = creds.get("external_id")

        # No credentials provided — fail fast rather than hang on default chain
        if not aws_access_key_id and not role_arn:
            raise DiscoveryQuotaError(
                "AWS credentials required but none provided"
            )

        if role_arn:
            sts = boto3.client("sts", region_name=region, config=_FAST_TIMEOUT)
            params: dict[str, Any] = {
                "RoleArn": role_arn,
                "RoleSessionName": "ShadowDiscoveryScan",
            }
            if external_id:
                params["ExternalId"] = external_id
            assumed = sts.assume_role(**params)
            creds_dict = assumed["Credentials"]
            return boto3.Session(
                aws_access_key_id=creds_dict["AccessKeyId"],
                aws_secret_access_key=creds_dict["SecretAccessKey"],
                aws_session_token=creds_dict["SessionToken"],
                region_name=region,
            )

        return boto3.Session(
            aws_access_key_id=aws_access_key_id,
            aws_secret_access_key=aws_secret_access_key,
            region_name=region,
        )

    def _handle_exception(self, exc: Exception, service: str, region: str) -> None:
        """Handle an AWS API exception.

        Quota/rate-limit errors are raised as DiscoveryQuotaError.
        All other errors are silently logged and skipped (per-provider
        resilience -- one service failure should not block the scan).
        """
        exc_name = type(exc).__name__
        exc_msg = str(exc)

        if any(
            term in exc_msg.lower()
            for term in ["throttl", "ratelimit", "limit exceeded", "too many"]
        ):
            raise DiscoveryQuotaError(
                f"AWS {service} quota exceeded in {region}: {exc_msg}"
            ) from exc

        # Log non-quota errors at debug level -- we continue with other services
        import logging
        logger = logging.getLogger(__name__)
        logger.debug(
            "AWS %s scan in %s skipped: %s: %s", service, region, exc_name, exc_msg
        )
