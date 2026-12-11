"""
Registry-to-Runtime Authority Verification Suite.

Defined by: Architect structural decision (registry-to-runtime authority check work item)
Implements: Two-layer authority model verification

Layer 1 — MCP Capability Gate (innerlight_mcp.py frozensets)
  Surface: InnerLightMCPServer.dispatch()
  Proves:  endpoint is exposed and the MCP gate allows it
  Rejects: PermissionError — fires BEFORE HostRouter

Layer 2 — HostRouter Registry + Schema Gate (command_registry.md + innerlight_schemas.md)
  Surface: HostRouter.route() directly
  Proves:  command is contextly registered AND schema-bound AND routed correctly
  Rejects: invalid_command in RouteResult.payload["status"]

Cross-layer — Drift Detection
  Compares MCP frozensets against context command_registry.md.
  Detects presence in one layer but absence in the other.

Boundary rule:
  PermissionError (MCP gate) MUST NOT be conflated with invalid_command (registry gate).
  Passing the MCP gate does NOT prove registry authority.
  Registry authority MUST be tested via HostRouter.route() directly.
"""

from __future__ import annotations

import pytest
from pathlib import Path

pytest.importorskip("fastmcp")

pytest.skip(
    "PUBLIC_MCP_COMMANDS / DEV_MCP_COMMANDS frozensets not yet defined in "
    "innerlight_mcp.py; pending architect decision on layer-1 capability gate.",
    allow_module_level=True,
)

from innerlight_mcp import (
    InnerLightMCPServer,
    PUBLIC_MCP_COMMANDS,
    DEV_MCP_COMMANDS,
)
from src.protocols.runtime.router.host_router import HostRouter


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_router() -> HostRouter:
    """Minimal HostRouter with stub executor — for registry/schema checks only."""
    return HostRouter(
        runtime_root=Path("."),
        model_executor=lambda ctx: (
            f"command: {ctx.command_name}\nstatus: executed\n\nDone."
        ),
    )


# ---------------------------------------------------------------------------
# Layer 1 — MCP Capability Gate
# Tests use InnerLightMCPServer.dispatch() exclusively.
# Proves: endpoint liveness. Does NOT prove registry authority.
# ---------------------------------------------------------------------------


class TestMCPCapabilityGate:
    """
    MCP capability gate enforcement.

    A command passing this gate proves only that it is listed in the MCP
    frozenset and the server accepted the call. It does NOT prove the command
    is registered in command_registry.md or schema-bound in the router.
    """

    def test_public_commands_pass_mcp_gate(self):
        """All PUBLIC_MCP_COMMANDS must not raise PermissionError."""
        server = InnerLightMCPServer(mode="default")
        for cmd in sorted(PUBLIC_MCP_COMMANDS):
            tool_name = cmd.lstrip("/")
            try:
                server.dispatch(tool_name, {})
            except PermissionError:
                pytest.fail(
                    f"PermissionError raised for public command {cmd!r} — "
                    f"MCP gate blocked a command it should allow."
                )
            except Exception:
                pass  # Any non-PermissionError is acceptable — gate passed.

    def test_dev_commands_pass_mcp_gate_in_dev_mode(self):
        """All DEV_MCP_COMMANDS must not raise PermissionError in dev mode."""
        server = InnerLightMCPServer(mode="dev")
        for cmd in sorted(DEV_MCP_COMMANDS):
            tool_name = cmd.lstrip("/")
            try:
                server.dispatch(tool_name, {})
            except PermissionError:
                pytest.fail(
                    f"PermissionError raised for dev command {cmd!r} in dev mode — "
                    f"MCP gate blocked a command it should allow."
                )
            except Exception:
                pass

    def test_dev_commands_blocked_by_mcp_gate_in_default_mode(self):
        """DEV_MCP_COMMANDS must raise PermissionError in default mode."""
        server = InnerLightMCPServer(mode="default")
        for cmd in sorted(DEV_MCP_COMMANDS):
            tool_name = cmd.lstrip("/")
            with pytest.raises(PermissionError, match="mcp_capability_gate_blocked"):
                server.dispatch(tool_name, {})

    def test_unregistered_command_raises_permission_error_not_invalid_command(self):
        """
        A command not in any MCP frozenset must raise PermissionError.

        The rejection must be PermissionError (MCP gate) — not invalid_command
        (HostRouter gate). These two rejection types MUST NOT collapse.
        """
        server = InnerLightMCPServer(mode="dev")
        with pytest.raises(PermissionError):
            server.dispatch("notreal_xyz_authority_check", {})

    def test_mcp_gate_rejection_is_not_invalid_command_response(self):
        """
        Confirm the gate raises PermissionError rather than returning a
        response containing invalid_command. These are structurally distinct.
        """
        server = InnerLightMCPServer(mode="default")
        raised_permission_error = False
        try:
            server.dispatch("notreal_xyz_authority_check", {})
        except PermissionError:
            raised_permission_error = True
        except Exception:
            pass
        assert raised_permission_error, (
            "Expected PermissionError from MCP gate for unknown command; "
            "got a different exception or no exception."
        )


