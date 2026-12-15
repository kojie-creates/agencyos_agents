"""Re-export EVF auth + customer_id fixtures for tests under tests/witness/.

Mirrors the runtime/evf/conftest.py shim so 3195 REST integration tests
can use ``auth_headers`` and ``customer_id`` without duplication.
"""

from __future__ import annotations

from tests.evf.conftest import (  # noqa: F401  (fixture re-export)
    auth_headers,
    customer_id,
    evf_test_api_key,
)
