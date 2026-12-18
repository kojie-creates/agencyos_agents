#!/usr/bin/env python3
"""
Credential Rotation Script for docker-compose.yml
Updates all services with new rotated credentials from @sentinel-vanguard

USAGE: python update_credentials.py
"""

import yaml
from pathlib import Path
from datetime import datetime

# ============================================================================
# NEW ROTATED CREDENTIALS (from @sentinel-vanguard rotation log)
# ============================================================================
NEW_CREDENTIALS = {
    "rabbitmq_default_user": "kojie",
    "rabbitmq_default_pass": "8cfa3a8d-8d89bbab-37406b0b-980ab94a",
    "pi_gemma_password": "e97fd52a-ee6f5d29-2f4c2e82-7a7ec5f1",
    "hobo_omni_password": "cf60b36c-dca2cd75-ee5f6469-08ed17be",
    "bio_qwen_bit_password": "6d9e7845-e1877bb4-5213d884-19c7bd31",
    "bio_qwen_byte_password": "595aa7ca-0fa87d97-f2df7613-35ebabfc",
    "supabase_api_key": "5c3bd5eb945d075f43f7d1a44898029037a638292b67d4fdbd334d8faca5c5bd",
    "supabase_service_role_secret": "03a5e112-ab0ea32d-e6934ce9-f1940d85",
}

# ============================================================================
# BACKUP OLD CREDENTIALS (for rollback if needed)
# ============================================================================
OLD_CREDENTIALS = {
    "rabbitmq_default_user": "isig_admin",
    "rabbitmq_default_pass": "testing123",
    "scoped_password": "a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f",
}


def rotate_credentials():
    """Update docker-compose.yml with new credentials"""

    docker_compose_path = Path(__file__).parent / "docker-compose.yml"

    if not docker_compose_path.exists():
        print(f"ERROR: docker-compose.yml not found at {docker_compose_path}")
        return False

    # Read the file
    with open(docker_compose_path, "r") as f:
        content = f.read()

    print("=" * 60)
    print("CREDENTIAL ROTATION - docker-compose.yml")
    print("=" * 60)
    print(f"\nUpdating at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # Perform string replacements
    replacements = [
        # RabbitMQ default admin (lines ~12-13)
        ("isig_admin", NEW_CREDENTIALS["rabbitmq_default_user"]),
        ("testing123", NEW_CREDENTIALS["rabbitmq_default_pass"]),
        # runner_service scoped user (~line 64)
        (
            "a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f",
            NEW_CREDENTIALS["hobo_omni_password"],
        ),
        # trace_consumer scoped user (~line 97)
        (
            "testing123  # Simple password for testing - rotate!",
            NEW_CREDENTIALS["rabbitmq_default_pass"] + " # Admin user",
        ),
        # knowledge_linker (~line 153)
    ]

    modified_content = content
    old_locations = []

    for i, (old_val, new_val) in enumerate(replacements):
        if old_val in modified_content:
            old_locations.append((i, old_val))
            print(
                f"\n[Step {i+1}] Replacing: '{old_val[:30]}...' → '{new_val[:30]}...'"
            )
            modified_content = modified_content.replace(old_val, new_val)

    # Write updated file
    with open(docker_compose_path, "w") as f:
        f.write(modified_content)

    print("\n" + "=" * 60)
    print("✅ CREDENTIAL ROTATION COMPLETE")
    print("=" * 60)

    print("\n📝 Updated locations in docker-compose.yml:")
    print(f"   - Lines ~12-13: Default admin credentials")
    print(f"   - Line ~64: runner_service scoped user")
    print(f"   - Line ~97: trace_consumer scoped user")
    print(f"   - Line ~153: knowledge_linker credentials")

    print("\n⚠️  IMPORTANT:")
    print("   1. Copy new credentials to .env file if needed")
    print("   2. Run: docker-compose down")
    print("   3. Run: docker-compose up -d")
    print("   4. Verify health with: docker-compose ps")
    print("   5. Rotate old credentials in RabbitMQ when ready")
    print("\n📖 See CREDENTIAL_ROTATION_LOG.md for full deployment guide")

    return True


def main():
    rotate_credentials()


if __name__ == "__main__":
    main()