# ---------------------------------------------------------------------------
# Layer 2 — HostRouter Registry + Schema Gate
# Tests use HostRouter.route() directly.
# Proves: registry presence, schema binding, invalid_command rejection.
# ---------------------------------------------------------------------------


class TestHostRouterRegistryEnforcement:
    """
    HostRouter registry and schema authority.

    Tested via HostRouter.route() directly — NOT through InnerLightMCPServer.
    A command is contextly valid only when:
      - it is present in command_registry.md (public or developer section)
      - it has a schema entry in innerlight_schemas.md
      - routing returns a status other than invalid_command
    """

    def test_all_public_registry_commands_pass_registry_gate(self):
        """
        All commands in registry["public"] must not return invalid_command.

        invalid_command here means either: not in registry, or schema-missing.
        Both are registry authority failures.
        """
        router = _make_router()
        failures = []
        for cmd in sorted(router.registry["public"]):
            result = router.route(cmd)
            if result.payload.get("status") == "invalid_command":
                reason = result.payload.get("reason", "")
                failures.append(f"{cmd} → invalid_command ({reason})")
        assert not failures, (
            "Public registry commands returned invalid_command — "
            "registry or schema authority failure:\n" + "\n".join(failures)
        )

    def test_all_developer_registry_commands_pass_registry_gate(self):
        """
        All commands in registry["developer"] must not return invalid_command.
        """
        router = _make_router()
        failures = []
        for cmd in sorted(router.registry["developer"]):
            result = router.route(cmd)
            if result.payload.get("status") == "invalid_command":
                reason = result.payload.get("reason", "")
                failures.append(f"{cmd} → invalid_command ({reason})")
        assert not failures, (
            "Developer registry commands returned invalid_command — "
            "registry or schema authority failure:\n" + "\n".join(failures)
        )

    def test_unregistered_slug_returns_invalid_command(self):
        """Unregistered slash commands must return invalid_command — not blocked."""
        router = _make_router()
        result = router.route("/notreal_xyz_authority_check")
        assert result.payload.get("status") == "invalid_command", (
            f"Expected invalid_command for unregistered command; "
            f"got: {result.payload.get('status')!r}"
        )

    def test_invalid_command_is_not_blocked(self):
        """
        invalid_command and blocked must not collapse.

        blocked = command is valid but cannot execute due to missing context.
        invalid_command = command is not recognized by the registry.
        These are distinct statuses and must remain distinct.
        """
        router = _make_router()
        result = router.route("/notreal_xyz_authority_check")
        assert result.payload.get("status") != "blocked", (
            "Unregistered command returned 'blocked' instead of 'invalid_command' — "
            "status boundary has collapsed."
        )

    def test_schema_missing_returns_invalid_command_with_schema_reason(self):
        """
        A registry-present command with its schema stripped must return
        invalid_command with reason=schema_missing_or_unusable.

        Schema presence is a required condition for registry authority.
        """
        router = _make_router()
        if not router.registry["public"]:
            pytest.skip("No public commands in registry")
        cmd = next(iter(sorted(router.registry["public"])))
        router.schemas.pop(cmd, None)
        result = router.route(cmd)
        assert (
            result.payload.get("status") == "invalid_command"
        ), f"{cmd} with schema stripped should return invalid_command"
        assert result.payload.get("reason") == "schema_missing_or_unusable", (
            f"Expected reason=schema_missing_or_unusable; "
            f"got: {result.payload.get('reason')!r}"
        )

    def test_schema_stripped_command_does_not_return_blocked(self):
        """Schema-missing must never collapse into blocked."""
        router = _make_router()
        if not router.registry["public"]:
            pytest.skip("No public commands in registry")
        cmd = next(iter(sorted(router.registry["public"])))
        router.schemas.pop(cmd, None)
        result = router.route(cmd)
        assert result.payload.get("status") != "blocked"


