"""
Secrets retrieval module for Orin.

Primary backend: macOS Keychain via `security` CLI.
Fallback: os.environ (non-Mac environments or unlocked keys).

Usage:
    from tools.secret_loader import get_secret
    api_key = get_secret("ANTHROPIC_API_KEY")

To store a secret in Keychain (one-time setup):
    from tools.secret_loader import store_secret
    store_secret("ANTHROPIC_API_KEY", "sk-ant-...")

Or run the interactive provisioning script:
    python tools/scripts/provision_secrets.py
"""
from __future__ import annotations

import os
import subprocess
import sys
import warnings
from pathlib import Path

KEYCHAIN_SERVICE = "com.innerlight.orin"

_IS_MACOS = sys.platform == "darwin"


def _load_dotenv() -> None:
    """Load .env from project root into os.environ without overwriting existing vars."""
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.is_file():
        return
    try:
        for raw in env_path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except OSError:
        pass


_load_dotenv()


def get_secret(key_name: str) -> str:
    """
    Retrieve a secret by name.

    Tries macOS Keychain first (service=com.innerlight.orin, account=key_name).
    Falls back to os.environ with a warning if Keychain is unavailable or the
    key is not found there.

    Returns an empty string if the key is not found anywhere.
    """
    if _IS_MACOS:
        value = _keychain_get(key_name)
        if value is not None:
            return value
        # Key not in Keychain — fall back silently to env, warn if also missing
        env_value = os.environ.get(key_name, "")
        if env_value:
            warnings.warn(
                f"Secret '{key_name}' not found in Keychain — using environment variable. "
                f"Run 'python tools/scripts/provision_secrets.py' to store it in Keychain.",
                stacklevel=2,
            )
        return env_value
    else:
        # Non-macOS: env vars only
        return os.environ.get(key_name, "")


def store_secret(key_name: str, value: str) -> None:
    """
    Store a secret in macOS Keychain.

    Uses `security add-generic-password`. If the key already exists, updates it.
    Raises RuntimeError on non-macOS platforms.
    """
    if not _IS_MACOS:
        raise RuntimeError("store_secret() is only supported on macOS")
    # Delete existing entry first (add fails if key already exists)
    subprocess.run(
        [
            "security", "delete-generic-password",
            "-s", KEYCHAIN_SERVICE,
            "-a", key_name,
        ],
        capture_output=True,  # suppress output whether it exists or not
    )
    result = subprocess.run(
        [
            "security", "add-generic-password",
            "-s", KEYCHAIN_SERVICE,
            "-a", key_name,
            "-w", value,
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Failed to store '{key_name}' in Keychain: {result.stderr.strip()}")


def _keychain_get(key_name: str) -> str | None:
    """
    Retrieve a secret from macOS Keychain. Returns None if not found.
    """
    result = subprocess.run(
        [
            "security", "find-generic-password",
            "-s", KEYCHAIN_SERVICE,
            "-a", key_name,
            "-w",  # output password only
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return None
    value = result.stdout.strip()
    return value if value else None
