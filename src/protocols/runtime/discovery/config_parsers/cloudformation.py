"""
CloudFormation config parser stub for ConfigAuditScanner.

Parsing CloudFormation YAML/JSON templates for AI agent resource definitions.
Implementation deferred.

Detectable resource types (to be implemented):
  - AWS::Bedrock::Agent
  - AWS::SageMaker::Endpoint
  - AWS::ECS::TaskDefinition (with AI container images)
  - AWS::Lambda::Function (with AI-related tags)

Current state: return [] (scaffold).
"""

from __future__ import annotations

from src.protocols.runtime.discovery.schema import DiscoveredAgent


def parse_cloudformation(content: str, source_path: str) -> list[DiscoveredAgent]:
    """Parse a CloudFormation template for AI agent resources.

    Args:
        content: Raw YAML/JSON template content.
        source_path: Path to the source file (for metadata).

    Returns:
        List of DiscoveredAgent records.
    """
    return []


__all__ = ["parse_cloudformation"]
