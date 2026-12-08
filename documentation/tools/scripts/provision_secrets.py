"""
One-time setup script — store all Orin secrets in macOS Keychain.

Run once on a fresh Mac setup:
    python tools/scripts/provision_secrets.py

Each secret is prompted interactively. Press Enter to skip a key (leaves any
existing Keychain entry unchanged). Values are not echoed to the terminal.
"""
import getpass
import sys
from pathlib import Path

# Allow running from project root or tools/scripts/
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.secret_loader import store_secret, KEYCHAIN_SERVICE  # noqa: E402

SECRETS = [
    ("ANTHROPIC_API_KEY",       "Anthropic API key (sk-ant-...)"),
    ("OPENAI_API_KEY",          "OpenAI API key (sk-...)"),
    ("STRIPE_SECRET_KEY",       "Stripe secret key (sk_live_... or sk_test_...)"),
    ("STRIPE_WEBHOOK_SECRET",   "Stripe webhook signing secret (whsec_...)"),
    ("STRIPE_PRICE_PRO",        "Stripe Price ID for Pro plan (price_...)"),
    ("STRIPE_PRICE_ENTERPRISE", "Stripe Price ID for Enterprise plan (price_...)"),
]


def main():
    if sys.platform != "darwin":
        print("Error: macOS Keychain is only available on macOS.")
        sys.exit(1)

    print(f"Storing secrets in Keychain service: {KEYCHAIN_SERVICE}")
    print("Press Enter to skip any key (existing value preserved).\n")

    stored = []
    skipped = []

    for key_name, description in SECRETS:
        value = getpass.getpass(f"{description}\n  {key_name}: ").strip()
        if not value:
            skipped.append(key_name)
            print("  Skipped.\n")
            continue
        try:
            store_secret(key_name, value)
            stored.append(key_name)
            print("  Stored.\n")
        except RuntimeError as e:
            print(f"  Error: {e}\n")

    print("─" * 50)
    if stored:
        print(f"Stored ({len(stored)}): {', '.join(stored)}")
    if skipped:
        print(f"Skipped ({len(skipped)}): {', '.join(skipped)}")
    print("\nRun 'python tools/scripts/verify_secrets.py' to confirm.")


if __name__ == "__main__":
    main()
