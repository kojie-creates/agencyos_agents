"""
Async event loop configuration for pytest-asyncio in unit tests.
This conftest provides proper event loop handling for async test fixtures.
"""

import pytest
import asyncio


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests."""
    import tempfile
    import os
    
    # Create temporary directory for cache files if needed
    cache_dir = tempfile.mkdtemp()
    cache_env = f"PYTEST_ASYNCIO_CACHE_DIR={cache_dir}"
    
    # Set environment variable to use session scope cache
    os.environ.setdefault("PYTEST_ASYNCIO_DEFAULT_FIXTURE_LOOP_SCOPE", "module")
    
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="function")
async def async_runner():
    """Async runner fixture for functions needing event loop."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    try:
        yield loop
    finally:
        loop.close()
