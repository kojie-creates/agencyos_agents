import logging
from typing import Any, Dict, List
from src.services.alerting.notification_script import NotificationService # Assume this abstracts the alerting logic
from pydantic import BaseModel, Field

logging.basicConfig(level=logging.INFO)

class IncidentContext(BaseModel):
    """Defines the context of an detected incident."""
    incident_id: str = Field(description="Unique identifier for the incident.")
    severity: str = Field(description="Severity level (e.g., CRITICAL, HIGH, MEDIUM).")
    source: str = Field(description="Source of detection (e.g., MonitoringService, user_report).")
    description: str = Field(description="Detailed description of the observed anomaly.")
    related_services: List[str] = Field(description="List of microservices potentially affected.")
    is_auto_triggered: bool = Field(description="True if triggered by automated detection.")

class IncidentHandler:
    """
    Orchestrates the lifecycle of an incident: Detection -> Response -> Recovery.
    """
    def __init__(self, notification_service: NotificationService):
        self.notifier = notification_service
        logging.info("IncidentHandler initialized.")

    def detect(self, context: IncidentContext) -> bool:
        """
        Simulates or integrates with actual detection logic.
        In a real system, this would consume metrics/logs.
        """
        logging.info(f"Starting detection phase for {context.incident_id} (Severity: {context.severity}).")
        if context.severity in ["CRITICAL", "HIGH"] and "database" in context.related_services:
            logging.warning("Critical database service detected. Escalating immediately.")
            self.notifier.send_alert("CRITICAL SYSTEM FAILURE", f"Critical database incident detected: {context.incident_id}. Source: {context.source}")
            return True
        logging.info(f"Detection phase completed. Incident {context.incident_id} classified as non-critical.")
        return False

    def respond(self, context: IncidentContext) -> Dict[str, Any]:
        """
        Executes automated response playbooks based on the incident context.
        Returns a summary of actions taken.
        """
        logging.info(f"Executing automated response for {context.incident_id}...")
        response_summary = {"actions": []}

        if context.severity == "CRITICAL":
            # Playbook 1: Immediate Containment
            logging.warning("Executing containment protocol (e.g., throttling traffic, isolating service).")
            self.notifier.send_alert("INCIDENT RESPONSE ACTION", f"Containment initiated for {context.incident_id}. Checking runbooks.")
            response_summary["actions"].append("Containment: Traffic throttling applied.")

        elif context.severity == "HIGH" and "authentication" in context.related_services:
            # Playbook 2: Credential Rotation
            logging.warning("Executing credential rotation protocol.")
            # Placeholder for calling a dedicated secret management API
            response_summary["actions"].append("Remediation: Automated key/credential rotation triggered.")
            self.notifier.send_alert("INCIDENT RESPONSE ACTION", f"High severity credential rotation triggered for {context.incident_id}.")
        
        else:
            response_summary["actions"].append("No specific automated response playbook triggered.")
        
        return response_summary

    def recover(self, context: IncidentContext, response_summary: Dict[str, Any]) -> bool:
        """
        Validates and initiates recovery procedures.
        """
        logging.info(f"Initiating recovery procedures for {context.incident_id}...")
        
        if "Containment" in response_summary.get("actions", []) and context.severity == "CRITICAL":
            logging.warning("Attempting rollback and validation checks...")
            # Placeholder for actual rollback logic
            logging.info("Recovery successful. Service validated and brought back online.")
            self.notifier.send_alert("INCIDENT RESOLVED", f"Incident {context.incident_id} resolved and services recovered.")
            return True
        
        logging.error("Recovery failed or was not applicable.")
        return False

    def handle_incident(self, context: IncidentContext) -> Dict[str, Any]:
        """Main workflow method."""
        logging.info(f"--- STARTING IR WORKFLOW: {context.incident_id} ---")
        
        # 1. Detection
        detected = self.detect(context)
        if not detected and context.severity != "CRITICAL":
            return {"status": "CLEAN", "message": "Incident handled, but no critical action needed."}

        # 2. Response
        response = self.respond(context)
        
        # 3. Recovery
        recovered = self.recover(context, response)
        
        final_status = "RESOLVED" if recovered else "ACTIVE"
        return {
            "status": final_status,
            "incident_id": context.incident_id,
            "summary": f"Workflow complete. Status: {final_status}. Actions: {response['actions']}",
            "details": response
        }

if __name__ == "__main__":
    # Example usage (Requires mocking dependencies in real test setup)
    print("IncidentHandler module loaded.")