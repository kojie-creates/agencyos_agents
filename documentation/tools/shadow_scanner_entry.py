#!/usr/bin/env python3
"""Shadow AI Surface Discovery — standalone binary entry point.

Packaged via PyInstaller for client-side deployment.
Identifies AI-related services, endpoints, and traffic patterns
across network, cloud, and local environment. Flags candidates for
governance classification and enforcement.

Modes:
  Connected (default):  binary sends results to Niti Logic API
  Local-only (--local-only): writes report to disk, no egress

Usage:
    ./shadow-scanner --env acme-corp --targets 10.0.0.0/24,172.16.0.0/24
    ./shadow-scanner --env acme-corp --cloud aws --report-to https://api.nitilogic.com/scanner/results
    ./shadow-scanner --env acme-corp --inspect --local-only --output ./report.json
"""

import argparse
import json
import os
import subprocess  # noqa: used in process inspection
import sys
import urllib.request
import urllib.error
from datetime import datetime, timezone


# Known AI-related environment variable patterns
_AI_API_KEY_PATTERNS = [
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "AZURE_OPENAI_KEY",
    "HUGGINGFACE_TOKEN",
    "COHERE_API_KEY",
    "AI21_API_KEY",
    "REPLICATE_API_TOKEN",
    "TOGETHER_API_KEY",
    "MISTRAL_API_KEY",
    "GROQ_API_KEY",
    "DEEPSEEK_API_KEY",
    "GOOGLE_API_KEY",
    "PALM_API_KEY",
    "GEMINI_API_KEY",
    "AWS_BEDROCK_",
    "VERTEX_API",
]

# Known AI Python packages
_AI_PACKAGES = [
    "openai", "anthropic", "langchain", "llama-index",
    "transformers", "diffusers", "sentence-transformers",
    "triton", "vllm", "ollama", "torch", "tensorflow",
    "cohere", "ai21", "replicate", "mistralai",
    "google-generativeai", "bedrock",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Shadow AI Surface Discovery — identify AI-related services, endpoints, and traffic patterns",
    )
    parser.add_argument(
        "--env", required=True,
        help="Environment identifier (e.g. acme-corp-prod)",
    )
    parser.add_argument(
        "--targets",
        help="Comma-separated CIDR ranges (e.g. 10.0.0.0/24,172.16.0.0/16)",
    )
    parser.add_argument(
        "--cloud",
        help="Cloud providers (comma-separated: aws,azure,gcp)",
    )
    parser.add_argument(
        "--config-dir",
        help="IaC configs directory (terraform, helm, ansible, cloudformation)",
    )
    parser.add_argument(
        "--inspect",
        action="store_true",
        default=False,
        help="Enable local process/config inspection (env vars, packages, containers)",
    )
    parser.add_argument(
        "--local-only",
        action="store_true",
        default=False,
        help="No egress — write report to disk only",
    )
    parser.add_argument(
        "--report-to",
        help="Niti Logic API endpoint for results (e.g. https://api.nitilogic.com/scanner/results)",
    )
    parser.add_argument(
        "--output", "-o",
        help="Local file path for report JSON",
    )
    parser.add_argument(
        "--api-key",
        help="API key for authenticated upload",
    )
    parser.add_argument(
        "--passive",
        action="store_true",
        default=False,
        help="Passive mode (SYN-only, no banner grabbing)",
    )
    return parser.parse_args()


