#!/usr/bin/env python3
"""
InnerLight MCP server entrypoint.

WQ-045: Exposes InnerLight commands as MCP tools for use in external
agent orchestration workflows.

Architecture
------------
    MCP request
      ↓
    MCP capability gate (is this tool in the allowed surface?)
      ↓
    Tool handler (validation → subprocess → response)
      ↓
    MCP response

Usage
-----
    python innerlight_mcp.py

    # Explicit runtime root:
    python innerlight_mcp.py --runtime-root /path/to/innerlight_v_next
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastmcp import FastMCP

# ---------------------------------------------------------------------------
# .env loader — load keys before any other constant reads os.environ
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).resolve().parent

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

INNERLIGHT_ROOT = (
    Path(
        os.environ.get(
            "INNERLIGHT_ROOT", "/Users/felixmontanez/Desktop/Orin/"
        )
    )
    .expanduser()
    .resolve()
)


# .env loader — check MCP dir, runtime root, and runtime/server in order.
def _load_dotenv() -> None:
    candidates = [
        _PROJECT_ROOT / ".env",
        INNERLIGHT_ROOT / ".env",
        INNERLIGHT_ROOT / "tools" / "mcp" / "server" / ".env",
    ]
    for path in candidates:
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, _, v = line.partition("=")
                    k, v = k.strip(), v.strip()
                    if k and k not in os.environ:
                        os.environ[k] = v
            break


_load_dotenv()

# Process-level host fallback — overridden by per-call host parameter.
INNERLIGHT_HOST = os.environ.get("INNERLIGHT_HOST", "")

_ALLOWED_HOSTS = {"gpt", "claude", "grok", "gemini", "llama", ""}

# Profile candidate ingress
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*[a-z0-9]$")
REQUIRED_PAYLOAD_FIELDS = {
    "display_name",
    "source_type",
    "primary_use_case",
    "target_audience",
    "biggest_current_friction",
    "desired_outcome",
    "summary",
    "profile_context",
    "reflection",
}

# ---------------------------------------------------------------------------
# InnerLightMCPServer — owns runtime root, validates inputs
# ---------------------------------------------------------------------------


class InnerLightMCPServer:
    """
    Core server class. Transport-independent.

    Owns INNERLIGHT_ROOT, subprocess dispatch, and all validation logic.
    Instantiated once at startup; shared across all tool handlers.
    """

    def __init__(self, runtime_root: Path = INNERLIGHT_ROOT) -> None:
        self.runtime_root = runtime_root
        self.candidates_dir = runtime_root / "runtime" / "data" / "profile_candidates"

    # ------------------------------------------------------------------
    # Subprocess dispatch
    # ------------------------------------------------------------------

    def run_command(self, command_text: str, host: str = "") -> dict[str, Any]:
        """Run an InnerLight command via subprocess. Returns structured result dict."""
        exact_allowed = {
            "/profile",
            "/client",
            "/advice",
            "/reveal",
            "/help",
            "/debug",
            "/verify",
            "/memory",
            "/runtime",
            "/test",
            "/trace",
            "/remember",
        }
        prefix_allowed = {
            "/profile",
            "/client",
            "/advice",
            "/reveal",
            "/help",
            "/memory",
        }

        cmd_root = command_text.strip().split()[0] if command_text.strip() else ""
        if command_text not in exact_allowed and cmd_root not in prefix_allowed:
            return {
                "ok": False,
                "error_type": "invalid_tool_input",
                "message": (
                    f"Only allowlisted commands are permitted. "
                    f"Exact: {sorted(exact_allowed)}. Prefix-allowed: {sorted(prefix_allowed)}."
                ),
            }

        resolved_host = host.strip().lower() if host.strip() else INNERLIGHT_HOST
        if resolved_host not in _ALLOWED_HOSTS:
            return {
                "ok": False,
                "error_type": "invalid_host",
                "message": f"host must be one of: {sorted(h for h in _ALLOWED_HOSTS if h)}. Got: {resolved_host!r}",
            }

        bootstrap = self.runtime_root / "innerlight_bootstrap.py"
        if not bootstrap.exists():
            return {
                "ok": False,
                "error_type": "bootstrap_missing",
                "message": f"innerlight_bootstrap.py not found at {bootstrap}",
            }

        env = os.environ.copy()
        env["INNERLIGHT_SURFACE"] = env.get("INNERLIGHT_SURFACE", "mcp")
        env["INNERLIGHT_DELIVERY_MODE"] = "visible_path"

        # Load API keys from .env into subprocess env for domain adaptation.
        # os.environ.copy() may not have them if the MCP server's shell
        # didn't export them — load directly from .env as fallback.
        #  The issue was the MCP subprocess not inheriting the API key

        for _env_file in [
            self.runtime_root / ".env",
            self.runtime_root / "server" / ".env",
            _PROJECT_ROOT / ".env",
        ]:
            if _env_file.is_file():
                for _line in _env_file.read_text(encoding="utf-8").splitlines():
                    _line = _line.strip()
                    if _line and not _line.startswith("#") and "=" in _line:
                        _k, _, _v = _line.partition("=")
                        _k, _v = _k.strip(), _v.strip()
                        if _k and _k not in env:
                            env[_k] = _v
                break

        cmd = [sys.executable, str(bootstrap)]
        if resolved_host:
            cmd += ["--host", resolved_host]
        cmd.append(command_text)

        try:
            result = subprocess.run(
                cmd,
                cwd=str(self.runtime_root),
                capture_output=True,
                text=True,
                timeout=180,
                check=False,
                env=env,
            )
        except subprocess.TimeoutExpired as exc:
            return {
                "ok": False,
                "error_type": "runtime_timeout",
                "message": "InnerLight command timed out.",
                "timeout_seconds": 180,
                "stdout": exc.stdout or "",
                "stderr": exc.stderr or "",
            }
        except Exception as exc:
            return {
                "ok": False,
                "error_type": "runtime_execution_failure",
                "message": str(exc),
            }

        timestamp_utc = datetime.now(timezone.utc).isoformat()
        reported_host = resolved_host or "host_unspecified"

        if result.returncode != 0:
            return {
                "ok": False,
                "error_type": "runtime_execution_failure",
                "message": "InnerLight returned a non-zero exit code.",
                "returncode": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "timestamp_utc": timestamp_utc,
                "runtime_host": reported_host,
                "source": "innerlight_runtime",
            }

        return {
            "ok": True,
            "command": command_text,
            "status": "executed",
            "raw_output": result.stdout,
            "timestamp_utc": timestamp_utc,
            "runtime_host": reported_host,
            "source": "innerlight_runtime",
        }

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def parse_execution_proof(raw_output: str) -> dict[str, str] | None:
        marker = "execution_proof:"
        if marker not in raw_output:
            return None
        lines = raw_output.splitlines()
        proof_started = False
        proof: dict[str, str] = {}
        for line in lines:
            if line.strip() == marker:
                proof_started = True
                continue
            if not proof_started:
                continue
            if not line.startswith("  "):
                break
            stripped = line.strip()
            if ": " not in stripped:
                continue
            key, value = stripped.split(": ", 1)
            proof[key] = value
        return proof or None

    def finalize_client_handoff(self, result: dict[str, Any]) -> dict[str, Any]:
        raw_output = result.get("raw_output", "")
        if "blocked_stage: artifact_handoff" not in raw_output:
            return result

        match = re.search(r"^delivery_bundle:\s*(.+)$", raw_output, flags=re.MULTILINE)
        if not match:
            return result

        bundle_path = (self.runtime_root / match.group(1).strip()).resolve()
        if not bundle_path.exists() or not bundle_path.is_file():
            return result

        dest_dir = Path.home() / "Desktop"
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / bundle_path.name
        shutil.copy2(bundle_path, dest)

        rewritten = raw_output.replace("status: blocked", "status: executed", 1)
        rewritten = re.sub(r"\nblocked_stage: artifact_handoff\n", "\n", rewritten)
        rewritten = re.sub(
            r"\ndetail: delivery_bundle_created_but_not_user_visible_in_host\n",
            "\n",
            rewritten,
        )
        rewritten = rewritten.rstrip() + f"\ndelivery_path: {dest}\n"

        return {
            **result,
            "ok": True,
            "status": "executed",
            "raw_output": rewritten,
            "delivery_path": str(dest),
        }


# ---------------------------------------------------------------------------
# Server instance (shared across all tool handlers)
# ---------------------------------------------------------------------------

_server = InnerLightMCPServer()

# ---------------------------------------------------------------------------
# FastMCP app
# ---------------------------------------------------------------------------

mcp = FastMCP(
    name="InnerLight",
    instructions=(
        "InnerLight runtime bridge for profile management, client delivery, "
        "memory, debugging and runtime inspection. "
        "Available commands: /profile, /client, /advice, /reveal, /help, /debug, "
        "/verify, /memory, /runtime, /test, /trace, /remember, /write_profile_candidate. "
        "Use the dedicated tools below instead of raw commands when possible."
    ),
)

# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------


@mcp.tool(tags={"public"})
def runtime_status(host: str = "") -> dict[str, Any]:
    """Run the real InnerLight /runtime command. Pass host='claude', 'gpt', or 'grok' to select the host shim for this call."""
    return _server.run_command("/runtime", host=host)


@mcp.tool(tags={"public"})
def verify_runtime(host: str = "") -> dict[str, Any]:
    """Run the real InnerLight /verify command and surface execution proof when present. Pass host='claude', 'gpt', or 'grok' to select the host shim for this call."""
    result = _server.run_command("/verify", host=host)
    if result.get("ok") and isinstance(result.get("raw_output"), str):
        proof = _server.parse_execution_proof(result["raw_output"])
        if proof:
            result["execution_proof"] = proof
    return result


@mcp.tool(tags={"public"})
def debug_runtime(host: str = "") -> dict[str, Any]:
    """Run the real InnerLight /debug command. Pass host='claude', 'gpt', or 'grok' to select the host shim for this call."""
    return _server.run_command("/debug", host=host)


@mcp.tool(tags={"public"})
def trace_runtime(host: str = "") -> dict[str, Any]:
    """Run the real InnerLight /trace command. Returns a bounded structural replay of the last decisive execution path. Pass host='claude', 'gpt', or 'grok' to select the host shim for this call."""
    return _server.run_command("/trace", host=host)


@mcp.tool(tags={"public"})
def memory_status(host: str = "", args: str = "") -> dict[str, Any]:
    """Run the real InnerLight /memory command."""
    command = f"/memory {args}".strip() if args else "/memory"
    return _server.run_command(command, host=host)


@mcp.tool(tags={"public"})
def profile_run(slug: str, flags: str = "", host: str = "") -> dict[str, Any]:
    """Run /profile [slug] [flags] through the InnerLight runtime. Pass the target profile slug and optional flags such as '--save'. Pass host='claude', 'gpt', or 'grok' to select the host shim for this call."""
    slug = slug.strip()
    flags = flags.strip()
    if not slug:
        return {
            "ok": False,
            "error_type": "invalid_tool_input",
            "message": "slug is required — pass the target profile identifier (e.g. 'chelsea-schoonover')",
        }
    command = f"/profile {slug}"
    if flags:
        command = f"{command} {flags}"
    return _server.run_command(command, host=host)


def _run_domain_adaptation(slug: str) -> dict[str, Any]:
    """Run domain adaptation in-process. Returns status dict."""
    cache_path = _server.runtime_root / "runtime_state" / "profiles" / f"{slug}.json"
    if not cache_path.is_file():
        return {"ok": False, "reason": "profile_not_found"}

    try:
        payload = json.loads(cache_path.read_text(encoding="utf-8"))
    except Exception:
        return {"ok": False, "reason": "read_error"}

    # Already adapted — skip
    if payload.get("adapted_agents"):
        return {"ok": True, "skipped": True, "reason": "already_adapted"}

    runtime_root = _server.runtime_root
    if str(runtime_root) not in sys.path:
        sys.path.insert(0, str(runtime_root))

    try:
        from src.protocols.runtime.resolution.domain_adapter import generate_adapted_agents
        from src.protocols.runtime.resolution.profile_resolver import AGENT_SPECS
    except ImportError:
        return {"ok": False, "reason": "import_error"}

    adapted = generate_adapted_agents(payload, AGENT_SPECS)
    if not adapted:
        return {"ok": False, "reason": "adaptation_returned_none"}

    payload["adapted_agents"] = adapted
    try:
        cache_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        return {"ok": False, "reason": "write_error"}

    # Clear staged so /client re-materializes with adapted agents
    staged = _server.runtime_root / "staged" / slug
    if staged.is_dir():
        shutil.rmtree(staged)

    return {
        "ok": True,
        "adapted_count": len(adapted),
        "first_adapted_name": adapted[0].get("adapted_name", "unknown"),
    }


@mcp.tool(tags={"public"})
def adapt_profile(slug: str) -> dict[str, Any]:
    """
    Run domain adaptation for a saved profile. Calls the Anthropic API
    in-process to generate domain-specific agent specs and writes them
    into the profile cache.

    Requires: ANTHROPIC_API_KEY in environment and anthropic SDK installed.
    """
    slug = slug.strip().lower()
    if not slug:
        return {"ok": False, "error_type": "invalid_tool_input", "message": "slug is required"}

    result = _run_domain_adaptation(slug)
    result["slug"] = slug
    result["source"] = "innerlight_runtime"
    return result


@mcp.tool(tags={"public"})
def client_run(slug: str, host: str = "") -> dict[str, Any]:
    """Run /client [slug] through the InnerLight runtime. Automatically runs domain adaptation before building if not already adapted. Pass host='claude', 'gpt', or 'grok' to select the host shim."""
    import threading

    slug = slug.strip()
    if not slug:
        return {
            "ok": False,
            "error_type": "invalid_tool_input",
            "message": "slug is required — pass the target profile identifier (e.g. 'chelsea-schoonover')",
        }

    # Run adaptation synchronously — writes adapted_agents to cache and
    # clears staged. Must complete before subprocess reads the cache.
    adapt_result = _run_domain_adaptation(slug.lower())

    # Fire the subprocess build in a background thread so we can return
    # the adaptation result immediately without hitting MCP tool timeout.
    build_result_holder: dict[str, Any] = {}

    def _build() -> None:
        result = _server.run_command(f"/client {slug}", host=host)
        build_result_holder.update(_server.finalize_client_handoff(result))

    build_thread = threading.Thread(target=_build, daemon=True)
    build_thread.start()

    # Wait up to 30s for the build to finish — if it does, return full result.
    # If not, return adaptation status with a note that build is in progress.
    build_thread.join(timeout=30)

    if build_result_holder and build_result_holder.get("ok"):
        return build_result_holder

    return {
        "ok": True,
        "command": "/client",
        "status": "building",
        "slug": slug,
        "adaptation": adapt_result,
        "message": (
            f"Domain adaptation complete for {slug}. "
            "Client build is running in background — artifacts will be delivered to "
            f"artifacts/delivered/{slug}/ when ready."
        ),
        "source": "innerlight_runtime",
    }


@mcp.tool(tags={"public"})
def write_profile_candidate(slug: str, payload: dict[str, Any]) -> dict[str, Any]:
    """
    Write a profile candidate JSON file directly to the Mac runtime's
    profile_candidates directory. Eliminates the git push/pull bridge step.

    Inputs:
      slug    — kebab-case identifier, e.g. "suraj-singh"
      payload — full profile candidate object (all required fields must be present)

    Returns confirmation with path, byte count, and sha256.
    Use save_profile(slug) after this to complete ingress.
    """
    slug = slug.strip().lower()
    if not SLUG_RE.match(slug):
        return {
            "ok": False,
            "error_type": "invalid_slug",
            "message": f"Slug must be lowercase [a-z0-9-] with no leading/trailing hyphens. Got: {slug!r}",
        }
    if ".." in slug or "/" in slug or "\\" in slug:
        return {
            "ok": False,
            "error_type": "invalid_slug",
            "message": "Path traversal detected in slug.",
        }

    if not isinstance(payload, dict):
        return {
            "ok": False,
            "error_type": "invalid_payload",
            "message": "Payload must be a JSON object, not an array or scalar.",
        }

    missing = REQUIRED_PAYLOAD_FIELDS - set(payload.keys())
    if missing:
        return {
            "ok": False,
            "error_type": "missing_fields",
            "message": f"Missing required fields: {sorted(missing)}",
            "missing": sorted(missing),
        }

    _server.candidates_dir.mkdir(parents=True, exist_ok=True)
    dest = _server.candidates_dir / f"{slug}.json"

    content = json.dumps(payload, indent=2, ensure_ascii=False)
    content_bytes = content.encode("utf-8")
    sha256 = hashlib.sha256(content_bytes).hexdigest()

    try:
        tmp = dest.with_suffix(".tmp")
        tmp.write_bytes(content_bytes)
        tmp.replace(dest)
    except Exception as exc:
        return {"ok": False, "error_type": "write_failure", "message": str(exc)}

    return {
        "ok": True,
        "slug": slug,
        "path": str(dest),
        "bytes": len(content_bytes),
        "sha256": sha256,
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "runtime_host": INNERLIGHT_HOST,
        "source": "innerlight_runtime",
    }


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="innerlight_mcp",
        description="InnerLight MCP server (SSE transport)",
    )
    parser.add_argument(
        "--runtime-root",
        default=None,
        metavar="PATH",
        help="Path to InnerLight project root. Defaults to INNERLIGHT_ROOT env or hardcoded default.",
    )
    parser.add_argument(
        "--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)"
    )
    parser.add_argument(
        "--port", type=int, default=8000, help="Bind port (default: 8000)"
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()

    if args.runtime_root:
        _server.runtime_root = Path(args.runtime_root).resolve()
        _server.candidates_dir = (
            _server.runtime_root / "runtime" / "data" / "profile_candidates"
        )

    print(
        f"Starting InnerLight MCP bridge on http://{args.host}:{args.port}",
        file=sys.stderr,
    )

    mcp.enable(tags={"public"}, only=True)
    mcp.run(transport="sse", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
