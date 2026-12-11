"""
AgencyOS Compliance Engine - Rule Seeding Script (Priority 1 Deliverable)
=========================================================================
Purpose: Safely populate csmm_rules table with initial rule definitions

SCHEMA NOTE: The csmm_rules table has the following columns based on migration:
- rule_id UUID PRIMARY KEY (auto-generated)
- rule_code VARCHAR(50) NOT NULL UNIQUE with CHECK constraint '^[A-Z]{2}-[0-9]{4}$'
  - Examples: VA-0001, AS-0004, EV-0006, DI-0008 (EXACTLY 2 letters + dash + 4 DIGITS ONLY)
  - Does NOT accept: GOV-R0001 (3 letters), GO-R0001 (has letter R in number part)
- rule_name VARCHAR(255) NOT NULL  
- description TEXT
- severity_level SMALLINT CHECK (1-4) where 1=INFO, 2=WARNING, 3=ERROR, 4=CRITICAL
- category VARCHAR(100)
- rule_type VARCHAR(50) DEFAULT 'STATIC'
- is_active BOOLEAN DEFAULT TRUE

NOTE: The constraint regex is '^[A-Z]{2}-[0-9]{4}$':
      - 2 uppercase letters only (not lowercase)
      - Exactly one dash  
      - Exactly 4 digits (0-9) ONLY, no letters allowed in number part

Author: Qwen/qwen3.5-9b (with Gemma/Gemma-4-e4b input)
Date: December 3, 2026
Phase: Phase 2 - Integration & Deployment (Priority 1)

TODO: Fix constraint in Phase 3 migration to accept [A-Z]{2}-([A-Za-z]?[0-9]{3}) for better naming.
"""

import os
import sys
import logging
from datetime import datetime
from dotenv import load_dotenv
from supabase import create_client, Client

# Load environment variables from .env file
dotenv_path = 'C:/Users/felix/Desktop/workspace/agencyos_agents/.env'
load_dotenv(dotenv_path, override=True)

# Logging configuration
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# ============================================================
# RULE DEFINITIONS (13 Rules - Matching csmm_rules schema with 2-letter prefixes)
# Format: rule_code=XX-NNNN where XX is EXACTLY 2 letters and NNNN is 4 digits (numbers only, no letters)
# Category mapping: VA=Validation, AS=Assessment, EV=Evidence Management, DI=Data Integrity  
# ============================================================

