"""
Helm / Kustomize config parser for ConfigAuditScanner.

Parses Helm values.yaml and Kustomize kustomization.yaml for container
image references indicating AI runtime deployments.

Key detection strategy:
- Helm: Scan values.yaml for image fields containing known AI runtime images
  (ollama/ollama, vllm/vllm-openai, nvcr.io/nvidia/tritonserver).
- Kustomize: Scan kustomization.yaml for images sections and patches
  referencing AI runtime images.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.discovery.config_parsers.signature import compute_agent_signature
from src.protocols.runtime.discovery.schema import DiscoveredAgent

# Known AI runtime image patterns
_AI_IMAGE_PATTERNS: tuple[re.Pattern, ...] = (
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

# Value keys that indicate image references
_IMAGE_VALUE_KEYS: tuple[str, ...] = (
    "image",
    "image.repository",
    "image.tag",
    "initImage",
    "sidecarImage",
)

# Kustomize image reference patterns
_KUSTOMIZE_IMAGE_PATTERN = re.compile(
    r"(?:name|newName)\s*:\s*[\"']?([a-zA-Z0-9_.-/]+)[\"']?"
)

# Container image fields in Helm templates
_HELM_IMAGE_FIELD = re.compile(
    r"(?:image|repository|tag)\s*:\s*[\"']?([a-zA-Z0-9_.\-:/]+)[\"']?"
)


def parse_helm_values(content: str, source_path: str) -> list[DiscoveredAgent]:
    """Parse a Helm values.yaml file for AI runtime images.

    Args:
        content: Raw YAML content.
        source_path: Path to the source file (for metadata).

    Returns:
        List of DiscoveredAgent records for each AI image reference found.
    """
    discovered: list[DiscoveredAgent] = []
    now = datetime.now(timezone.utc).isoformat()

    # Simple line-by-line scan for image references
    lines = content.splitlines()
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        # Check if this line looks like an image value
        match = _HELM_IMAGE_FIELD.search(stripped)
        if not match:
            continue

        image_ref = match.group(1)
        if not _is_ai_image(image_ref):
            continue

        # Build a stable identifier from the image reference and source path
        identifier_text = f"helm-image:{source_path}:{image_ref}"
        agent_id = _compute_id(identifier_text)

        discovered.append(DiscoveredAgent(
            agent_id=agent_id,
            agent_name=image_ref.split("/")[-1].split(":")[0],
            agent_type="llm",
            discovered_at=now,
            source_provider="config_audit",
            endpoint=None,
            metadata={
                "source_path": source_path,
                "config_backend": "helm",
                "image_reference": image_ref,
                "line_number": i + 1,
                "agent_id_format": "sha256",
            },
        ))

    return discovered


def parse_kustomize(content: str, source_path: str) -> list[DiscoveredAgent]:
    """Parse a Kustomize kustomization.yaml file for AI image references.

    Args:
        content: Raw YAML content.
        source_path: Path to the source file (for metadata).

    Returns:
        List of DiscoveredAgent records for each AI image reference found.
    """
    discovered: list[DiscoveredAgent] = []
    now = datetime.now(timezone.utc).isoformat()

    # Look for images section in kustomization.yaml
    in_images_section = False
    lines = content.splitlines()
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped == "images:" or stripped.startswith("images:"):
            in_images_section = True
            continue
        if in_images_section:
            if not stripped or stripped.startswith("-"):
                match = _KUSTOMIZE_IMAGE_PATTERN.search(stripped)
                if match:
                    image_ref = match.group(1)
                    if _is_ai_image(image_ref):
                        identifier_text = f"kustomize-image:{source_path}:{image_ref}"
                        agent_id = _compute_id(identifier_text)
                        discovered.append(DiscoveredAgent(
                            agent_id=agent_id,
                            agent_name=image_ref.split("/")[-1].split(":")[0],
                            agent_type="llm",
                            discovered_at=now,
                            source_provider="config_audit",
                            endpoint=None,
                            metadata={
                                "source_path": source_path,
                                "config_backend": "kustomize",
                                "image_reference": image_ref,
                                "line_number": i + 1,
                                "agent_id_format": "sha256",
                            },
                        ))
                    continue
            if stripped.startswith("patches"):
                break  # End of images section when patches section starts

    return discovered


def _is_ai_image(image_ref: str) -> bool:
    """Check if an image reference matches a known AI runtime pattern."""
    for pattern in _AI_IMAGE_PATTERNS:
        if pattern.search(image_ref):
            return True
    return False


def _compute_id(text: str) -> str:
    """Compute a deterministic SHA-256 identifier from text."""
    import hashlib
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
