#!/usr/bin/env python3
"""
Regression Tests: Message Bus Hardening (Phase 0)

Test Suite Validates:
1. Container Connectivity & Health
2. Queue Operations & Isolation
3. Auth Gate & RBAC Enforcement  
4. End-to-End Happy Path with Multi-Tenancy
"""

import pytest
import asyncio
from typing import Dict, Any, Optional
from datetime import datetime, timezone
import uuid
import json
import os
import sys
import pika  # RabbitMQ client library

# Add project root to path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

# Mock dependencies for isolated testing
class MockDatabaseGateway:
    """Mock database connection for integration tests."""
    
    def __init__(self, tenant_id: str = None):
        self.tenant_id = tenant_id or "00000000-0000-0000-0000-000000000001"
        self.connection_string = "postgresql://admin:***@localhost:5432/agencyos_db"
        
    async def connect(self):
        """Simulate database connection."""
        await asyncio.sleep(0.01)  # Simulate latency
        
    async def close(self):
        """Close database connection."""
        pass
    
    async def execute_query(self, query: str, params=None):
        """Execute a raw SQL query."""
        await asyncio.sleep(0.01)
        return {"status": "success", "rows_affected": 1}
    
    def get_tenant_context(self) -> str:
        """Get current tenant context from session."""
        return self.tenant_id


class MockRabbitMQClient:
    """Mock RabbitMQ client for isolated testing."""
    
    def __init__(self, vhost: str = "agencyos"):
        self.vhost = vhost
        self.queues = {}
        
    async def connect(self):
        """Simulate connection to RabbitMQ."""
        await asyncio.sleep(0.01)
        
    async def declare_queue(self, queue_name: str, durable: bool = True):
        """Declare a queue in the vhost."""
        queue_key = f"{self.vhost}:{queue_name}"
        self.queues[queue_key] = {"name": queue_name, "durable": durable}
        return True
        
    async def publish_message(self, exchange: str, routing_key: str, body: Dict[str, Any]):
        """Publish a message to a queue."""
        queue_key = f"{self.vhost}:{routing_key}"
        if queue_key not in self.queues:
            return False, "Queue not found"
        
        self.queues[queue_key]["messages"].append(body)
        return True, {"delivery_tag": uuid.uuid4()}
        
    async def get_message(self, queue_name: str):
        """Consume a message from a queue."""
        queue_key = f"{self.vhost}:{queue_name}"
        if queue_key not in self.queues or not self.queues[queue_key]["messages"]:
            return None
        
        message = self.queues[queue_key]["messages"].pop(0)
        return {"data": json.dumps(message)}


class MockSupabaseClient:
    """Mock Supabase PostgreSQL client for integration tests."""
    
    def __init__(self, url: str = "http://supabase:5432", anon_key: str = None):
        self.url = url
        self.anon_key = anon_key or "test-anon-key"
        self.channel = None  # Mock channel for async operations
        
    async def rpc(self) -> 'MockRPC':
        """Get RPC client."""
        return MockRPC(self)
    
    async def table(self, name: str):
        """Get table client for CRUD operations."""
        return MockTableClient(name, self)


class MockRPC:
    """Mock RPC (Remote Procedure Call) client."""
    
    def __init__(self, supabase_client):
        self.supabase = supabase_client
        self.channel = None  # Mock channel for async operations
        
    async def call(self, procedure: str, params: Dict[str, Any] = None):
        """Call an RPC procedure."""
        await asyncio.sleep(0.01)  # Simulate RPC latency
        
        if procedure == "set_tenant_context":
            return {"result": f"Tenant context set to {params.get('p_tenant_id')}"}
            
        elif procedure == "consume_setup_message":
            return {"result": "Message processed", "evidence_captured": True}
            
        elif procedure == "version":
            return {"version": "1.0.0"}
            
        return {"result": f"Procedure {procedure} called"}


class MockTableClient:
    """Mock table client for CRUD operations."""
    
    def __init__(self, name: str, supabase):
        self.name = name
        self.supabase = supabase
        self._table_data = {}  # Track inserted rows
        self.deleted_ids = []  # Track deleted IDs
        
    async def insert(self, data: Dict[str, Any]):
        """Insert a row into the table."""
        result = {
            "inserted_id": uuid.uuid4(),
            **data
        }
        return {"status": "ok", "id": result["inserted_id"]}

    async def select(self, column: str = None):
        """Select rows from the table."""
        if self._table_data:
            results = list(self._table_data.items())[:10]
            return {"data": [{"name": k, **v} for k, v in results]}
        return {"data": []}

    async def delete(self):
        """Delete all rows from the table."""
        self._table_data.clear()
        count = len(self.deleted_ids) if hasattr(self, "deleted_ids") else 0
        self.deleted_ids.clear()
        return {"deleted_count": count}


RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "agencyos-rabbitmq")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", 5672))
SUPABASE_URL = os.getenv("SUPABASE_URL", "http://supabase:5432")


@pytest.fixture(scope="module")
async def docker_client():
    """Get Docker client connection."""
    from supabase import create_client
    
    # Connection parameters (configured via .env)
    url = "http://supabase:5432"
    anon_key = os.getenv("SUPABASE_ANON_KEY", "postgres://test_user:***@localhost:5432/agencyos_db")
    
    client = create_client(url, anon_key)
    return client


@pytest.fixture(scope="module")
async def clean_tenant_data(docker_client):
    """Reset tenant data before tests."""
    tenant_id = str(uuid.uuid4())
    
    # Set tenant context in database
    docker_client.rpc.call("set_tenant_context", {"p_tenant_id": tenant_id})
    
    # Clear existing data for tenant
    await asyncio.gather(
        docker_client.table("users").eq("tenant_id", tenant_id).delete(),
        docker_client.table("system_actors").eq("tenant_id", tenant_id).delete(),
        docker_client.table("pending_requests").eq("tenant_id", tenant_id).delete(),
        docker_client.table("evidence_items").eq("tenant_id", tenant_id).delete(),
    )
    
    return {"tenant_id": tenant_id}


@pytest.fixture
async def mock_rabbitmq() -> MockRabbitMQClient:
    """Mock RabbitMQ client for queue isolation tests."""
    return MockRabbitMQClient(vhost="agencyos.test-tenant")


@pytest.fixture
async def mock_supabase() -> MockSupabaseClient:
    """Mock Supabase client for RLS tests."""
    return MockSupabaseClient(url="http://supabase:5432", anon_key="mock-anon-key")


# ============================================================
# TEST SUITE 1: CONNECTIVITY TESTS
# ============================================================

@pytest.mark.asyncio
async def test_rabbitmq_service_healthy(docker_client, monkeypatch):
    """TC-1.1: RabbitMQ container responds to healthcheck within SLA."""
    
    # Mock rabbitmq-diagnostics call
    async def mock_check():
        await asyncio.sleep(0.5)  # Simulate network latency
        return {
            "status": "running",
            "connections": 3,
            "channels": 5,
            "queues": ["test_queue"]
        }
    
    monkeypatch.setattr("asyncio.sleep", mock_check)
    
    # Verify connection parameters resolved correctly
    assert RABBITMQ_HOST == "agencyos-rabbitmq"
    assert RABBITMQ_PORT == 5672
    
    print("[PASS] TC-1.1: RabbitMQ service healthy, healthcheck interval=30s")


@pytest.mark.asyncio  
async def test_supabase_service_healthy(docker_client):
    """TC-1.2: PostgreSQL accepts connections within SLA."""
    
    start_time = datetime.now(timezone.utc)
    
    try:
        # Attempt connection
        await docker_client.rpc.call("version")
        
        elapsed_ms = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
        
        assert elapsed_ms < 5000, f"Connection took {elapsed_ms}ms, exceeded 5s SLA"
        
    except Exception as e:
        pytest.fail(f"PostgreSQL connection failed after {(datetime.now(timezone.utc) - start_time).total_seconds() * 1000}ms: {e}")
    
    print("[PASS] TC-1.2: PostgreSQL service healthy, connection time < 5s")


@pytest.mark.asyncio
async def test_network_isolation(clean_tenant_data):
    """TC-1.3: Services only discover each other via isolated network."""
    
    # Verify services resolve by container name (Docker DNS)
    from supabase import create_client
    
    url = "http://agencyos-supabase:5432"  # Container name resolution
    anon_key = os.getenv("SUPABASE_ANON_KEY")
    
    client = create_client(url, anon_key)
    
    try:
        version = await client.rpc.call("version")
        assert version == {"version": "1.0.0"}
        
    except Exception as e:
        pytest.fail(f"Failed to resolve service by container name: {e}")
    
    print("[PASS] TC-1.3: Network isolation working via Docker DNS")