# ---------------------------------------------------------------------------
# Cross-layer — Registry-MCP Drift Detection
# Compares MCP frozensets against command_registry.md loaded by HostRouter.
# ---------------------------------------------------------------------------


class TestRegistryMCPDrift:
    """
    Drift detection between MCP frozensets and context command_registry.md.

    Drift forms:
      (A) Command in MCP frozenset but absent from command_registry.md
          → Registry authority violation — MCP is exposing a phantom command.

      (B) Command in command_registry.md but absent from MCP frozenset
          → Surface gap — command is valid but not exposed via MCP.
          → /trace and /remember gaps resolved by WQ-087 (2026-04-03).
    """

    def test_all_public_mcp_commands_present_in_context_registry(self):
        """
        Every command in PUBLIC_MCP_COMMANDS must exist in registry["public"].

        If a command is in the MCP surface but not in the registry, it is a
        phantom command — endpoint liveness is not backed by registry authority.
        """
        router = _make_router()
        context_public = router.registry["public"]
        phantom = PUBLIC_MCP_COMMANDS - context_public
        assert not phantom, (
            f"PUBLIC_MCP_COMMANDS contains commands absent from "
            f"context registry public section: {sorted(phantom)}"
        )

    def test_all_dev_mcp_commands_present_in_context_registry(self):
        """
        Every command in DEV_MCP_COMMANDS must exist in registry["developer"].

        If a dev MCP command is missing from the registry developer section,
        it is a phantom command without registry authority.
        """
        router = _make_router()
        context_developer = router.registry["developer"]
        phantom = DEV_MCP_COMMANDS - context_developer
        assert not phantom, (
            f"DEV_MCP_COMMANDS contains commands absent from "
            f"context registry developer section: {sorted(phantom)}"
        )

    def test_no_command_in_mcp_surface_is_absent_from_registry(self):
        """Combined check: no MCP-exposed command (public or dev) is a phantom."""
        router = _make_router()
        all_context = router.registry["public"] | router.registry["developer"]
        all_mcp = PUBLIC_MCP_COMMANDS | DEV_MCP_COMMANDS
        phantom = all_mcp - all_context
        assert not phantom, (
            f"MCP surface contains commands absent from context registry: "
            f"{sorted(phantom)}"
        )

    def test_known_registry_surface_gaps_are_bounded(self):
        """
        Commands in registry["developer"] but absent from DEV_MCP_COMMANDS.

        As of WQ-087 (2026-04-03): /trace and /remember added to DEV_MCP_COMMANDS.
        No known gaps remain.

        This test ensures no NEW surface gaps appear without explicit tracking.
        If a new gap is introduced, this test will fail — update KNOWN_SURFACE_GAPS
        with a work item reference.
        """
        router = _make_router()
        context_developer = router.registry["developer"]
        surface_gaps = context_developer - DEV_MCP_COMMANDS

        KNOWN_SURFACE_GAPS: set[str] = set()  # WQ-087: /trace and /remember resolved
        unknown_gaps = surface_gaps - KNOWN_SURFACE_GAPS

        assert not unknown_gaps, (
            f"New registry developer commands are absent from DEV_MCP_COMMANDS "
            f"(update KNOWN_SURFACE_GAPS with a work item reference): "
            f"{sorted(unknown_gaps)}"
        )

    def test_mcp_endpoint_liveness_does_not_prove_registry_authority(self):
        """
        Structural boundary assertion: a command that passes the MCP gate
        must still be tested separately for registry authority via HostRouter.

        This test proves the separation is real by confirming that routing
        a command directly through HostRouter (with schema stripped) returns
        invalid_command, even when that same command would pass the MCP gate.

        In other words: MCP gate pass ≠ registry authority pass.
        """
        router = _make_router()
        # Pick a command that is in both PUBLIC_MCP_COMMANDS and the registry.
        candidate = next(
            (
                cmd
                for cmd in sorted(PUBLIC_MCP_COMMANDS)
                if cmd in router.registry["public"]
            ),
            None,
        )
        if candidate is None:
            pytest.skip("No overlapping public command found for boundary check")

        # Strip schema to simulate registry authority failure.
        router.schemas.pop(candidate, None)

        # MCP gate would pass (command is in PUBLIC_MCP_COMMANDS).
        # HostRouter gate must fail (schema stripped = invalid_command).
        result = router.route(candidate)
        assert result.payload.get("status") == "invalid_command", (
            f"Expected invalid_command from HostRouter after schema strip on {candidate!r}; "
            f"got {result.payload.get('status')!r}. "
            f"MCP gate pass does NOT prove registry authority."
        )
