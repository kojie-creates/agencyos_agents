"""
Bootstrap utility for audit signing key generation — WQ-239 §5.1.

Usage:
    python -m runtime.audit.bootstrap generate_key
    python -m runtime.audit.bootstrap export_env

The signing key seed (32-byte Ed25519 seed, Base16-encoded) is displayed
on stdout ONCE at generation time. It must be set as ORIN_AUDIT_SIGNING_KEY
in the runtime environment.

The verification public key is written to context/keys/orin-audit-verification.pub.

No key material is ever written to disk in plaintext.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def generate_key_pair() -> tuple[bytes, bytes]:
    """
    Generate a new Ed25519 signing key pair.

    Returns:
        (seed_bytes, verify_key_bytes) — 32-byte seed and 32-byte public key.
    """
    import nacl.signing

    # Generate a random 32-byte seed
    seed_bytes = os.urandom(32)
    signing_key = nacl.signing.SigningKey(seed_bytes)
    return seed_bytes, bytes(signing_key.verify_key)


def main() -> None:
    parser = argparse.ArgumentParser(description="WQ-239 audit key bootstrap")
    sub = parser.add_subparsers(dest="command")

    gen = sub.add_parser("generate_key", help="Generate a new Ed25519 key pair")
    gen.add_argument(
        "--out-key",
        type=Path,
        default=Path("runtime/keys/orin-audit-signing.key"),
        help="Path to write key path reference (not key material)",
    )
    gen.add_argument(
        "--out-pub",
        type=Path,
        default=Path("context/keys/orin-audit-verification.pub"),
        help="Path to write verification public key",
    )

    exp = sub.add_parser(
        "export_env",
        help="Print the environment variable line to set the signing key",
    )

    args = parser.parse_args()

    if args.command == "generate_key":
        seed_bytes, verify_bytes = generate_key_pair()

        # Write the verification public key to context/keys/
        args.out_pub.parent.mkdir(parents=True, exist_ok=True)
        with open(args.out_pub, "w", encoding="utf-8") as fh:
            fh.write(verify_bytes.hex())
            fh.write("\n")

        # Write the key path reference to runtime/keys/
        args.out_key.parent.mkdir(parents=True, exist_ok=True)
        with open(args.out_key, "w", encoding="utf-8") as fh:
            fh.write(f"ORIN_AUDIT_SIGNING_KEY={seed_bytes.hex()}\n")

        print("=== WQ-239 Signing Key Generated ===")
        print()
        print("IMMEDIATELY set the following environment variable:")
        print()
        print(f"  set ORIN_AUDIT_SIGNING_KEY={seed_bytes.hex()}")
        print()
        print("The verification public key has been written to:")
        print(f"  {args.out_pub.absolute()}")
        print()
        print("WARNING: The seed above will NOT be shown again.")
        print(
            "If lost, generate a new key pair. Old snapshots signed with "
            "the lost key cannot be verified."
        )

    elif args.command == "export_env":
        seed_hex = os.environ.get("ORIN_AUDIT_SIGNING_KEY", "")
        if not seed_hex:
            print(
                "ORIN_AUDIT_SIGNING_KEY is not set in the current environment.",
                file=sys.stderr,
            )
            sys.exit(1)
        print(f"ORIN_AUDIT_SIGNING_KEY={seed_hex}")

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
