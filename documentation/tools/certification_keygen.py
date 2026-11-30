"""
tools/certification_keygen.py — WQ-3544.

Generate an Ed25519 key pair and write PEM files compatible with ExportSigner.

Usage:
    python tools/certification_keygen.py [--output-dir <dir>] [--overwrite]

Dependencies:
    cryptography >= 2.6

Exit codes:
    0 — key pair generated
    1 — error (file exists, permissions, etc.)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def generate_ed25519_keypair(
    output_dir: Path,
    overwrite: bool = False,
) -> tuple[Path, Path]:
    """
    Generate an Ed25519 key pair and write PEM files to *output_dir*.

    Returns (private_key_path, public_key_path).

    Raises FileExistsError if either key file exists and *overwrite* is False.
    """
    priv_path = output_dir / "certification_private.pem"
    pub_path = output_dir / "certification_public.pem"

    if not overwrite:
        if priv_path.exists():
            raise FileExistsError(f"Private key already exists: {priv_path}")
        if pub_path.exists():
            raise FileExistsError(f"Public key already exists: {pub_path}")

    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )
    from cryptography.hazmat.primitives.serialization import (
        Encoding,
        NoEncryption,
        PrivateFormat,
        PublicFormat,
    )

    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key()

    priv_pem = private_key.private_bytes(
        Encoding.PEM,
        PrivateFormat.PKCS8,
        NoEncryption(),
    )
    pub_pem = public_key.public_bytes(
        Encoding.PEM,
        PublicFormat.SubjectPublicKeyInfo,
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    priv_path.write_bytes(priv_pem)
    pub_path.write_bytes(pub_pem)

    # Best-effort restrictive permissions on private key.
    try:
        import os
        os.chmod(str(priv_path), 0o600)
    except Exception:  # pragma: no cover — best-effort; chmod may fail on some platforms
        pass

    return priv_path, pub_path


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint.  0=success, 1=error."""
    parser = argparse.ArgumentParser(
        description="Generate Ed25519 key pair for certification signing.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("runtime_state"),
        help="Output directory (default: runtime_state/)",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite existing key files",
    )
    args = parser.parse_args(argv)

    try:
        priv_path, pub_path = generate_ed25519_keypair(
            args.output_dir, args.overwrite,
        )
        print(f"Private key: {priv_path}")
        print(f"Public key:  {pub_path}")
        return 0
    except FileExistsError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print("Use --overwrite to replace existing keys.", file=sys.stderr)
        return 1
    except Exception as exc:  # pragma: no cover — only unexpected runtime errors
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
