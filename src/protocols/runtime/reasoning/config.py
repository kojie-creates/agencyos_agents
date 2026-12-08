"""
ReasoningConfig - WQ-277.
"""
from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class ReasoningConfig:
    enabled: bool = True
    redact_raw_output: bool = True
    allowed_metadata_keys: list[str] = field(
        default_factory=lambda: ["model_name", "provider", "version"]
    )
