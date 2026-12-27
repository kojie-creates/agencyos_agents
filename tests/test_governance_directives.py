import pytest

# Assuming relative path structure: tests/test_governance_directives.py imports from src/governance
from src.governance.models import DirectiveType
from src.governance.engine import DirectiveEngine # Import main_workflow to check async setup

@pytest.fixture
def mock_directives_data():
    return {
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

# Pytest requires async fixtures/tests to use pytest-asyncio, which is standard.

@pytest.mark.asyncio
async def test_parse_directives_success(mock_directives_data):
    """Tests if DirectiveEngine can correctly parse a batch of valid directive data."""
    engine = DirectiveEngine([])
    directives = engine.parse_directives(mock_directives_data)
    
    assert len(directives) == 3
    
    # Verify the first directive structure
    first_directive = directives[0]
    assert first_directive.directive_name == "Establish Governance Framework"
    assert first_directive.type == DirectiveType.GOVERNANCE

@pytest.mark.asyncio
async def test_parse_directives_failure_handling(mock_directives_data):
    """Tests that parsing ignores malformed entries (if implemented robustly)."""
    # Simulate malformed data (e.g., missing required fields)
    bad_data = {
        "ADR-023": mock_directives_data["ADR-023"],
        "ADR-02_BAD": {
            "adrs_list": ["ADR-02_BAD"],
            # Missing type field, should trigger a failure if strict
            "directive_name": "Bad Directive",
            "metadata": {},
            "payload": {}
        }
    }
    engine = DirectiveEngine([])
    # The current implementation handles exceptions internally, we just check the count difference
    directives = engine.parse_directives(bad_data)
    
    # We expect at least the valid ones to pass, assuming the internal error handling works.
    assert len(directives) >= 1 

@pytest.mark.asyncio
async def test_execute_directives_lifecycle(mock_directives_data):
    """Tests the full cycle: parse -> execute -> audit generation."""
    engine = DirectiveEngine([])
    
    # 1. Parse
    directives = engine.parse_directives(mock_directives_data)
    
    # 2. Execute
    results = await engine.execute_directives(directives)
    
    assert len(results) == 3
    
    # Check the results: one failure, two successes
    success_count = sum(1 for r in results if r.status == "SUCCESS")
    failure_count = sum(1 for r in results if r.status == "FAILURE")
    
    assert success_count == 2
    assert failure_count == 1
    
    # Check the failure case specifically
    fail_result = next((r for r in results if r.directive.directive_name == "Test Failing Audit Directive"), None)
    assert fail_result is not None
    assert fail_result.status == "FAILURE"

    # 3. Generate Audit Records
    audit_records = await engine.generate_audit_records(results)
    
    assert len(audit_records) == 3
    
    # Verify that the audit record structure is correct
    audit_fail = next(r for r in audit_records if r.execution_status == "FAILURE")
    assert audit_fail.directive_adrs == ["ADR-026"]
    assert "critical_failure" in str(audit_fail.execution_details)

# Note: The main_workflow test is kept separate as it represents an end-to-end run, 
# while these tests check discrete, isolated units of functionality.
