"""
Ansible config parser for ConfigAuditScanner.

Parses Ansible playbooks and task files for AI agent-related resource
definitions. Scans for:
  - community.aws.bedrockagent_agent module usage
  - docker_container tasks with AI runtime images
  - pip tasks installing AI/ML frameworks
  - container image references in variables

Uses line-based scanning (no YAML parser dependency in v1).
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

from src.protocols.runtime.discovery.config_parsers.signature import compute_agent_signature
from src.protocols.runtime.discovery.schema import DiscoveredAgent

# Ansible module patterns indicating AI agent deployments
_AI_MODULE_PATTERNS: tuple[re.Pattern, ...] = (
    re.compile(r"community\.aws\.bedrockagent_agent"),
    re.compile(r"community\.aws\.bedrockagent_knowledge_base"),
    re.compile(r"community\.aws\.sagemaker_endpoint"),
    re.compile(r"community\.aws\.sagemaker_model"),
    re.compile(r"community\.kubernetes"),
    re.compile(r"k8s_info"),
    re.compile(r"helm"),
    re.compile(r"kustomize"),
)

# Image patterns for docker_container tasks
_DOCKER_IMAGE_PATTERN = re.compile(
    r"image:\s*[\"']?([a-zA-Z0-9_.\-:/]+)[\"']?"
)

# pip package patterns for AI/ML frameworks
_AI_PIP_PACKAGES: tuple[re.Pattern, ...] = (
    re.compile(r"ollama"),
    re.compile(r"vllm"),
    re.compile(r"triton"),
    re.compile(r"transformers"),
    re.compile(r"torch"),
    re.compile(r"tensorflow"),
    re.compile(r"langchain"),
    re.compile(r"llama-index"),
    re.compile(r"boto3.*ai"),
)


def parse_playbook(content: str, source_path: str) -> list[DiscoveredAgent]:
    """Parse an Ansible playbook or task file for AI agent definitions.

    Args:
        content: Raw playbook content.
        source_path: Path to the source file (for metadata).

    Returns:
        List of DiscoveredAgent records.
    """
    discovered: list[DiscoveredAgent] = []
    now = datetime.now(timezone.utc).isoformat()

    lines = content.splitlines()
    in_task_block = False
    task_content: list[str] = []
    task_name = ""

    for i, line in enumerate(lines):
        stripped = line.strip()

        # Detect start of a task
        if stripped.startswith("- name:"):
            # Process previous task if it contained AI-related content
            if task_content:
                discovered.extend(
                    _process_task_block(
                        task_name, "\n".join(task_content), source_path, now
                    )
                )
                task_content = []
            task_name = stripped.split(":", 1)[1].strip().strip("\"'")
            in_task_block = True
            continue

        if stripped.startswith("name:"):
            # Task name without leading dash
            if task_content:
                discovered.extend(
                    _process_task_block(
                        task_name, "\n".join(task_content), source_path, now
                    )
                )
                task_content = []
            task_name = stripped.split(":", 1)[1].strip().strip("\"'")
            in_task_block = True
            continue

        if in_task_block:
            # End of current task block: next top-level task or empty line
            if (
                stripped.startswith("-")
                or stripped.startswith("---")
                or not stripped
            ):
                if task_content:
                    discovered.extend(
                        _process_task_block(
                            task_name, "\n".join(task_content), source_path, now
                        )
                    )
                    task_content = []
                    task_name = ""
                in_task_block = False
                continue
            task_content.append(stripped)

    # Process the last task if one was open
    if task_content:
        discovered.extend(
            _process_task_block(
                task_name, "\n".join(task_content), source_path, now
            )
        )

    return discovered


def _process_task_block(
    task_name: str,
    content: str,
    source_path: str,
    now: str,
) -> list[DiscoveredAgent]:
    """Check if a task block contains AI agent definitions and return records.

    Args:
        task_name: Name of the Ansible task.
        content: Task content lines.
        source_path: Source file path.
        now: Current timestamp ISO string.

    Returns:
        List of DiscoveredAgent records (may be empty).
    """
    results: list[DiscoveredAgent] = []

    # Check for AI-related Ansible modules
    for pattern in _AI_MODULE_PATTERNS:
        if pattern.search(content):
            signature = compute_agent_signature(
                "ansible_task", task_name, content
            )
            results.append(DiscoveredAgent(
                agent_id=signature,
                agent_name=task_name or "ansible-task",
                agent_type="workflow",
                discovered_at=now,
                source_provider="config_audit",
                endpoint=None,
                metadata={
                    "source_path": source_path,
                    "config_backend": "ansible",
                    "task_name": task_name,
                    "module_type": "ai_runtime",
                    "agent_id_format": "sha256",
                },
            ))
            return results

    # Check for Docker container images indicating AI runtimes
    docker_match = _DOCKER_IMAGE_PATTERN.search(content)
    if docker_match:
        image_ref = docker_match.group(1)
        # Check if the image is an AI runtime
        for pattern in _AI_IMAGE_PATTERNS_FOR_ANSIBLE:
            if pattern.search(image_ref):
                signature = compute_agent_signature(
                    "docker_image", image_ref, content
                )
                results.append(DiscoveredAgent(
                    agent_id=signature,
                    agent_name=image_ref.split("/")[-1].split(":")[0],
                    agent_type="llm",
                    discovered_at=now,
                    source_provider="config_audit",
                    endpoint=None,
                    metadata={
                        "source_path": source_path,
                        "config_backend": "ansible",
                        "task_name": task_name,
                        "image_reference": image_ref,
                        "agent_id_format": "sha256",
                    },
                ))
                return results

    # Check for pip install of AI/ML frameworks
    for pattern in _AI_PIP_PACKAGES:
        if pattern.search(content):
            signature = compute_agent_signature(
                "pip_package", task_name, content
            )
            results.append(DiscoveredAgent(
                agent_id=signature,
                agent_name=task_name or "pip-ai-framework",
                agent_type="unknown",
                discovered_at=now,
                source_provider="config_audit",
                endpoint=None,
                metadata={
                    "source_path": source_path,
                    "config_backend": "ansible",
                    "task_name": task_name,
                    "framework": "ai_ml",
                    "agent_id_format": "sha256",
                },
            ))
            return results

    return results


# AI image patterns shared with helm.py (duplicated to avoid cross-module coupling)
_AI_IMAGE_PATTERNS_FOR_ANSIBLE: tuple[re.Pattern, ...] = (
    re.compile(r"ollama/ollama"),
    re.compile(r"vllm/vllm-openai"),
    re.compile(r"nvcr\.io/nvidia/tritonserver"),
    re.compile(r"triton-inference-server"),
    re.compile(r"localai/localai"),
    re.compile(r"text-generation-inference"),
    re.compile(r"text-generation-router"),
    re.compile(r"rayproject/ray.*(?:serve|llm)"),
    re.compile(r"bentoml/bentoml"),
    re.compile(r"mlflow-model-server"),
    re.compile(r"kserve"),
    re.compile(r"seldonio"),
)
