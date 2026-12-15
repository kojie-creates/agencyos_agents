"""Surface adapters with per-surface forbidden-input guards (WQ-UNI-3299).

Browser extension / IDE-CLI / direct API all emit the same proxy contract.
Each surface has a closed allow-list of input keys; anything else raises
``ForbiddenInputError`` so the privacy boundary cannot be circumvented at
the input adapter.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Mapping


class Surface(str, Enum):
    BROWSER_EXTENSION = "browser_extension"
    IDE_CLI = "ide_cli"
    DIRECT_API = "direct_api"


class ForbiddenInputError(ValueError):
    """Raised when an input key violates the surface's allow-list."""


@dataclass(frozen=True)
class SurfaceContract:
    surface: Surface
    allowed_keys: frozenset[str]
    forbidden_examples: tuple[str, ...]


_CONTRACTS: dict[Surface, SurfaceContract] = {
    Surface.BROWSER_EXTENSION: SurfaceContract(
        surface=Surface.BROWSER_EXTENSION,
        allowed_keys=frozenset(
            {"action_class", "target_url", "target_host", "operator_id", "requested_scope"}
        ),
        forbidden_examples=("page_content", "dom_snapshot", "keystrokes"),
    ),
    Surface.IDE_CLI: SurfaceContract(
        surface=Surface.IDE_CLI,
        allowed_keys=frozenset(
            {
                "action_class",
                "target_command",
                "target_file",
                "target_file_digest",
                "operator_id",
                "requested_scope",
            }
        ),
        forbidden_examples=("target_file_contents", "shell_history"),
    ),
    Surface.DIRECT_API: SurfaceContract(
        surface=Surface.DIRECT_API,
        allowed_keys=frozenset(
            {"action_class", "payload_ref", "operator_id", "requested_scope"}
        ),
        forbidden_examples=("raw_credential", "credential_secret"),
    ),
}


SURFACES: Mapping[Surface, SurfaceContract] = MappingProxyType(_CONTRACTS)


def sanitize_surface_input(surface: Surface, input_dict: dict) -> dict:
    """Validate ``input_dict`` against the surface contract.

    Returns a new dict containing only allowed keys. Raises
    :class:`ForbiddenInputError` on any key not in the allow-list.
    """
    contract = SURFACES[surface]
    forbidden = set(input_dict.keys()) - contract.allowed_keys
    if forbidden:
        raise ForbiddenInputError(
            f"{surface.value}: forbidden input keys {sorted(forbidden)} "
            f"(allowed: {sorted(contract.allowed_keys)})"
        )
    return {k: input_dict[k] for k in input_dict if k in contract.allowed_keys}
