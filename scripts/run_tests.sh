#!/bin/bash
# ==================================================
# scripts/run_tests.sh
# MANDATE: Sets up the necessary PYTHONPATH environment variables
# to allow pytest to discover all local source directories (src, core, enums, services)
# and then executes the comprehensive unit test suite.
# ==================================================

echo "--- [SETUP] Setting up Python Path for Testing ---"
# Add the root directory and key subdirectories to the PYTHONPATH
export PYTHONPATH=$PYTHONPATH:$(pwd):./src:./core:./enums:.

# Check if pytest is installed before running tests
if ! command -v pytest &> /dev/null
then
    echo "ERROR: pytest could not be found. Please run 'pip install --user pytest' first."
    exit 1
fi

echo "--- [EXECUTION] Running Comprehensive Unit Test Suite ---"
# Run the tests, forcing a clean, isolated execution context
pytest --verbose ./tests/unit/test_compliance_validator.py ./tests/unit/test_state_service.py

EXIT_CODE=$?

if [ $EXIT_CODE -eq 0 ]; then
    echo ""
    echo "=================================================="
    echo "✅ UNIT TEST SUITE SUCCESS: All tests passed!"
    echo "The core business logic contracts are proven stable and repeatable."
    echo "=================================================="
else
    echo ""
    echo "=================================================="
    echo "❌ UNIT TEST FAILURE: One or more fundamental unit tests failed."
    echo "Please review the errors above. The system requires debugging before SIT."
    echo "=================================================="
fi

exit $EXIT_CODE
