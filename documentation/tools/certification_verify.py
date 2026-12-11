"""
tools/certification_verify.py — WQ-3544.

Offline CLI verification tool for certification bundles, hash chains,
and export manifests.

Three modes:
    python tools/certification_verify.py --chain <evidence_chain.jsonl>
    python tools/certification_verify.py --manifest <manifest.json>
    python tools/certification_verify.py <bundle_dir>

Exit codes:
    0 — verification passed
    1 — verification failed (details on stderr)
    2 — usage error (missing arguments)

--chain and --manifest modes import only runtime.certification (stdlib + optional
cryptography).  --bundle mode additionally imports runtime.submission.verifier.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
from pathlib import Path

# Allow direct invocation (python tools/certification_verify.py) by ensuring
# the project root is on sys.path so runtime.certification imports resolve.
_project_root = pathlib.Path(__file__).resolve().parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))  # pragma: no cover — only when run directly


def verify_chain_file(chain_path: Path) -> tuple[bool, list[str]]:
    """
    Load a JSONL chain file and verify using HashChain.verify_chain().

    Returns (ok, errors).  ok is True if the chain is intact.
    """
    errors: list[str] = []

    if not chain_path.exists():
        return False, [f"Chain file not found: {chain_path}"]

    from src.protocols.runtime.certification.hash_chain import HashChain
    from src.protocols.runtime.certification.schema import CertifiedRecord

    records = []
    try:
        with open(chain_path, "r", encoding="utf-8") as fh:
            for i, line in enumerate(fh, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append(CertifiedRecord.from_dict(json.loads(line)))
                except (json.JSONDecodeError, KeyError, TypeError) as exc:
                    errors.append(f"Line {i}: {exc}")
                    return False, errors
    except OSError as exc:  # pragma: no cover — permission error, hard to trigger in tests
        errors.append(f"Cannot read chain file: {exc}")
        return False, errors

    if not records:
        return True, []

    if not HashChain.verify_chain(records):
        errors.append("Hash chain verification failed")
        return False, errors

    return True, []


def verify_manifest_file(manifest_path: Path) -> tuple[bool, list[str]]:
    """
    Load a manifest JSON file and verify the Ed25519 signature.

    Returns (ok, errors).  ok is True if the signature is valid.
    """
    errors: list[str] = []

    if not manifest_path.exists():
        return False, [f"Manifest file not found: {manifest_path}"]

    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return False, [f"Invalid manifest JSON: {exc}"]
    except OSError as exc:  # pragma: no cover — permission error, hard to trigger in tests
        return False, [f"Cannot read manifest file: {exc}"]

    sig = data.get("signature")
    pub_pem = data.get("public_key_pem")

    if not sig or not pub_pem:
        return False, ["Manifest is unsigned — no signature or public_key_pem"]

    from src.protocols.runtime.certification.signer import ExportSigner
    from src.protocols.runtime.certification.schema import ExportManifest

    manifest = ExportManifest(
        export_id=data.get("export_id", ""),
        exported_at=data.get("exported_at", ""),
        record_count=data.get("record_count", 0),
        root_hash=data.get("root_hash", ""),
        signature=sig,
        public_key_pem=pub_pem,
    )

    signer = ExportSigner()
    if signer.verify_export(manifest):
        return True, []

    errors.append("Signature verification failed")
    return False, errors


def verify_bundle_dir(bundle_dir: Path) -> tuple[bool, list[str]]:
    """
    Full bundle verification via runtime.submission.verifier.

    Returns (ok, errors).  ok is True if the bundle passes all checks.
    """
    if not bundle_dir.exists() or not bundle_dir.is_dir():
        return False, [f"Bundle directory not found: {bundle_dir}"]

    from src.protocols.runtime.submission.verifier import verify_certification_package  # pragma: no cover

    try:  # pragma: no cover
        result = verify_certification_package(bundle_dir)  # pragma: no cover
    except Exception as exc:  # pragma: no cover
        return False, [f"Bundle verification error: {exc}"]
    # remainder of this function needs a full bundle fixture; excluded from unit coverage.
    if result.valid:  # pragma: no cover
        return True, []
    return False, list(result.errors)  # pragma: no cover


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint.  0=pass, 1=fail, 2=usage error."""
    parser = argparse.ArgumentParser(
        description="Verify certification bundles, hash chains, and manifests.",
    )
    parser.add_argument(
        "target",
        nargs="?",
        help="Bundle directory for full verification",
    )
    parser.add_argument(
        "--chain",
        type=Path,
        default=None,
        help="Verify a hash chain JSONL file",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="Verify a manifest.json signature",
    )
    args = parser.parse_args(argv)

    if args.chain is not None:
        ok, errors = verify_chain_file(args.chain)
    elif args.manifest is not None:
        ok, errors = verify_manifest_file(args.manifest)
    elif args.target is not None:
        ok, errors = verify_bundle_dir(Path(args.target))
    else:
        parser.print_help()
        return 2

    if ok:
        print("Verification passed.")
        return 0

    for err in errors:
        print(f"FAIL: {err}", file=sys.stderr)
    return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
