import pytest
from unittest.mock import MagicMock
from datetime import datetime
from src.services.incident_response import IncidentContext, IncidentHandler

@pytest.fixture
def mock_notification_service():
    """Mocks the NotificationService dependency."""
    return MagicMock()

@pytest.fixture
def handler(mock_notification_service):
    """Provides an IncidentHandler instance with a mock notifier."""
    return IncidentHandler(notification_service=mock_notification_service)

def create_mock_context(severity: str, source: str, related_services: list = None, is_auto: bool = True) -> IncidentContext:
    """Helper function to create a standardized mock IncidentContext."""
    return IncidentContext(
        incident_id=f"INC-{datetime.now().strftime('%Y%m%d%H%M%S')}",
        severity=severity,
        source=source,
        description="Mock incident description.",
        related_services=related_services or ["core_api", "database"],
        is_auto_triggered=is_auto
    )

# --- Test Case 1: Critical Incident (Full Workflow) ---
def test_incident_handler_critical_workflow(handler: IncidentHandler, mock_notification_service: MagicMock):
    """Tests the full workflow for a CRITICAL incident involving the database."""
    context = create_mock_context(
        severity="CRITICAL", 
        source="MonitoringService", 
        related_services=["core_api", "database"], 
        is_auto=True
    )
    
    # Act
    result = handler.handle_incident(context)
    
    # Assert Detection
    assert result["status"] == "RESOLVED"
    
    # Assert Response (Should trigger containment)
    assert "Containment" in result["details"]["actions"][0]
    # Assert Alerting (Should send alerts for both response and resolution)
    assert mock_notification_service.send_alert.call_count == 2
    mock_notification_service.send_alert.assert_any_call("CRITICAL SYSTEM FAILURE", pytest.mark.contains("Critical database incident"))
    mock_notification_service.send_alert.assert_any_call("INCIDENT RESOLVED", pytest.mark.contains("Incident INC-"))

# --- Test Case 2: High Severity Auth Incident (Credential Rotation) ---
def test_incident_handler_high_auth_workflow(handler: IncidentHandler, mock_notification_service: MagicMock):
    """Tests a HIGH severity incident requiring credential rotation."""
    context = create_mock_context(
        severity="HIGH", 
        source="AuthService", 
        related_services=["authentication", "core_api"], 
        is_auto=True
    )
    
    # Act
    result = handler.handle_incident(context)
    
    # Assert
    assert result["status"] == "RESOLVED"
    assert "Remediation: Automated key/credential rotation triggered." in result["details"]["actions"]
    mock_notification_service.send_alert.assert_any_call("INCIDENT RESPONSE ACTION", pytest.mark.contains("High severity credential rotation triggered"))


# --- Test Case 3: Low Severity/Non-Actionable Incident ---
def test_incident_handler_low_severity(handler: IncidentHandler, mock_notification_service: MagicMock):
    """Tests a low severity incident that should pass detection but take no automated action."""
    context = create_mock_context(
        severity="MEDIUM", 
        source="UserReport", 
        related_services=["frontend_ui"], 
        is_auto=False
    )
    
    # Act
    result = handler.handle_incident(context)
    
    # Assert
    assert result["status"] == "CLEAN"
    assert "No specific automated response playbook triggered." in result["details"]["actions"]
    # Should not trigger any alerts on detection or response
    mock_notification_service.send_alert.assert_not_called()

# --- Test Case 4: Recovery Failure ---
def test_incident_handler_recovery_failure(handler: IncidentHandler, mock_notification_service: MagicMock):
    """Tests the scenario where the recovery phase fails."""
    
    # Mock the internal behavior of the handler's recovery method for this specific test
    original_recover = handler.recover
    
    # Temporarily override recover to force failure
    def mock_fail_recover(self, context: IncidentContext, response_summary: dict) -> bool:
        print("FORCING RECOVERY FAILURE FOR TEST")
        return False
    
    handler.recover = mock_fail_recover.__get__(handler, IncidentHandler)
    
    context = create_mock_context(
        severity="CRITICAL", 
        source="MonitoringService", 
        related_services=["core_api"], 
        is_auto=True
    )

    # Act
    result = handler.handle_incident(context)
    
    # Assert
    assert result["status"] == "ACTIVE"
    mock_notification_service.send_alert.assert_any_call("INCIDENT RESPONSE ACTION", pytest.mark.contains("Containment initiated"))
    mock_notification_service.send_alert.assert_any_call("INCIDENT RESOLVED", pytest.mark.contains("Incident")) # Still called, but status is ACTIVE
    
    # Cleanup the mock
    handler.recover = original_recover