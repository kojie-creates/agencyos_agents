from pydantic import BaseModel, Field
from typing import List, Dict, Any
from enum import Enum

class DirectiveType(str, Enum):
    MIGRATION = "MIGRATION"
    GOVERNANCE = "GOVERNANCE"
    AUDIT = "AUDIT"
    EXECUTION = "EXECUTION"

class Directive(BaseModel):
    """
    Represents a single governance directive (ADR).
    
    ADR-023: Governance Directives Definition
    ADR-024: Migration Engine Specification
    ADR-025: Execution Flow Control
    ADR-026: Audit Trail Requirements
    """
    adrs_list: List[str] = Field(description="List of associated ADR numbers (e.g., [ADR-023, ADR-024])")
    type: DirectiveType
    directive_name: str = Field(description="Human-readable name of the directive.")
    metadata: Dict[str, Any] = Field(description="Contextual metadata associated with the directive.")
    # Payload can contain the specific rules or scripts
    payload: Dict[str, Any] = Field(default_factory=dict, description="Directive specific parameters or payload.")
    
    class Config:
        arbitrary_types_allowed = True
        json_encoders = {
            list: lambda v: [str(item) for item in v],
            dict: lambda v: str(v)
        }

class ExecutionResult(BaseModel):
    """Result of executing a single directive."""
    directive: Directive
    status: str = Field(description="SUCCESS, FAILURE, SKIPPED")
    logs: List[str] = Field(description="Execution log lines.")
    artifact_path: str = Field(default="", description="Path to any generated artifacts or reports.")
    execution_timestamp: str = Field(default_factory=lambda: str(datetime.datetime.utcnow()))

class AuditRecord(BaseModel):
    """Record of a completed directive execution for audit purposes."""
    record_id: str
    directive_adrs: List[str]
    execution_status: str
    executed_by: str = Field(default="SystemAgent")
    execution_details: Dict[str, Any] = Field(description="Detailed results mapping to ExecutionResult.")
    timestamp: str = Field(default_factory=lambda: str(datetime.datetime.utcnow()))

# Need to import datetime for default_factory
import datetime
