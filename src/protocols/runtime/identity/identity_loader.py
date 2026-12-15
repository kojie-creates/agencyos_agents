"""
identity_loader.py

Loads context identity files at HostRouter init and returns a single
labelled context block for injection into conversation turns.

Files read (relative to runtime_root):
    context/identity/SOUL.md
    context/identity/IDENTITY.md
    context/identity/USER.md

Behaviour:
    - Missing files are tolerated: a warning is printed to stderr, the file
      is skipped, and loading continues.
    - If all files are missing the function returns an empty string.
    - Never raises. Never crashes startup.
"""

from __future__ import annotations

import sys
from pathlib import Path

_IDENTITY_FILES = [
    "context/identity/SOUL.md",
    "context/identity/IDENTITY.md",
    "context/identity/USER.md",
]

_BLOCK_OPEN = "[INNERLIGHT IDENTITY CONTEXT]"
_BLOCK_CLOSE = "[/INNERLIGHT IDENTITY CONTEXT]"


def load_identity_context(runtime_root: Path) -> str:
    """
    Read all three context identity files and return a single labelled
    context block.

    Parameters
    ----------
    runtime_root:
        Absolute path to the project root (the directory that contains
        ``context/`` and ``runtime/``).

    Returns
    -------
    str
        Labelled context block, or empty string if no files could be read.
    """
    sections: list[str] = []

    for relative_path in _IDENTITY_FILES:
        full_path = runtime_root / relative_path
        try:
            content = full_path.read_text(encoding="utf-8").strip()
            if content:
                sections.append(content)
        except FileNotFoundError:
            print(
                f"[identity_loader] WARNING: identity file not found: {full_path}",
                file=sys.stderr,
            )
        except Exception as exc:  # pragma: no cover
            print(
                f"[identity_loader] WARNING: could not read {full_path}: {exc}",
                file=sys.stderr,
            )

    if not sections:
        return ""

    # WQ-054 — Append response-shape instruction derived from USER.md
    # constraints. This reinforces identity-level tone at the system-prompt
    # level so the host model does not drift into generic assistant framing.
    # Additive line, not prose. Identity files themselves are not modified.
    _RESPONSE_SHAPE_LINE = (
        "- response_shape: Short. Grounded. Clear. "
        "Do not offer three options when one direction is true. "
        "Do not explain yourself in the middle of an interaction."
    )

    body = "\n\n".join(sections)
    return f"{_BLOCK_OPEN}\n{body}\n{_RESPONSE_SHAPE_LINE}\n{_BLOCK_CLOSE}"
