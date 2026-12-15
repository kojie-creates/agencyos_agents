#!/usr/bin/env python3
"""
Runner Service Standalone Health Check
Per ADR-015: Fail-Closed Security & Production Readiness

This script can be run standalone or via healthcheck probe.
"""

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.services.runner_service.health_check import check_liveness, check_readiness
import json


def main():
    """Main entry point for health check."""
    
    liveness = check_liveness()
    readiness = check_readiness()
    
    result = {
        "liveness": str(liveness).lower(),
        "readiness": str(readiness).lower()
    }
    
    print(json.dumps(result))
    
    # Exit with appropriate code
    if not liveness:
        sys.exit(1)
    elif not readiness:
        sys.exit(0)  # Service is alive but not ready yet
    else:
        sys.exit(0)


if __name__ == "__main__":
    main()
