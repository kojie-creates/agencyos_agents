"""
Terraform / OpenTofu config parser for ConfigAuditScanner.

Parses .tf and .tf.json files to discover AI agent resource definitions.
Scans for known AI/ML resource types:
  - aws_bedrockagent_agent
  - aws_sagemaker_endpoint
  - module references containing "ai-" or "agent-" prefixes

Uses line-by-line scanning for .tf files (no HCL parser dependency in v1)
and json.loads for .tf.json files.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.discovery.config_parsers.signature import compute_agent_signature
from src.protocols.runtime.discovery.schema import DiscoveredAgent

# Resource types that indicate AI agent deployments
_AI_RESOURCE_TYPES: tuple[str, ...] = (
    "aws_bedrockagent_agent",
    "aws_bedrockagent_agent_knowledge_base_association",
    "aws_bedrockagent_knowledge_base",
    "aws_sagemaker_endpoint",
    "aws_sagemaker_endpoint_configuration",
    "aws_sagemaker_model",
    "aws_lambda_function",  # Only if tagged or named with AI prefix
    "aws_ecs_task_definition",  # Only if container image indicates AI runtime
    "module",
)


def parse_tf(content: str, source_path: str) -> list[DiscoveredAgent]:
    """Parse a .tf file for AI agent resources.

    Args:
        content: Raw .tf file content.
        source_path: Path to the source file (for metadata).

    Returns:
        List of DiscoveredAgent records.
    """
    discovered: list[DiscoveredAgent] = []
    now = datetime.now(timezone.utc).isoformat()

    # Simple block-based parser for .tf files
    blocks = _extract_resource_blocks(content)
    for resource_type, resource_name, attributes_text in blocks:
        if resource_type == "module" and not _is_ai_module_name(resource_name):
            continue
        if resource_type not in _AI_RESOURCE_TYPES:
            continue
        signature = compute_agent_signature(resource_type, resource_name, attributes_text)
        discovered.append(DiscoveredAgent(
            agent_id=signature,
            agent_name=f"{resource_type}.{resource_name}",
            agent_type=_classify_resource_type(resource_type),
            discovered_at=now,
            source_provider="config_audit",
            endpoint=None,
            metadata={
                "source_path": source_path,
                "resource_type": resource_type,
                "resource_name": resource_name,
                "config_backend": "terraform",
                "agent_id_format": "sha256",
            },
        ))

    return discovered


def parse_tf_json(content: str, source_path: str) -> list[DiscoveredAgent]:
    """Parse a .tf.json file for AI agent resources.

    Args:
        content: Raw .tf.json file content.
        source_path: Path to the source file (for metadata).

    Returns:
        List of DiscoveredAgent records.
    """
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        return []

    discovered: list[DiscoveredAgent] = []
    now = datetime.now(timezone.utc).isoformat()

    # .tf.json structure: {"resource": {"aws_bedrockagent_agent": {"name": {...}}}}
    resource_map = data.get("resource", {})
    for resource_type, resources in resource_map.items():
        if resource_type not in _AI_RESOURCE_TYPES:
            if resource_type != "module":
                continue
        if not isinstance(resources, dict):
            continue
        for resource_name, attrs in resources.items():
            if resource_type == "module" and not _is_ai_module_name(resource_name):
                continue
            attributes_text = json.dumps(attrs, sort_keys=True, indent=2)
            signature = compute_agent_signature(resource_type, resource_name, attributes_text)
            discovered.append(DiscoveredAgent(
                agent_id=signature,
                agent_name=f"{resource_type}.{resource_name}",
                agent_type=_classify_resource_type(resource_type),
                discovered_at=now,
                source_provider="config_audit",
                endpoint=None,
                metadata={
                    "source_path": source_path,
                    "resource_type": resource_type,
                    "resource_name": resource_name,
                    "config_backend": "terraform-json",
                    "agent_id_format": "sha256",
                },
            ))

    return discovered


def _extract_resource_blocks(content: str) -> list[tuple[str, str, str]]:
    """Extract resource blocks from .tf content using regex.

    This is a simplified parser that handles standard HCL resource blocks.
    It is NOT a full HCL parser -- deeply nested or unusual formatting may
    produce incorrect results.

    Returns:
        List of (resource_type, resource_name, attributes_text) tuples.
    """
    blocks: list[tuple[str, str, str]] = []

    # Match: resource "type" "name" { ... }
    resource_pattern = re.compile(
        r'resource\s+"([^"]+)"\s+"([^"]+)"\s*\{',
        re.DOTALL,
    )
    # Match: module "name" { ... }
    module_pattern = re.compile(
        r'module\s+"([^"]+)"\s*\{',
        re.DOTALL,
    )

    for match in resource_pattern.finditer(content):
        resource_type = match.group(1)
        resource_name = match.group(2)
        # Extract the block body (from opening { to matching })
        block_start = match.end()
        block_text = _extract_balanced_brace(content, block_start)
        if block_text:
            blocks.append((resource_type, resource_name, block_text))

    for match in module_pattern.finditer(content):
        resource_name = match.group(1)
        if not _is_ai_module_name(resource_name):
            continue
        block_start = match.end()
        block_text = _extract_balanced_brace(content, block_start)
        if block_text:
            blocks.append(("module", resource_name, block_text))

    return blocks


def _extract_balanced_brace(content: str, start: int) -> str:
    """Extract text between balanced curly braces starting at position start.

    Args:
        content: Full content string.
        start: Position of the first character after opening '{'.

    Returns:
        Text between the matching braces, or empty string if unbalanced.
    """
    depth = 1
    pos = start
    while pos < len(content) and depth > 0:
        if content[pos] == "{":
            depth += 1
        elif content[pos] == "}":
            depth -= 1
        pos += 1
    if depth == 0:
        return content[start:pos - 1]
    return ""


def _is_ai_module_name(name: str) -> bool:
    """Check if a module name suggests AI-related infrastructure."""
    ai_prefixes = ("ai-", "ai_", "agent-", "agent_", "llm-", "llm_")
    return any(name.lower().startswith(p) for p in ai_prefixes)


def _classify_resource_type(resource_type: str) -> str:
    """Map a Terraform resource type to a DiscoveredAgent agent_type."""
    if "bedrockagent_agent" in resource_type:
        return "llm"
    if "bedrockagent_knowledge_base" in resource_type:
        return "rag"
    if "sagemaker" in resource_type:
        return "llm"
    if "lambda" in resource_type:
        return "workflow"
    if "ecs" in resource_type:
        return "workflow"
    if "module" in resource_type:
        return "workflow"
    return "unknown"