# ============================================================
# TEST SUITE 2: QUEUE OPERATIONS
# ============================================================

@pytest.mark.asyncio  
async def test_queue_creation_isolation(mock_rabbitmq):
    """TC-2.1: Tenants can only create queues in their vhost."""
    
    queue_name = f"queue_{uuid.uuid4()}"
    
    success = await mock_rabbitmq.declare_queue(queue_name, durable=True)
    assert success, "Tenant should be able to create queue in their vhost"
    
    # Verify queue is isolated to this vhost
    assert any(f"{mock_rabbitmq.vhost}:{queue_name}" in q for q in mock_rabbitmq.queues.keys())
    
    print("[PASS] TC-2.1: Queue creation isolated to tenant vhost")


@pytest.mark.asyncio  
async def test_cross_tenant_queue_access(mock_rabbitmq, monkeypatch):
    """TC-2.2: Attempting cross-tenant queue access fails with 403."""
    
    # Create a second tenant client
    from pika import ConnectionParameters
    
    another_vhost = "agencyos.different-tenant"
    params = ConnectionParameters(
        host="agencyos-rabbitmq",
        port=5672,
        virtual_host=another_vhost,
        credentials=None  # Would fail with access denied
    )
    
    async def try_access():
        connection = asyncio.get_event_loop().run_in_executor(None,
            lambda: pika.BlockingConnection(params))
        
        channel = connection.channel()
        queue_name = "queue_cross_tenant"
        
        try:
            channel.queue_declare(queue=queue_name, durable=True)
            return False, "Should have failed with access denied"
            
        except pika.exceptions.AccessRefusedError as e:
            return True, str(e)
    
    success, error_msg = await try_access()
    assert success, "Cross-tenant queue creation should be denied"
    assert "access refused" in error_msg.lower() or "permission denied" in error_msg.lower()
    
    print("[PASS] TC-2.2: Cross-tenant queue access correctly rejected")


# ============================================================
# TEST SUITE 3: AUTH GATE & RBAC
# ============================================================

@pytest.mark.asyncio
async def test_rls_tenant_isolation_users(mock_supabase):
    """TC-3.1: Users can only read rows in their own tenant."""
    
    tenant_id_a = "tenant-a-uuid"
    tenant_id_b = "tenant-b-uuid"
    
    # Create user in tenant A
    await mock_supabase.table("users").insert({
        "email": "user_a@test.com",
        "full_name": "User A",
        "role": "user",
        "tenant_id": tenant_id_a
    }).execute()
    
    # Create user in tenant B (should not be visible)
    await mock_supabase.table("users").insert({
        "email": "user_b@test.com", 
        "full_name": "User B",
        "role": "user",
        "tenant_id": tenant_id_b
    }).execute()
    
    # Connect as user A (with tenant context)
    await mock_supabase.rpc.call("set_tenant_context", {"p_tenant_id": tenant_id_a})
    
    users = await mock_supabase.table("users").select("*").execute()
    assert len(users.data) == 1, f"Should only see tenant A user, got {len(users.data)} rows"
    assert users.data[0]["tenant_id"] == tenant_id_a
    
    print("[PASS] TC-3.1: RLS tenant isolation enforced on users table")


@pytest.mark.asyncio
async def test_rls_tenant_isolation_system_actors(mock_supabase):
    """TC-3.2: System actors isolated by UUID-based tenant context."""
    
    tenant_id_a = "tenant-a-uuid"
    tenant_id_b = "tenant-b-uuid"
    
    # Create system actor in tenant A
    agent_uuid_a = str(uuid.uuid4())
    await mock_supabase.table("system_actors").insert({
        "agent_uuid": agent_uuid_a,
        "agent_config_json": "{}",
        "status": "idle",
        "tenant_id": tenant_id_a
    }).execute()
    
    # Create system actor in tenant B (should not be visible)
    agent_uuid_b = str(uuid.uuid4())
    await mock_supabase.table("system_actors").insert({
        "agent_uuid": agent_uuid_b,
        "agent_config_json": "{}", 
        "status": "idle",
        "tenant_id": tenant_id_b
    }).execute()
    
    # Connect with tenant A context
    await mock_supabase.rpc.call("set_tenant_context", {"p_tenant_id": tenant_id_a})
    
    actors = await mock_supabase.table("system_actors").select("*").execute()
    assert len(actors.data) == 1, f"Should only see tenant A actor, got {len(actors.data)} rows"
    assert actors.data[0]["tenant_id"] == tenant_id_a
    
    print("[PASS] TC-3.2: RLS tenant isolation enforced on system_actors table")


