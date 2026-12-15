"""
CLI entrypoint for static-analysis Shadow AI scanners (WQ-UNI-3211).

Usage:
    python -m runtime.discovery.scanners.cli scan \\
        [--path PATH] [--image REF] [--tenant-id ID] \\
        [--fail-on {unregistered,any,never}] [--json] \\
        [--registry-fingerprint FP]

Exit codes:
    0  Clean (or --fail-on never)
    1  Unregistered LLM dep matched
    2  Scanner error
    3  Registry staleness (--registry-fingerprint mismatch)
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from datetime import datetime, timezone

from src.protocols.runtime.discovery.redaction import redact_agent
from src.protocols.runtime.discovery.scanners.container import (
    ContainerImageScanner,
    ContainerScanInput,
)
from src.protocols.runtime.discovery.scanners.sbom import SbomScanner
from src.protocols.runtime.discovery.scanners.signatures import (
    REGISTRY_VERSION,
    registry_fingerprint,
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="runtime.discovery.scanners.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    scan = sub.add_parser("scan", help="run an SBOM and/or container scan")
    scan.add_argument("--path", help="repository path to walk for lockfiles")
    scan.add_argument("--image", help="container image ref to scan")
    scan.add_argument("--oci-tarball", help="OCI tarball to walk")
    scan.add_argument("--tenant-id", default="default")
    scan.add_argument(
        "--fail-on",
        choices=("unregistered", "any", "never"),
        default="unregistered",
    )
    scan.add_argument("--json", action="store_true", help="emit JSON to stdout")
    scan.add_argument(
        "--registry-fingerprint",
        help="expected registry_fingerprint(); mismatch => exit 3",
    )
    return parser


def _serialise_match(agent) -> dict:
    return {
        "agent_id": agent.agent_id,
        "agent_name": agent.agent_name,
        "agent_type": agent.agent_type,
        "source_provider": agent.source_provider,
        "metadata": agent.metadata,
    }


def run(argv: list[str]) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    expected_fp = args.registry_fingerprint
    actual_fp = registry_fingerprint()
    if expected_fp and expected_fp != actual_fp:
        payload = {
            "scan_id": str(uuid.uuid4()),
            "tenant_id": args.tenant_id,
            "registry_version": REGISTRY_VERSION,
            "registry_fingerprint": actual_fp,
            "matches": [],
            "errors": [
                {
                    "kind": "registry_staleness",
                    "expected": expected_fp,
                    "actual": actual_fp,
                }
            ],
        }
        if args.json:
            print(json.dumps(payload))
        else:
            print(
                f"registry staleness: expected {expected_fp} got {actual_fp}",
                file=sys.stderr,
            )
        return 3

    matches = []
    errors: list[dict] = []

    if args.path:
        try:
            sbom_results = SbomScanner(args.path).scan(environment_id=args.tenant_id)
            matches.extend(sbom_results)
        except Exception as exc:  # parse / IO failure
            errors.append({"kind": "sbom_error", "message": str(exc)})

    if args.image or args.oci_tarball:
        try:
            scope = ContainerScanInput(
                image_ref=args.image,
                oci_tarball=args.oci_tarball,
            )
            container_results = ContainerImageScanner(scope).scan(
                environment_id=args.tenant_id,
            )
            matches.extend(container_results)
        except Exception as exc:
            errors.append({"kind": "container_error", "message": str(exc)})

    matches = [redact_agent(m) for m in matches]

    payload = {
        "scan_id": str(uuid.uuid4()),
        "tenant_id": args.tenant_id,
        "registry_version": REGISTRY_VERSION,
        "registry_fingerprint": actual_fp,
        "scanned_at": datetime.now(timezone.utc).isoformat(),
        "matches": [_serialise_match(m) for m in matches],
        "errors": errors,
    }

    if args.json:
        print(json.dumps(payload))
    else:
        print(
            f"scan_id={payload['scan_id']} tenant={args.tenant_id} "
            f"matches={len(matches)} errors={len(errors)}"
        )
        for m in matches:
            print(f"  - [{m.source_provider}] {m.agent_name}  ({m.agent_id})")

    if errors:
        return 2

    if args.fail_on == "never":
        return 0
    if args.fail_on == "any" and matches:
        return 1
    if args.fail_on == "unregistered" and matches:
        return 1
    return 0


def main() -> int:
    return run(sys.argv[1:])


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
