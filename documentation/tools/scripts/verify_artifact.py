#!/usr/bin/env python3
"""
WQ-293 — Artifact Verification Script

Standalone script to verify a CanonicalDecisionArtifact using only the
verification public key (no private key required).

Usage:
    python -m tools.scripts.verify_artifact <path-to-artifact-json>

The verification public key is expected at:
    context/keys/orin-decision-artifact-verification.pub

If the artifact was signed with a rotated key, use --key-id to specify which
key to use for verification. The key registry maps key_id -> public_key_path.

Environment:
    ORIN_VERIFICATION_KEY_PATH  — override the default verification key path
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Project root: two levels up from this file's directory
PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Verify a CanonicalDecisionArtifact")
    parser.add_argument("artifact_path", type=Path, help="Path to artifact JSON file")
    parser.add_argument(
        "--key-id",
        default="orin-decision-artifact-key-2026",
        help="Key ID to verify with (default: orin-decision-artifact-key-2026)",
    )
    parser.add_argument(
        "--verbose", "-v", action="store_true", help="Print phase-by-phase results"
    )
    args = parser.parse_args()

    artifact_path: Path = args.artifact_path
    if not artifact_path.exists():
        print(f"ERROR: artifact file not found: {artifact_path}", file=sys.stderr)
        sys.exit(1)

    try:
        artifact_dict = json.loads(artifact_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        print(f"ERROR: invalid JSON in artifact file: {e}", file=sys.stderr)
        sys.exit(1)

    # Load the verification key
    key_path_env = Path(os.environ.get("ORIN_VERIFICATION_KEY_PATH", ""))
    if key_path_env.exists():
        verification_key_path = key_path_env
    else:
        verification_key_path = PROJECT_ROOT / "context" / "keys" / "orin-decision-artifact-verification.pub"

    if not verification_key_path.exists():
        print(
            f"ERROR: verification key not found at {verification_key_path}",
            file=sys.stderr,
        )
        sys.exit(1)

    key_hex = verification_key_path.read_text(encoding="utf-8").strip()
    public_key_bytes = bytes.fromhex(key_hex)

    # Import verifier
    try:
        from src.protocols.runtime.decision_artifact.verifier import (
            verify_artifact_dict,
            PhaseOutcome,
        )
    except ImportError as e:
        print(f"ERROR: could not import verifier: {e}", file=sys.stderr)
        sys.exit(1)

    result = verify_artifact_dict(artifact_dict)

    if args.verbose:
        for phase, phase_result in [
            ("Phase 1 — Signature", result.phase1),
            ("Phase 2 — Content Hash", result.phase2),
            ("Phase 3 — Integrity", result.phase3),
        ]:
            status = "PASS" if phase_result.passed else "FAIL"
            print(f"  {phase}: [{status}] {phase_result.message}")
        print()

    if result.all_passed:
        print(f"VERIFIED: artifact {result.artifact_id} is cryptographically valid")
        sys.exit(0)
    else:
        print(f"INVALID: artifact {result.artifact_id} failed verification")
        sys.exit(1)


if __name__ == "__main__":
    import os
    main()
