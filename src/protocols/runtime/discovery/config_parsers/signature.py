"""
SHA-256 canonical signature generation for ConfigAuditScanner.

Computes a deterministic, collision-resistant agent_id from a
normalised configuration resource block. Identical resource definitions
produce identical signatures regardless of cosmetic differences
(whitespace, comment changes, line endings).

Algorithm:
    1. Strip all comment lines (lines starting with # or //).
    2. Strip leading/trailing whitespace from each remaining line.
    3. Sort non-empty lines alphabetically.
    4. Convert all line endings to LF.
    5. Compute hashlib.sha256(normalised_text.encode("utf-8")).hexdigest().
"""

from __future__ import annotations

import hashlib
import re


_COMMENT_PATTERNS: tuple[re.Pattern, ...] = (
    re.compile(r"^\s*#.*$", re.MULTILINE),   # Shell-style comments
    re.compile(r"^\s*//.*$", re.MULTILINE),   # C-style comments
)


def compute_agent_signature(
    resource_type: str,
    resource_name: str,
    attributes_text: str,
) -> str:
    """Compute a canonical SHA-256 signature for a config resource block.

    Args:
        resource_type: Type of the resource (e.g. "aws_bedrockagent_agent").
        resource_name: Name of the resource (e.g. "my_agent").
        attributes_text: Raw text of the resource attributes block.

    Returns:
        Hex-encoded SHA-256 digest (64-character string).
    """
    # Normalise: strip comments
    cleaned = attributes_text
    for pattern in _COMMENT_PATTERNS:
        cleaned = pattern.sub("", cleaned)

    # Split into lines, strip whitespace, filter empty
    lines = [
        line.strip()
        for line in cleaned.splitlines()
        if line.strip()
    ]

    # Sort lines alphabetically for canonical ordering
    lines.sort()

    # Build the normalised text: resource_type + resource_name + sorted attributes
    normalised = "\n".join([resource_type, resource_name] + lines)

    # Convert all line endings to LF
    normalised = normalised.replace("\r\n", "\n")

    # Compute SHA-256
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()


__all__ = [
    "compute_agent_signature",
]
