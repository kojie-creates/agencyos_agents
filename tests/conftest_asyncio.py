"""pytest-asyncio configuration for async test fixtures."""

import pytest


@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the Event Loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(name="mock_rabbitmq")
async def async_mock_rabbitmq():
    """Async mock for RabbitMQ."""
    return AsyncMock(spec=MagicMock)


@pytest_asyncio.fixture(name="mock_supabase")
async def async_mock_supabase():
    """Async mock for Supabase client."""
    mock = AsyncMock(spec=MagicMock)
    mock.rpc = AsyncMock(return_value={"data": [], "error": None})
    return mock
