#!/usr/bin/env python3
"""
State Service Entry Point (Orchestrator)
Per ADR-009: StateService RPC Contract

This is the main entry point for the State Service that wires all components:
- StateServiceRPC: Canonical state machine interface
- EvidenceStore: Captures proof receipts for state changes
- ComplianceValidator: Validates transitions before commit

Follows ADR-015 ruleset: transactional atomicity, fail-closed security,
strict boundary enforcement.
"""

import os
import sys
import logging
from datetime import datetime
from typing import Dict, Any

# Import structured logging configuration
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from src.core.logging_config import get_logger

logger = get_logger("state_service")


def main():
    """Main entry point for State Service Orchestrator."""
    
    print("=" * 70)
    print("  AGENCYOS STATE SERVICE RPC")
    print("  Per ADR-009: Transactional Contract")
    print("  Per ADR-015: Fail-Closed Security, Dependency Injection")
    print("=" * 70)
    
    # Initialize logging
    logger.info("[STATE] Service starting...")
    
    # Parse environment configuration
    db_gateway = None
    
    try:
        from src.core.db_gateway import SupabaseDatabaseGateway
        
        db_gateway = SupabaseDatabaseGateway()
        project_name = (
            db_gateway.url.rstrip("/").split("/")[-1] if db_gateway.url else "unknown"
        )
        logger.info(f"[STATE] Database gateway initialized for project: {project_name}")
        
    except Exception as e:
        logger.error(f"[STATE] Database connection failed: {e}")
        raise
    
    # Import StateServiceRPC
    from src.services.state_service.state_service_rpc import StateServiceRPC
    
    try:
        state_service = StateServiceRPC(db_gateway=db_gateway)
        logger.info("[STATE] StateServiceRPC initialized")
        
        return state_service
        
    except Exception as e:
        logger.error(f"[STATE] StateService initialization failed: {e}")
        raise


if __name__ == "__main__":
    try:
        service = main()
        print("\n--- [SYSTEM] State Service ready for RPC calls ---")
        
        # Keep running (block on input or signal)
        while True:
            import time
            time.sleep(60)  # Poll every minute
            
    except KeyboardInterrupt:
        logger.info("[STATE] Shutdown signal received")
    except Exception as e:
        logger.error(f"[STATE] Fatal error: {e}")
        sys.exit(1)
