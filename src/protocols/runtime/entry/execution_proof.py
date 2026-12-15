#!/usr/bin/env python3
"""
Execution proof lane for /verify.

Produces a nonce-anchored file artifact that a simulator cannot honestly reproduce.
Proof files persist for the session duration.
Stale proof artifacts from prior sessions are cleaned when this module is first used.

No external dependencies — uses only hashlib, pathlib, os, secrets from the standard library.
"""

from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)


# Session identity: set once at module import, stable for the entire process lifetime.
_SESSION_ID: str = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

_PROOF_SUBDIR: str = "execution_proof"
_SESSION_MARKER: str = ".session"

# One-shot flag: ensures stale proof cleanup runs at most once per process.
_STALE_CLEANED: bool = False


class ProofResult:
    """Carries the result of one execution proof attempt."""

    __slots__ = ("state", "nonce", "proof_path", "sha256", "detail")

    def __init__(
        self,
        *,
        state: str,
        nonce: str,
        proof_path: str,
        sha256: str,
        detail: str,
    ) -> None:
        self.state = state             # "confirmed" | "mismatch" | "failed"
        self.nonce = nonce
        self.proof_path = proof_path   # absolute path string; empty on execution-class failure
        self.sha256 = sha256           # sha256 hex digest; empty on execution-class failure
        self.detail = detail


def _proof_dir(state_root: Path) -> Path:
    return state_root / _PROOF_SUBDIR


def _clean_stale_if_needed(state_root: Path) -> None:
    """
    Remove proof files from prior sessions (runs at most once per process).

    Writes a session marker so the next boot can detect and clean these files.
    Cleanup is best-effort: OSError at any step is silently ignored.
    """
    global _STALE_CLEANED  # noqa: PLW0603
    if _STALE_CLEANED:
        return
    _STALE_CLEANED = True

    proof_dir = _proof_dir(state_root)
    try:
        proof_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        logger.warning("execution_proof: proof directory creation failed: %s", exc)
        return

    marker_path = proof_dir / _SESSION_MARKER

    if marker_path.exists():
        try:
            prior_session = marker_path.read_text(encoding="utf-8").strip()
        except OSError as exc:
            logger.warning("execution_proof: session marker read failed: %s", exc)
            prior_session = ""

        if prior_session != _SESSION_ID:
            # Different session: remove all proof files (not the marker yet).
            for f in proof_dir.iterdir():
                if f.is_file() and f.name != _SESSION_MARKER:
                    try:
                        f.unlink()
                    except OSError as exc:
                        logger.warning("execution_proof: stale proof file cleanup failed for %s: %s", f.name, exc)

    # Stamp the current session identifier.
    try:
        marker_path.write_text(_SESSION_ID, encoding="utf-8")
    except OSError as exc:
        # Non-fatal: cleanup is best-effort.
        logger.warning("execution_proof: session marker write failed: %s", exc)


def run_execution_proof(state_root: Path) -> ProofResult:
    """
    Write a nonce-anchored proof file, compute sha256 over the on-disk body,
    and verify that readback matches the nonce recovered from the filename.

    Filename format:  proof_{nonce}_{write_timestamp}.txt
    File body:        nonce (bare hex string, no trailing newline)

    The nonce is always recoverable from the filename alone by splitting the
    stem on '_' and taking index 1 (stem format: "proof_<nonce>_<timestamp>").

    Three result states:
      confirmed — write, hash, and readback all match expected nonce
      mismatch  — execution occurred but file contents do not match (integrity-class failure)
      failed    — write/read/hash path could not complete (execution-class failure)
    """
    _clean_stale_if_needed(state_root)

    # Generate a 32-hex-char nonce (lowercase hex, no underscores).
    nonce = secrets.token_hex(16)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    filename = f"proof_{nonce}_{timestamp}.txt"

    proof_dir = _proof_dir(state_root)

    try:
        proof_dir.mkdir(parents=True, exist_ok=True)
        proof_path = proof_dir / filename

        # Write the nonce as the file body (no trailing newline: body IS the nonce).
        proof_path.write_text(nonce, encoding="utf-8")

        # Compute sha256 over the actual on-disk file bytes.
        on_disk_bytes = proof_path.read_bytes()
        sha256_hex = hashlib.sha256(on_disk_bytes).hexdigest()

        # Recover the nonce from filename alone.
        # Stem format: "proof_{nonce}_{timestamp}".
        # Split at most twice on '_' so nonce is always at index 1.
        stem_parts = proof_path.stem.split("_", 2)
        recovered_nonce = stem_parts[1] if len(stem_parts) >= 3 else ""

        # Readback: compare on-disk body to nonce recovered from filename.
        readback_body = proof_path.read_text(encoding="utf-8")

        if readback_body != nonce:
            return ProofResult(
                state="mismatch",
                nonce=nonce,
                proof_path=str(proof_path.resolve()),
                sha256=sha256_hex,
                detail=(
                    "readback body does not match expected nonce"
                    " — integrity-class failure"
                ),
            )

        if recovered_nonce != nonce:
            return ProofResult(
                state="mismatch",
                nonce=nonce,
                proof_path=str(proof_path.resolve()),
                sha256=sha256_hex,
                detail=(
                    "nonce recovered from filename does not match written nonce"
                    " — integrity-class failure"
                ),
            )

        return ProofResult(
            state="confirmed",
            nonce=nonce,
            proof_path=str(proof_path.resolve()),
            sha256=sha256_hex,
            detail="write, hash, and readback all match expected nonce",
        )

    except Exception as exc:
        return ProofResult(
            state="failed",
            nonce=nonce,
            proof_path="",
            sha256="",
            detail=(
                "write/read/hash path could not complete"
                f" — execution-class failure: {' '.join(str(exc).split())}"
            ),
        )
