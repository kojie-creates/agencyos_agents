"""
Unit Tests: MQ Integration (RunnerService)
==========================================
Tests RabbitMQ client functionality, retry logic, and acknowledgment handling.
"""

import pytest
from unittest.mock import Mock, AsyncMock, patch, MagicMock
import asyncio
import sys
import os
import json
from datetime import timezone
from datetime import datetime

# Add project root to path
PROJECT_ROOT = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(PROJECT_ROOT, '..', '..', 'src'))

# Import RunnerService (will be mocked in tests)
from src.services.compliance_engine.runner_service import RunnerService


# ============================================================
# PATCH: Replace pika classes with mocks before importing RunnerService
# ============================================================
import pika

class MockConnectionParameters:
    """Mock for ConnectionParameters - accepts all kwargs without validation."""
    def __init__(self, *args, **kwargs):
        self.host = kwargs.get('host', 'localhost')
        self.port = kwargs.get('port', 5672)
        self.virtual_host = kwargs.get('virtual_host', '/')
        # Store all other params for completeness
        self.kwargs = {k: v for k, v in kwargs.items() if k not in ['host', 'port', 'virtual_host']}


class MockAioPikaConnection:
    """Mock class for AioPikaConnection - provides the interface used by RunnerService."""
    is_open = True  # Class default, will be overridden after connect()
    
    def __init__(self, parameters=None, *args, **kwargs):
        self.params = parameters or kwargs
        self._connected = False
    
    @property
    def is_open(self):
        """Property that returns True when connected."""
        return self._connected
    
    async def connect(self):
        """Mock connection method that succeeds."""
        self._connected = True
        return
    
    async def close(self):
        """Mock close method."""
        self._connected = False


# Apply patches globally
pika.ConnectionParameters = MockConnectionParameters
pika.AioPikaConnection = MockAioPikaConnection


class TestRunnerMQIntegration:
    """Test suite for MQ Integration (Task 0.1)"""
    
    def setup_method(self):
        """Set up test fixtures and reset mock connection state."""
        self.rabbit_params = {
            'host': 'localhost',
            'port': 5672,
            'vhost': '/agencyos',
            'user': 'guest',
            'password': 'guest'
        }
        self.runner = RunnerService(self.rabbit_params)
        
        # Reset the mock's connection state for each test
        if hasattr(self.runner.connection, '_connected'):
            self.runner.connection._connected = False
    
    @pytest.mark.asyncio
    async def test_connect_success(self):
        """Test successful connection to RabbitMQ with mocked pika client."""
        # With our MockAioPikaConnection, the connect() method should succeed
        result = await self.runner.connect()
        
        assert result is True
        assert self.runner.connection.is_open
    
    @pytest.mark.asyncio
    async def test_connect_failure_raises_exception(self):
        """Test connection failure raises appropriate exception."""
        # Create a mock that fails on connect
        class MockFailingConnection:
            is_open = False
            
            def __init__(self, parameters=None, *args, **kwargs):
                self.params = parameters or kwargs
                
            async def connect(self):
                raise ConnectionError("RabbitMQ not available")
            
            async def close(self):
                pass
        
        # Temporarily swap the mock
        original_conn = pika.AioPikaConnection
        pika.AioPikaConnection = MockFailingConnection
        
        try:
            with pytest.raises(Exception):
                await self.runner.connect()
        finally:
            # Restore original mock
            pika.AioPikaConnection = original_conn
    
    @pytest.mark.asyncio
    async def test_receive_message_no_messages_available(self):
        """Test queue polling when no messages available (no busy-waiting)."""
        mock_channel = AsyncMock()
        mock_channel.basic_get = AsyncMock(return_value=None)
        
        with patch('asyncio.sleep') as mock_sleep:
            await self.runner._receive_message(mock_channel)
            mock_sleep.assert_called_with(1.0)
    
    @pytest.mark.asyncio
    async def test_process_message_success_with_validators_injected(self):
        """Test successful message processing with all injectors wired."""
        # Mock validator that returns compliant result
        mock_validator = AsyncMock()
        mock_report = AsyncMock()
        mock_report.is_compliant = True
        mock_report.violations = []
        mock_validator.validate_message = AsyncMock(return_value=mock_report)
        
        # Mock evidence service
        mock_evidence = AsyncMock()
        mock_receipt = AsyncMock()
        mock_receipt.receipt_uuid = "receipt-uuid-123"
        mock_evidence.store_evidence = AsyncMock(return_value=mock_receipt)
        
        # Mock state service  
        mock_state = AsyncMock()
        mock_result = {"status": "COMPLETED", "entity_type": "ComplianceRecord"}
        mock_state.process_transition = AsyncMock(return_value=mock_result)
        
        # Mock knowledge linker - use MagicMock for sync methods called without await
        mock_knowledge = MagicMock()
        mock_knowledge.generate_markdown.return_value = "staged content"
        mock_knowledge.sync_to_obsidian.return_value = True
        mock_knowledge.notify_state_change = AsyncMock(return_value=[])
        
        self.runner.inject_validator(mock_validator)
        self.runner.inject_evidence(mock_evidence)
        self.runner.inject_state(mock_state)
        self.runner.inject_knowledge_linker(mock_knowledge)
        
        test_message = {
            "message_id": "MSG-TEST-001",
            "correlation_id": "corr-test-001",
            "from_service": "compliance_engine",
            "to_service": "state_management",
            "payload": {
                "entity_type": "ComplianceRecord",
                "entity_uuid": "uuid-123",
                "proposed_state": {"status": "REVIEWED", "score": 85.5},
            }
        }
        
        result = await self.runner._process_message(test_message)
        assert result is True
    
    @pytest.mark.asyncio  
    async def test_process_message_validation_failure(self):
        """Test message processing fails when validation rejects."""
        mock_validator = AsyncMock()
        mock_report = AsyncMock()
        mock_report.is_compliant = False
        mock_report.violations = ["Missing required field 'entity_type'"]
        mock_validator.validate_message = AsyncMock(return_value=mock_report)
        
        self.runner.inject_validator(mock_validator)
        
        test_message = {
            "message_id": "MSG-TEST-002",
            "correlation_id": "corr-test-002",
            "from_service": "compliance_engine", 
            "to_service": "state_management",
            "payload": {"entity_type": None, "proposed_state": {}}
        }
        
        result = await self.runner._process_message(test_message)
        assert result is False
    
    @pytest.mark.asyncio
    async def test_close_graceful_shutdown(self):
        """Test graceful shutdown closes connection properly."""
        await self.runner.close()
        
        assert self.runner.connection is None
    
    @pytest.mark.asyncio
    async def test_health_status_returns_correct_data(self):
        """Test health check endpoint returns correct information."""
        # First establish connection for the test
        await self.runner.connect()
        
        health = self.runner.get_health_status()
        
        assert "status" in health
        assert health["status"] == "healthy"
        assert "queue_name" in health


# Run tests with: pytest tests/unit/mq_integration/test_runner_mq.py -v
