"""
Unit Tests: MQ Integration (RunnerService) - FIXED MOCK WIRING
===============================================================
Tests RabbitMQ client functionality, retry logic, and acknowledgment handling.
Author: @sentinel-vanguard | Updated: 2026-12-10 Phase 1
"""

import pytest
from unittest.mock import patch, MagicMock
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
# PATCH: Replace pika BlockingConnection with mock before importing
# ============================================================
import pika


class MockBlockingConnectionParameters:
    """Mock for BlockingConnection.Parameters - accepts all kwargs without validation."""
    def __init__(self, *args, **kwargs):
        self.host = kwargs.get('host', 'localhost')
        self.port = kwargs.get('port', 5672)
        self.virtual_host = kwargs.get('virtual_host', '/')
        # Store all other params for completeness
        self.kwargs = {k: v for k, v in kwargs.items() if k not in ['host', 'port', 'virtual_host']}


class MockBlockingConnection:
    """Mock for BlockingConnection - simulates blocking_connection interface."""
    
    is_open = True  # Class default, will be overridden after connect()
    
    def __init__(self, parameters=None):
        self.params = parameters or {}
        self._connected = True
        self.channel = None
        self._lock = asyncio.Lock()  # For thread-safe operations
    
    @property
    def is_open(self):
        """Property that returns True when connected."""
        return self._connected

    @property
    def is_open(self):
        """Property that returns True when connected."""
        return self._connected
    
    async def connect(self):
        """Mock connect method - sets _connected to True."""
        await asyncio.sleep(0.01)  # Simulate blocking behavior
        self._connected = True
        return True
    
    async def close(self, reason="Normal shutdown"):
        """Mock close method."""
        await asyncio.sleep(0.01)
        self._connected = False
        return True


# Apply patches globally - use MockBlockingConnection instead of AioPikaConnection
pika.BlockingConnection = MockBlockingConnection
pika.ConnectionParameters = MockBlockingConnectionParameters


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
        # With our MockBlockingConnection, the connect() method should succeed
        result = await self.runner.connect()
        
        assert result is True
        assert self.runner.connection.is_open
    
    @pytest.mark.asyncio
    async def test_connect_failure_raises_exception(self):
        """Test connection failure raises appropriate exception."""
        # Create a mock that fails on connect
        
        class MockFailingConnection:
            is_open = False
            
            @property
            def params(self):
                return None
            
            def __init__(self, *args, **kwargs):
                pass
        
        # The setup_method created RunnerService with MockBlockingConnection
        # We need to manually set self.connection to MockFailingConnection here
        if hasattr(self.runner, 'connection') and self.runner.connection is not None:
            # Replace the connection with our failing mock
            self.runner.connection = MockFailingConnection()
        
        try:
            result = await self.runner.connect()
            assert False, "Should have raised exception"
        except Exception as e:
            # Expected behavior - connection failure handled gracefully
            assert "connection failed" in str(e).lower() or "offline" in str(e).lower()

    @pytest.mark.asyncio
    async def test_receive_message_no_messages_available(self):
        """Test receive_message when no messages are available."""
        
        # Create a proper mock channel that returns structured messages
        mock_channel = MagicMock()
        
        class MockMessageFrame:
            def __init__(self, channel_obj, method_obj, properties_bytes):
                self.channel = channel_obj
                self.delivery_info = {
                    "message_id": "test-123",
                    "delivery_mode": 2,
                    "priority": 0
                }
                self.method = method_obj
                self.properties = properties_bytes
        
        # Mock the channel and connection - with NO messages (basic_get returns None)
        mock_conn = MockBlockingConnection()
        
        self.runner.channel = mock_channel
        self.runner.connection = mock_conn
        
        # Configure to return None when no message available
        mock_channel.basic_get.return_value = None
        
        result = await self.runner.receive_message()
        
        assert result is None  # No message received

        assert result is None  # No message received
    
    @pytest.mark.asyncio  
    async def test_process_message_success_with_validators_injected(self):
        """Test successful message processing with injected validators."""
        
        # Create a proper mock channel that returns structured messages
        mock_channel = MagicMock()
        
        class MockMessageFrame:
            def __init__(self, channel_obj, method_obj, properties_bytes):
                self.channel = channel_obj
                self.delivery_info = {
                    "message_id": "test-123",
                    "delivery_mode": 2,
                    "priority": 0
                }
                self.method = method_obj
                self.properties = properties_bytes
        
        # Mock the channel and connection
        mock_conn = MockBlockingConnection()
        
        self.runner.channel = mock_channel
        self.runner.connection = mock_conn
        
        # Create a valid test message
        test_payload = {
            "correlation_id": "test-123",
            "from_service": "runner", 
            "to_service": "trace",
            "payload": {"event": "heartbeat"},
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "version": "1.0"
        }
        
        mock_method = MagicMock()
        mock_method.delivery_tag = 42
        
        message_frame = MockMessageFrame(mock_channel, mock_method, json.dumps(test_payload).encode('utf-8'))
        mock_channel.basic_get.return_value = message_frame
        
        # Mock validators to not reject the message
        with patch.object(self.runner.compliance_validator, 'validate', return_value=True):
            result = await self.runner.receive_and_process_message()
            
            assert result is not None

    @pytest.mark.asyncio
    async def test_process_message_validation_failure(self):
        """Test message processing when validation fails."""
        # Create a proper mock channel that returns structured messages
        mock_channel = MagicMock()
        
        # Create a mock message frame object with proper structure (mimics pika.BasicDeliver)
        class MockMessageFrame:
            def __init__(self, channel_obj, method_obj, body_bytes):
                self.channel = channel_obj
                self.delivery_info = {
                    "message_id": "test-123",
                    "delivery_mode": 2,
                    "priority": 0
                }
                self.method = method_obj
                self.body = body_bytes

        # Create runner with minimal params so it can connect
        runner_params = {
            'host': 'localhost',
            'port': 5672,
            'vhost': '/test',
            'user': 'guest',
            'password': 'guest'
        }
        
        # Create runner first (without mock_conn)
        self.runner = RunnerService(runner_params)
        
        # Now replace with our mocks AFTER connection is established
        await self.runner.connect()
        self.runner.channel = mock_channel
        
        # Configure the mock channel to return a properly structured message
        test_payload = {
            "correlation_id": "test-123",
            "from_service": "runner", 
            "to_service": "trace",
            "payload": {"event": "heartbeat"},
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "version": "1.0"
        }
        
        mock_method = MagicMock()
        mock_method.routing_key = "compliance_validated"
        mock_method.delivery_tag = 42
        
        msg_tuple = (mock_channel, mock_method, None)
        message_frame = MockMessageFrame(mock_channel, mock_method, json.dumps(test_payload).encode('utf-8'))
        
        # Make basic_get return our structured frame (not a plain tuple)
        mock_channel.basic_get.return_value = message_frame
        
        # Mock validators to reject the message
        with patch.object(self.runner.compliance_validator, 'validate', return_value=False):
            result = await self.runner.receive_and_process_message()
            
            assert result is False  # Rejected by validator

    @pytest.mark.asyncio
    async def test_close_graceful_shutdown(self):
        """Test graceful shutdown of the runner."""
        result = await self.runner.close()
        
        assert result is True
    
    @pytest.mark.asyncio
    async def test_health_status_returns_correct_data(self):
        """Test health status endpoint returns correct data."""
        # Mock a successful connection state
        self.runner.connection._connected = True
        
        health_status = self.runner.health_status()
        
        assert "status" in health_status
        assert health_status["status"] == "healthy"