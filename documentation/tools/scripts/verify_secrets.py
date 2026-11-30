"""
Verify all required Orin secrets are present and non-empty.

Checks Keychain on macOS, environment variables on other platforms.

Usage:
    python tools/scripts/verify_secrets.py

Exit code 0 = all present. Exit code 1 = one or more missing.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.secret_loader import get_secret, KEYCHAIN_SERVICE, _IS_MACOS  # noqa: E402

REQUIRED_SECRETS = [
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "STRIPE_SECRET_KEY",
    "STRIPE_WEBHOOK_SECRET",
    "STRIPE_PRICE_PRO",
    "STRIPE_PRICE_ENTERPRISE",
]


def main():
    source = f"Keychain ({KEYCHAIN_SERVICE})" if _IS_MACOS else "environment variables"
    print(f"Verifying secrets from {source}:\n")

    results = {}
    for key in REQUIRED_SECRETS:
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            value = get_secret(key)
        results[key] = bool(value)

    all_pass = True
    for key, present in results.items():
        status = "PASS" if present else "FAIL"
        if not present:
            all_pass = False
        print(f"  [{status}]  {key}")

    print()
    if all_pass:
        print("All secrets present.")
    else:
        missing = [k for k, v in results.items() if not v]
        print(f"{len(missing)} missing: {', '.join(missing)}")
        if _IS_MACOS:
            print("Run 'python tools/scripts/provision_secrets.py' to store missing secrets.")
        else:
            print("Set the missing keys as environment variables.")

    sys.exit(0 if all_pass else 1)


if __name__ == "__main__":
    main()