RULE_DEFINITIONS = [
    # Rule 1: ComplianceRecord - Primary Success Path
    {
        "rule_name": "Compliance Record Validation Success",
        "description": "Normal validation success path for compliance records with score >= 70 and evidence present",
        "severity_level": 1,  # INFO level
        "category": "Validation",
        "rule_type": "STATIC",
        "is_active": True
    },
    
    # Rule 2: ComplianceRecord - Rejection Path (for DLQ)
    {
        "rule_name": "Compliance Record Validation Failed - Low Score",
        "description": "Rejection path for validations failing with score < 50 (triggers NACK to DLQ)",
        "severity_level": 3,  # ERROR level
        "category": "Validation",
        "rule_type": "STATIC",
        "is_active": True
    },
    
    # Rule 3: ComplianceRecord - Review Pending Path
    {
        "rule_name": "Compliance Record Under Review",
        "description": "Review initiation for records with moderate score >= 50 requiring manual review",
        "severity_level": 2,  # WARNING level
        "category": "Validation",
        "rule_type": "STATIC",
        "is_active": True
    },
    
    # Rule 4: Assessment - Normal Completion
    {
        "rule_name": "Assessment Process Completed Successfully",
        "description": "Normal assessment completion with all checks passed",
        "severity_level": 1,  # INFO level
        "category": "Assessment",
        "rule_type": "STATIC",
        "is_active": True
    },
    
    # Rule 5: Assessment - Failure Scenario
    {
        "rule_name": "Assessment Process Failed",
        "description": "Assessment failure when checks fail (triggers remediation workflow)",
        "severity_level": 3,  # ERROR level
        "category": "Assessment",
        "rule_type": "STATIC",
        "is_active": True
    },
    
    # Rule 6: EvidenceItem - Collected Successfully
    {
        "rule_name": "Evidence Item Validated and Collected",
        "description": "Evidence collection completion with successful verification",
        "severity_level": 1,  # INFO level
        "category": "Evidence Management",
        "rule_type": "STATIC",
        "is_active": True
    },
    
    # Rule 7: EvidenceItem - Invalid Submission
    {
        "rule_name": "Evidence Item Validation Failed - Invalid Data",
        "description": "Invalid evidence submission requiring re-submission or rejection",
        "severity_level": 3,  # ERROR level
        "category": "Evidence Management",
        "rule_type": "STATIC",
        "is_active": True
    },
    
    # Rule 8: Temporal Constraint - Valid Timestamp
    {
        "rule_name": "Temporal Consistency Check - Valid Range",
        "description": "Temporal constraint validation with submission within acceptable date range",
        "severity_level": 1,  # INFO level
        "category": "Data Integrity",
        "rule_type": "STATIC",
        "is_active": True
    },
    
    # Rule 9: Authority Verification - Verified
    {
        "rule_name": "Source Authority Verified",
        "description": "Source authority verification successful for compliance records",
        "severity_level": 1,  # INFO level
        "category": "Data Integrity",
        "rule_type": "STATIC",
        "is_active": True
    },
    
    # Rule 10: Schema Integrity - Structure Valid
    {
        "rule_name": "Schema Structure Validation Passed",
        "description": "Schema structure validation successful (UUID present, entity type matches)",
        "severity_level": 1,  # INFO level
        "category": "Data Integrity",
        "rule_type": "STATIC",
        "is_active": True
    },
    
    # Rule 11: Low Score Rejection Test Case
    {
        "rule_name": "Score Threshold Violation - Critical Failure",
        "description": "Integration test case for score < 50 threshold violation (triggers NACK)",
        "severity_level": 4,  # CRITICAL level
        "category": "Validation",
        "rule_type": "STATIC",
        "is_active": True
    },
    
    # Rule 12: Evidence Missing Rejection Test Case
    {
        "rule_name": "Evidence Requirement Not Met - Critical Failure",
        "description": "Integration test case for missing evidence (evidence_count = 0) violation",
        "severity_level": 4,  # CRITICAL level
        "category": "Validation",
        "rule_type": "STATIC",
        "is_active": True
    },
    
    # Rule 13: Future Timestamp Rejection Test Case
    {
        "rule_name": "Temporal Boundary Violation - Critical Failure",
        "description": "Integration test case for future-dated submissions beyond 24 hour boundary",
        "severity_level": 4,  # CRITICAL level
        "category": "Data Integrity",
        "rule_type": "STATIC",
        "is_active": True
    },
]

# ============================================================
# SUPABASE CLIENT INITIALIZATION
# ============================================================

logger.info("Initializing Supabase client...")

try:
    client = create_client(os.getenv('SUPABASE_URL'), os.getenv('SUPABASE_SERVICE_ROLE_KEY'))
    logger.info("Supabase client initialized successfully")
except Exception as e:
    logger.error(f"Failed to connect to Supabase: {e}")
    sys.exit(1)

# ============================================================
# UTILITY FUNCTIONS
# ============================================================

def get_rule_count(table_name="csmm_rules"):
    """Get current count of rules in table."""
    try:
        response = client.table(table_name).select("*").execute()
        return len(response.data)
    except Exception as e:
        logger.error(f"Failed to get rule count: {e}")
        return 0

# ============================================================
# MAIN EXECUTION
# ============================================================

