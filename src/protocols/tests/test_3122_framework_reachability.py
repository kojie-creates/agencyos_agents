"""WQ-UNI-3122 reachability - confirm dynamic frameworks router mounted on production app.

Canonical WQ-UNI-3028 pattern: harness e2e != reachability. Tests in
test_3122_framework_api.py exercise an isolated APIRouter via create_router(),
which can pass even when the router is never included in the production app.
This test asserts /api/v1/frameworks is reachable on create_app() output.
"""
import pytest
from fastapi.testclient import TestClient

from src.protocols.runtime.evf.intake_instrument import EVFIntakeInstrument
from src.protocols.runtime.evf.rest_api import create_app


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(EVFIntakeInstrument()))


def test_frameworks_list_reachable(client: TestClient) -> None:
    r = client.get("/api/v1/frameworks")
    assert r.status_code != 404, (
        "WQ-UNI-3028 reachability: /api/v1/frameworks not mounted on production app"
    )
    assert r.status_code == 200