def _inspect_local_environment(env_id: str) -> dict:
    """Scan local environment for AI-related artifacts.

    Checks env vars for API keys, installed Python packages,
    and running containers. Returns findings dict.
    """
    findings = {
        "environment_id": env_id,
        "api_key_detected": [],
        "ai_packages": [],
        "running_containers": [],
    }

    # Check env vars for AI API keys
    for key in os.environ:
        upper = key.upper()
        for pattern in _AI_API_KEY_PATTERNS:
            if pattern in upper and os.environ[key].strip():
                findings["api_key_detected"].append(key)

    # Check installed pip packages
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "list", "--format=json"],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode == 0:
            installed = json.loads(result.stdout)
            for pkg in installed:
                if pkg["name"].lower() in _AI_PACKAGES:
                    findings["ai_packages"].append(pkg)
    except (subprocess.TimeoutExpired, json.JSONDecodeError, FileNotFoundError):
        pass

    # Check running containers (Docker)
    try:
        result = subprocess.run(
            ["docker", "ps", "--format", "{{.Image}}"],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode == 0:
            for line in result.stdout.strip().splitlines():
                img = line.strip()
                if img:
                    findings["running_containers"].append(img)
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass

    return findings


def run_scan(args: argparse.Namespace) -> dict:
    """Run surface discovery using runtime/discovery module."""
    from src.protocols.runtime.discovery import run_scan, format_report
    from src.protocols.runtime.discovery.schema import ScanResult

    providers = []
    if args.cloud:
        providers.extend(p.strip() for p in args.cloud.split(","))

    scan_result: ScanResult = run_scan(args.env, provider_names=providers or None)
    report = format_report(scan_result, environment_name=args.env)

    # Build risk summary from risk_classifications
    risk_summary = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for rc in scan_result.risk_classifications:
        level = str(rc.risk_level)
        if level == "CRITICAL":
            risk_summary["critical"] += 1
        elif level == "HIGH":
            risk_summary["high"] += 1
        elif level == "MEDIUM":
            risk_summary["medium"] += 1
        elif level == "LOW":
            risk_summary["low"] += 1

    result = {
        "scan_id": scan_result.scan_id,
        "environment_id": scan_result.environment_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": {
            "total_discovered": len(scan_result.discovered_agents),
            "risk_summary": risk_summary,
            "providers_used": list(scan_result.providers_used),
        },
        "agents": [a.to_dict() for a in scan_result.discovered_agents],
        "classifications": [rc.to_dict() for rc in scan_result.risk_classifications],
        "report": report.to_dict(),
    }

    # Optional local inspection
    if args.inspect:
        result["local_inspection"] = _inspect_local_environment(args.env)

    return result


def upload_report(url: str, api_key: str | None, result: dict) -> None:
    """POST results to Niti Logic API."""
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["X-API-Key"] = api_key

    data = json.dumps(result).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")

    try:
        with urllib.request.urlopen(req) as resp:
            body = resp.read().decode("utf-8")
            print(f"  Upload: HTTP {resp.status}")
    except urllib.error.HTTPError as e:
        print(f"  Upload failed: HTTP {e.code}", file=sys.stderr)
        if args := result:  # keep reference
            pass
        sys.exit(1)
    except urllib.error.URLError as e:
        print(f"  Upload failed: {e.reason}", file=sys.stderr)
        sys.exit(1)


def main() -> None:
    args = parse_args()

    print("Shadow AI Surface Discovery")
    print(f"  Environment: {args.env}")
    print(f"  Targets:     {args.targets or '(none)'}")
    print(f"  Cloud:       {args.cloud or '(none)'}")
    print(f"  Config dir:  {args.config_dir or '(none)'}")
    print(f"  Inspect:     {'yes' if args.inspect else 'no'}")
    print(f"  Mode:        {'local-only (no egress)' if args.local_only else 'connected'}")
    print()

    if args.targets:
        os.environ["DISCOVERY_CIDR_TARGETS"] = args.targets
    if args.config_dir:
        os.environ["DISCOVERY_CONFIG_DIR"] = args.config_dir

    # Validate mode
    if args.local_only and not args.output:
        print("Warning: --local-only without --output will print report to stdout only.", file=sys.stderr)
    if not args.local_only and not args.report_to and not args.output:
        print("Note: no --report-to or --output set. Report will print to stdout.", file=sys.stderr)

    print("Running scan...")
    result = run_scan(args)

    summary = result["summary"]
    print("\nScan complete:")
    print(f"  Total items: {summary['total_discovered']}")
    print(f"  Risk:        {summary['risk_summary']}")
    print(f"  Providers:   {summary['providers_used']}")

    if args.inspect and "local_inspection" in result:
        li = result["local_inspection"]
        print(f"  Local env:   {len(li.get('api_key_detected', []))} API key patterns, {len(li.get('ai_packages', []))} AI packages, {len(li.get('running_containers', []))} containers")

    # Write local report
    if args.output:
        with open(args.output, "w") as f:
            json.dump(result, f, indent=2, default=str)
        print(f"  Report:      {args.output}")

    # Upload unless local-only
    if args.report_to and not args.local_only:
        print(f"  Upload:      {args.report_to}")
        upload_report(args.report_to, args.api_key, result)
        print("  Done.")
    elif not args.output:
        print("\nReport preview:")
        print(json.dumps(result, indent=2, default=str)[:2000])

    print("\nDone.")


if __name__ == "__main__":
    main()