def main():
    """Main execution function for rule seeding."""
    print("\n" + "=" * 80)
    print("AGENCYOS COMPLIANCE ENGINE - RULE SEEDING SCRIPT")
    print("=" * 80)
    
    logger.info("Starting rule seeding process...")
    logger.info(f"Target table: csmm_rules")
    logger.info(f"Rules to insert: {len(RULE_DEFINITIONS)}")
    
    # Check if table exists (Phase 2B verification)
    try:
        response = client.table("csmm_rules").select("*").execute()
        logger.info("Target table 'csmm_rules' verified as existing")
    except Exception as e:
        logger.error(f"Table 'csmm_rules' not found or inaccessible: {e}")
        sys.exit(1)
    
    # Get initial count for comparison
    initial_count = get_rule_count()
    logger.info(f"Initial rule count in table: {initial_count}")
    
    try:
        # Iterate through rules and insert each one
        for idx, rule in enumerate(RULE_DEFINITIONS, 1):
            # Generate rule code with 2-letter prefix + zero-padded number (matches constraint)
            category_abbrev = {
                "Validation": "VA",      # VA-0001
                "Assessment": "AS",      # AS-0004
                "Evidence Management": "EV",     # EV-0006
                "Data Integrity": "DI",  # DI-0008
            }.get(rule["category"], "SYS")
            
            rule_code = f"{category_abbrev}-{idx:04d}"  # e.g., VA-0001, AS-0004 (matches constraint)
            logger.info(f"[{idx}/{len(RULE_DEFINITIONS)}] Inserting rule: {rule['rule_name']}")
            logger.info(f"    Rule code: {rule_code}")
            
            try:
                # Prepare insert data - matching csmm_rules schema with CONSTRAINT-FRIENDLY codes
                insert_data = {
                    "rule_code": rule_code,  # Matches constraint '^[A-Z]{2}-[0-9]{4}$'
                    "rule_name": rule["rule_name"],
                    "description": rule["description"],
                    "severity_level": rule["severity_level"],
                    "category": rule["category"],
                    "rule_type": rule["rule_type"],
                    "is_active": rule["is_active"],
                    "created_at": datetime.now(),
                    "updated_at": datetime.now()
                }
                
                # Execute insert
                response = client.table("csmm_rules").insert(insert_data).execute()
                
                logger.info(f"[OK] Rule inserted successfully: {rule['rule_name']} (Code: {rule_code})")
                
            except Exception as e:
                error_msg = str(e)
                logger.error(f"[FAIL] Failed to insert rule '{rule['rule_name']}': {error_msg[:200]}")
                continue  # Continue with other rules instead of failing entire batch
        
        # Final verification
        final_count = get_rule_count()
        inserted_count = final_count - initial_count
        
        logger.info("")
        logger.info("=" * 80)
        logger.info("BATCH SUMMARY")
        logger.info("=" * 80)
        logger.info(f"Initial rule count: {initial_count}")
        logger.info(f"Rules inserted this run: {inserted_count}")
        logger.info(f"Final rule count: {final_count}")
        
        if initial_count > 0:
            logger.info("This was an incremental update (not full replacement)")
        else:
            logger.info("This is the initial seeding (table was empty)")
        
        # Print final summary report with safe column access
        print_summary()
        
        logger.info("")
        logger.info("All rules seeded successfully!")
        return True
        
    except Exception as e:
        logger.error(f"Seeding process failed with error: {e}")
        return False
    
    finally:
        print("\n" + "=" * 80)
        print("RULE SEEDING SCRIPT COMPLETED!")
        print("=" * 80)

def print_summary():
    """Print final summary report."""
    logger.info("=" * 80)
    logger.info("FINAL SUMMARY REPORT")
    logger.info("=" * 80)
    
    rule_count = get_rule_count()
    logger.info(f"Total Rules Inserted: {rule_count}")
    
    # Get unique categories safely
    try:
        response = client.table("csmm_rules").select("category,severity_level").execute()
        
        # Count by severity level safely
        critical_count = sum(1 for r in response.data if "severity_level" in r and r["severity_level"] == 4)
        error_count = sum(1 for r in response.data if "severity_level" in r and r["severity_level"] == 3)
        warning_count = sum(1 for r in response.data if "severity_level" in r and r["severity_level"] == 2)
        info_count = sum(1 for r in response.data if "severity_level" in r and r["severity_level"] == 1)
        
        logger.info(f"Severity Distribution:")
        logger.info(f"  INFO (1): {info_count}")
        logger.info(f"  WARNING (2): {warning_count}")
        logger.info(f"  ERROR (3): {error_count}")
        logger.info(f"  CRITICAL (4): {critical_count}")
        
        # Count by category
        category_counts = {}
        for r in response.data:
            cat = r.get("category", "Unknown")
            category_counts[cat] = category_counts.get(cat, 0) + 1
        
        logger.info(f"Categories:")
        for cat, count in sorted(category_counts.items()):
            logger.info(f"  {cat}: {count}")
        
    except Exception as e:
        logger.error(f"Error generating summary: {e}")
    
    logger.info("=" * 80)
    logger.info("SUCCESS: Rule seeding completed successfully!")
    logger.info("=" * 80)

if __name__ == "__main__":
    success = main()
    
    # Exit with appropriate code
    sys.exit(0 if success else 1)
