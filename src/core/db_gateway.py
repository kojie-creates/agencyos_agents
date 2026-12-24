from dataclasses import dataclass
import asyncio
import os
import uuid
from typing import List, Dict, Any, Optional, Protocol, runtime_checkable
from datetime import datetime

# ==================================================
# Abstract Interface for Database Gateway
# ==================================================

@runtime_checkable
class TransactionGateway(Protocol):
    """Abstract interface defining database operations."""

    @property
    def message_uuid(self) -> uuid.UUID: ...

    async def fetch_rules(
        self, source_service: str
    ) -> List[Dict]: ...  # Must be implemented in concrete classes


# ==================================================
# Abstract Base Class
# ==================================================

@runtime_checkable
class DatabaseGateway(TransactionGateway, Protocol):
    """Abstract base class for all database gateways.
    
    Defines the primary interface for all database interactions.
    All services MUST use this gateway to interact with data.
    """

    async def fetch_rules(
        self, source_service: str
    ) -> List[Dict]: ...


# ==================================================
# Mock Implementation (For Testing)
# ==================================================

class MockDBGateway(DatabaseGateway):
    """Mock database gateway for testing and development."""

    async def fetch_rules(self, service_name: str) -> List[Dict[str, Any]]:
        """Return empty list of rules for mock implementation."""
        return []

    async def resource_exists(self, resource_id: str) -> bool:
        """Mock implementation - always returns True."""
        return True

    async def log_violation(
        self, rule_id: str, message_uuid: uuid.UUID, field_name: str, value: Any, reason: str
    ):
        """Mock implementation - logs violations but doesn't persist."""
        pass

    async def execute(self, sql, *args):
        """Mock implementation - does nothing."""
        pass

    async def insert(self, table: str, data: Dict):
        """Mock implementation - does nothing."""
        pass


# ==================================================
# Production Implementation (Supabase)
# ==================================================

class SupabaseDatabaseGateway(DatabaseGateway):
    """
    Concrete implementation of DatabaseGateway using the live Supabase connection.
    This handles all real I/O and MUST be used in production environments.
    Uses environment variables from .env file for configuration.

    NOTE: supabase-py's default client is synchronous. Its .execute() returns a
    response object and must NOT be awaited. Calls are pushed to a worker thread
    with asyncio.to_thread so the event loop is not blocked.
    """

    def __init__(self):
        """Initialize Supabase client using environment variables."""
        try:
            self.url = os.getenv("SUPABASE_URL")
            self.key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
            
            if not self.url or not self.key:
                raise EnvironmentError(
                    "Environment error: SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set."
                )

            from supabase import create_client
            self.client = create_client(self.url, self.key)

        except ImportError:
            print("Supabase client not available. Using mock gateway.")
            self.client = None
            raise

    @property
    def message_uuid(self) -> uuid.UUID:
        """Current message UUID for tracking transactions."""
        return getattr(self, '_current_message_id', uuid.uuid4())

    @message_uuid.setter
    def message_uuid(self, value: uuid.UUID):
        """Set current message UUID for the transaction."""
        self._current_message_id = value

    async def fetch_rules(
        self, source_service: str
    ) -> List[Dict[str, Any]]:
        """Fetch governance rules from database for a given service.
        
        Args:
            source_service: The service name (e.g., 'StateService')
            
        Returns:
            List of rule dictionaries matching the service
        """
        try:
            # Query csmm_rules table where category matches source service
            query = self.client.table("csmm_rules").select("*")
            
            if source_service in ["StateService", "EvidenceStore"]:
                results = await asyncio.to_thread(
                    query.eq("category", source_service).execute
                )
                return [dict(row) for row in results.data]
            else:
                return []
        except Exception as e:
            print(f"Error fetching rules from Supabase: {e}")
            return []

    async def resource_exists(self, resource_id: str) -> bool:
        """Check if a resource exists by ID.
        
        Args:
            resource_id: The resource identifier to check
            
        Returns:
            True if resource exists, False otherwise
        """
        try:
            # Check in governance_event_items table (ADR-002)
            query = self.client.table("governance_event_items").select("id").eq(
                "item_id", resource_id
            )
            result = await asyncio.to_thread(query.execute)
            return len(result.data) > 0
        except Exception as e:
            print(f"Error checking resource existence: {e}")
            return False

    async def log_violation(
        self, rule_id: str, message_uuid: uuid.UUID, field_name: str, value: Any, reason: str
    ):
        """Log a compliance violation to the database.
        
        Args:
            rule_id: The rule ID that was violated
            message_uuid: The UUID of the message being validated
            field_name: The field name where violation occurred
            value: The actual value that caused violation
            reason: The reason for violation
        """
        try:
            # Log to governance_rules_violations table (ADR-003)
            query = self.client.table("governance_rules_violations").insert({
                "rule_id": rule_id,
                "message_uuid": str(message_uuid),
                "field_name": str(field_name),
                "actual_value": str(value),
                "reason": reason,
            })
            await asyncio.to_thread(query.execute)
        except Exception as e:
            print(f"Error logging violation: {e}")

    async def close(self):
        """Cleanup when gateway is destroyed."""
        client = getattr(self, 'client', None)
        close = getattr(client, 'close', None)
        if callable(close):
            close()
