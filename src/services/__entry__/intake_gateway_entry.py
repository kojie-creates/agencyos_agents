#!/usr/bin/env python3
"""
Intake Gateway Entry Point (ADR-016).

This service is a centralized entry point for all agent-related traffic,
routing messages to the appropriate handlers.
"""

import sys
from pathlib import Path

# Add parent directories to path
sys.path.insert(0, str(Path(__file__).parent))


def main():
    """Start the Intake Gateway service."""
    from src.auth.authorization_engine_auth import AuthorizationEngineAuth

    gateway = AuthorizationEngineAuth()

    print("Starting Intake Gateway...")
    try:
        gateway.run()
    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        gateway.close()


if __name__ == "__main__":
    main()
