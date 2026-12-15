from __future__ import annotations

"""
InnerLight host validation guard.

Runtime-side enforcement of the MCP Host Propagation Rule.
Behavioral authority: context/adapters/generic_adapter.md § MCP Host Propagation Rule
Contract declaration: context/schemas/bridge_packet_schema.md § 8

Gate logic (applied in order):
  1. Non-empty host not in valid set → reject (invalid_host)
  2. Empty host on MCP surface → reject (host_required_for_mcp)
  3. Empty host on non-MCP surface → allow with host="host_unspecified"
  4. Valid non-empty host → allow

MCP surface is determined by the INNERLIGHT_SURFACE environment variable.
Bridge contract (bridge_packet_schema.md §6) requires the MCP server to set
INNERLIGHT_SURFACE=mcp before invoking the runtime subprocess.

Valid host values: claude, gpt, grok, gemini, llama
"""

import os
from dataclasses import dataclass

VALID_HOSTS: frozenset[str] = frozenset({"claude", "gpt", "grok", "gemini", "llama"})
_MCP_SURFACE = "mcp"


@dataclass(frozen=True)
class HostValidationResult:
    """
    Result of a host validation check.

    valid:  True when the host is acceptable for this invocation surface.
    host:   Normalized host value ("claude", "gpt", "grok") or "host_unspecified".
            Always populated — never empty, never None.
    reason: Empty string when valid; explicit rejection string when invalid.
            Rejection strings use underscore-prefixed codes followed by a human description.
    """

    valid: bool
    host: str
    reason: str = ""


def validate_host(
    host_arg: str | None,
    *,
    surface: str | None = None,
) -> HostValidationResult:
    """
    Validate the host argument against the active invocation surface.

    Args:
        host_arg: The --host argument value, or None if omitted.
        surface:  The invocation surface (e.g. "mcp"). When None, reads
                  INNERLIGHT_SURFACE from the environment. Callers may pass
                  this explicitly to avoid environment reads in tests.

    Returns:
        HostValidationResult — never raises, never returns None.

    Gate logic:
        1. Non-empty host not in VALID_HOSTS → invalid_host
        2. Empty/None host on "mcp" surface → host_required_for_mcp
        3. Empty/None host on other surface → host_unspecified (allowed)
        4. Valid host → allowed
    """
    resolved = (host_arg or "").strip().lower()
    active_surface = (
        (surface if surface is not None else os.environ.get("INNERLIGHT_SURFACE", ""))
        .strip()
        .lower()
    )

    # Gate 1: host provided but not a known valid value — reject.
    if resolved and resolved not in VALID_HOSTS:
        return HostValidationResult(
            valid=False,
            host=resolved,
            reason=(
                f"invalid_host — '{resolved}' is not a recognized host identity; "
                f"valid values: {sorted(VALID_HOSTS)}"
            ),
        )

    # Gate 2: host missing on MCP surface — reject.
    # MCP callers always have an active host adapter; omitting host violates
    # the propagation rule (see generic_adapter.md § MCP Host Propagation Rule).
    if not resolved and active_surface == _MCP_SURFACE:
        return HostValidationResult(
            valid=False,
            host="",
            reason=(
                "host_required_for_mcp — host identity must be passed on every MCP call "
                "when a host adapter is active; do not rely on process-level fallback; "
                "see context/adapters/generic_adapter.md § MCP Host Propagation Rule"
            ),
        )

    # Gate 3: host missing on non-MCP surface — allow with host_unspecified.
    # Adapterless contexts (CLI, direct invocation) are permitted to omit host.
    effective_host = resolved if resolved else "host_unspecified"

    # Gate 4: valid host — allow.
    return HostValidationResult(
        valid=True,
        host=effective_host,
        reason="",
    )