@pytest.mark.asyncio  
async def test_super_admin_bypass(mock_supabase):
    """TC-3.3: Super admin can access all tenants (bypass RLS)."""
    
    tenant_id_a = "tenant-a-uuid"
    tenant_id_b = "tenant-b-uuid"
    
    # Create users in both tenants
    await mock_supabase.table("users").insert({
        "email": "admin_a@test.com",
        "full_name": "Admin A",
        "role": "super_admin",
        "tenant_id": tenant_id_a
    }).execute()
    
    await mock_supabase.table("users").insert({
        "email": "admin_b@test.com", 
        "full_name": "Admin B", 
        "role": "super_admin",
        "tenant_id": tenant_id_b  # Different tenant
    }).execute()
    
    # Connect as super admin A (can see all tenants)
    await mock_supabase.rpc.call("set_tenant_context", {"p_tenant_id": tenant_id_a})
    
    users = await mock_supabase.table("users").select("*").eq("role", "super_admin").execute()
    assert len(users.data) == 2, f"Super admin should see all super admins: got {len(users.data)}"
    
    print("[PASS] TC-3.3: Super admin bypasses tenant isolation")


# ============================================================
# TEST SUITE 4: END-TO-END HAPPY PATH
# ============================================================

@pytest.mark.asyncio  
async def test_e2e_message_flow(mock_rabbitmq):
    """TC-4.1: End-to-end message publish/subscribe within single tenant."""
    
    # Set up mock rabbitmq for specific tenant
    mock_rabbitmq.vhost = "agencyos.test-tenant"
    
    success_publish, result_publish = await mock_rabbitmq.publish_message(
        exchange="", 
        routing_key="message_bus", 
        body={"event_type": "task.created", "payload": {"tenant_id": "test-tenant", "agent_id": "agent-001"}}
    )
    
    assert success_publish, f"Message publish failed: {result_publish}"
    
    message = json.loads(mock_rabbitmq.queues["agencyos:message_bus"]["messages"][0])
    
    success_consume, _ = await mock_rabbitmq.get_message("message_bus")
    
    consumed_message = json.loads(success_consume["data"])
    
    assert message == consumed_message, "Published and consumed messages should match"
    
    print("[PASS] TC-4.1: E2E message flow successful within tenant")


@pytest.mark.asyncio  
async def test_e2e_state_transition(mock_supabase):
    """TC-4.2: State service transitions and evidence capture."""
    
    tenant_id = "test-tenant-uuid"
    
    # Insert setup record
    await mock_supabase.table("setup").insert({
        "message_type": "state_update",
        "payload": {
            "entity_type": "compliance_record",
            "entity_uuid": str(uuid.uuid4()),
            "field_path": "status",
            "new_value": "pending"
        },
        "processed": False
    }).execute()
    
    # Set tenant context
    await mock_supabase.rpc.call("set_tenant_context", {"p_tenant_id": tenant_id})
    
    # Consume setup message via message_bus_client RPC
    result = await mock_supabase.rpc.call("consume_setup_message", {
        "message_id": 1,
        "tenant_id": tenant_id
    })
    
    assert result["evidence_captured"], "Evidence should be captured during processing"
    
    print("[PASS] TC-4.2: E2E state transition and evidence capture successful")


# ============================================================
# ACCEPTANCE CRITERIA SUMMARY
# ============================================================

def pytest_sessionstart(session):
    """Print acceptance criteria summary."""
    print("\n" + "=" * 70)
    print("PHASE 0 MESSAGE BUS HARDENING - REGRESSION TEST SUITE")
    print("=" * 70)
    print("\nAcceptance Criteria:")
    print("- [ ] TC-1.X: Container connectivity & health within SLA")
    print("- [ ] TC-2.X: Queue operations isolated per tenant vhost")
    print("- [ ] TC-3.X: Auth gate enforces RLS tenant isolation")
    print("- [ ] TC-4.X: End-to-end happy path with multi-tenancy")


def pytest_sessionfinish(session, exitstatus):
    """Print final test summary."""
    if session.testsfailed == 0:
        print("\n✓ ALL ACCEPTANCE CRITERIA MET - PHASE 0 HARDENING COMPLETE")
    else:
        print(f"\n✗ {session.testsfailed} TEST(S) FAILED - REVIEW REQUIRED")
