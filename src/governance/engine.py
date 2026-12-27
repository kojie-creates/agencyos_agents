import asyncio
import logging
from typing import List, Dict, Any
from .models import Directive, ExecutionResult, AuditRecord

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class DirectiveEngine:
    """
    The core engine responsible for parsing and executing Governance Directives.
    Handles the lifecycle from directive definition to execution tracking.
    """
    def __init__(self, initial_directives: List[Directive]):
        self._directives = initial_directives
        logger.info(f"DirectiveEngine initialized with {len(self._directives)} directives.")

    def parse_directives(self, source_data: Dict[str, Any]) -> List[Directive]:
        """
        Parses raw source data (e.g., YAML/JSON from ADR files) into structured Directive objects.
        
        Args:
            source_data: A dictionary containing directives to process.
            
        Returns:
            A list of validated Directive models.
        """
        parsed_directives: List[Directive] = []
        for key, data in source_data.get("directives", {}).items():
            try:
                # This assumes source_data structure matches the Directive model fields
                directive = Directive(**data)
                parsed_directives.append(directive)
                logger.info(f"Successfully parsed directive: {directive.directive_name}")
            except Exception as e:
                logger.error(f"Failed to parse directive {key}: {e}")
                # In a real system, this would log a warning and continue
                pass
        return parsed_directives

    async def execute_directives(self, directives: List[Directive]) -> List[ExecutionResult]:
        """
        Asynchronously executes a list of directives and collects results.
        
        Each directive execution is treated as an independent, traceable job.
        
        Args:
            directives: List of validated Directive objects to execute.
            
        Returns:
            A list of ExecutionResult models.
        """
        tasks = [self._execute_single_directive(d) for d in directives]
        results = await asyncio.gather(*tasks)
        return results

    async def _execute_single_directive(self, directive: Directive) -> ExecutionResult:
        """
        [INTERNAL] Executes the logic for a single directive. 
        This is the core point of integration with external systems/APIs.
        """
        logger.info(f"Attempting to execute directive: {directive.directive_name}...")
        
        # --- Mock Execution Logic ---
        await asyncio.sleep(0.1) # Simulate async I/O delay
        
        # Simulate success/failure based on directive content for testing
        if "FAIL_ME" in directive.directive_name:
            status = "FAILURE"
            logs = [f"Directive '{directive.directive_name}' failed due to critical constraint violation.", "Check payload."]
            return ExecutionResult(
                directive=directive,
                status=status,
                logs=logs
            )
        
        # Simulate successful execution and artifact generation
        status = "SUCCESS"
        logs = [f"Directive '{directive.directive_name}' executed successfully.", f"Processed {len(directive.payload.get('items', []))} items."]
        artifact = f"/tmp/audit/{directive.directive_name}_report.json"
        
        return ExecutionResult(
            directive=directive,
            status=status,
            logs=logs,
            artifact_path=artifact
        )

    async def generate_audit_records(self, results: List[ExecutionResult]) -> List[AuditRecord]:
        """
        Converts execution results into formalized Audit Records.
        """
        audit_records = []
        for result in results:
            # Create a unique ID based on directive and timestamp
            record_id = f"{result.directive.adrs_list[0]}_{result.directive.directive_name}_{result.execution_timestamp[:10]}"
            
            record = AuditRecord(
                record_id=record_id,
                directive_adrs=result.directive.adrs_list,
                execution_status=result.status,
                execution_details={
                    "logs": result.logs,
                    "artifact_path": result.artifact_path,
                    "timestamp": result.execution_timestamp
                }
            )
            audit_records.append(record)
        return audit_records

# Example of how to run the engine (for local testing/demonstration)
async def main_workflow():
    # 1. Load/Parse directives (Simulated loading)
    mock_directives_data = {
        "ADR-023": {
            "adrs_list": ["ADR-023"],
            "type": "GOVERNANCE",
            "directive_name": "Establish Governance Framework",
            "metadata": {"scope": "System", "priority": "High"},
            "payload": {"items": ["A", "B"]}
        },
        "ADR-024": {
            "adrs_list": ["ADR-024"],
            "type": "MIGRATION",
            "directive_name": "Execute Data Schema Migration",
            "metadata": {"source": "v1", "target": "v2"},
            "payload": {"schema_version": 2.0, "items": ["table_x", "table_y"]}
        },
        "ADR-026_FAIL": {
            "adrs_list": ["ADR-026"],
            "type": "AUDIT",
            "directive_name": "Test Failing Audit Directive",
            "metadata": {"check": "critical_failure"},
            "payload": {"items": ["FAIL_ME"]}
        }
    }
    
    engine = DirectiveEngine([])
    directives = engine.parse_directives(mock_directives_data)
    
    if not directives:
        logger.error("No directives parsed. Exiting.")
        return

    # 2. Execute directives
    results = await engine.execute_directives(directives)
    
    # 3. Generate Audit Records
    audit_records = await engine.generate_audit_records(results)
    
    print("\n--- EXECUTION COMPLETE ---")
    print(f"Successfully processed and audited {len(audit_records)} directives.")
    # Further steps would involve persisting these AuditRecords to the database (e.g., using asyncpg)

if __name__ == "__main__":
    try:
        asyncio.run(main_workflow())
    except RuntimeError as e:
        # Handles common asyncio loop errors when running in notebooks/specific environments
        if "cannot run" in str(e):
            logging.warning("Could not run async main_workflow due to environment restriction. The engine structure is sound.")
        else:
            raise e