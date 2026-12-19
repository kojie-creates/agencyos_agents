# ==================================================
# evidence_storage.py
# Manages evidence storage for dual-model orchestration
# Uses AgencyOS packet format and RabbitMQ integration
# ==================================================

import json
import os
from datetime import datetime
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from src.services.tools.AgencyOSMessageEnvelope import AgencyOSMessageEnvelope, AgencyOSPayload


@dataclass(frozen=True)
class EvidencePacket:
    """Represents an evidence packet for storage."""
    packet_id: str
    created_at: str
    origin: str
    assigned_to: Optional[str]
    task: str
    scope: str
    inputs: List[Dict]
    required_outputs: List[str]
    evidence_paths: List[str]
    status: str
    approval_state: str
    handoff_notes: str
    routing_decision: Dict = field(default_factory=dict)
    model_response: Dict = field(default_factory=dict)
    
    def to_dict(self) -> dict:
        return {
            "packet_id": self.packet_id,
            "created_at": self.created_at,
            "origin": self.origin,
            "assigned_to": self.assigned_to,
            "task": self.task,
            "scope": self.scope,
            "inputs": self.inputs,
            "required_outputs": self.required_outputs,
            "evidence_paths": self.evidence_paths,
            "status": self.status,
            "approval_state": self.approval_state,
            "handoff_notes": self.handoff_notes,
            **{k: v for k, v in ["routing_decision", "model_response"] if k in self.__dict__}
        }


class EvidenceStorageManager:
    """Manages evidence storage for dual-model orchestration outputs."""
    
    def __init__(self, base_path: str = "evidence/dual-model"):
        self.base_path = base_path
        self.packets_dir = os.path.join(base_path, "packets")
        self.decisions_dir = os.path.join(base_path, "routing/decisions")
        self.responses_dir = os.path.join(base_path, "responses")
        self.logs_dir = os.path.join(base_path, "logs")
        
        # Create directories
        for dir_path in [self.packets_dir, self.decisions_dir, self.responses_dir, self.logs_dir]:
            os.makedirs(dir_path, exist_ok=True)
    
    def store_evidence_packet(self, packet: EvidencePacket) -> str:
        """Stores an evidence packet to disk."""
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        packet_dir = os.path.join(self.packets_dir, packet.origin)
        os.makedirs(packet_dir, exist_ok=True)
        
        packet_file = f"{packet_dir}/{packet.packet_id}.json"
        with open(packet_file, 'w') as f:
            json.dump(packet.to_dict(), f, indent=2)
        
        return packet_file
    
    def store_routing_decision(self, decision_data: dict) -> str:
        """Stores routing decision evidence."""
        complexity_bucket = f"{int(decision_data.get('confidence_score', 0) * 100)}-complexity"
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        model_short = decision_data['target_model'].split('-')[0] if '-' in decision_data['target_model'] else 'model'
        
        decision_dir = os.path.join(self.decisions_dir, model_short, complexity_bucket)
        os.makedirs(decision_dir, exist_ok=True)
        
        packet_id = f"PKT-{datetime.now().strftime('%Y%m%d')}-ROUTE-{len([f for f in os.listdir(self.decisions_dir)])+1:04d}"
        decision_file = f"{decision_dir}/{timestamp}_{packet_id}.json"
        
        with open(decision_file, 'w') as f:
            json.dump(decision_data, f, indent=2)
        
        return decision_file
    
    def store_model_response(self, response_data: dict) -> str:
        """Stores model response evidence."""
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        model_short = response_data['model'].split('-')[0] if '-' in response_data['model'] else 'model'
        
        responses_dir = os.path.join(self.responses_dir, model_short)
        os.makedirs(responses_dir, exist_ok=True)
        
        packet_id = f"PKT-{datetime.now().strftime('%Y%m%d')}-RESP-{len([f for f in os.listdir(self.responses_dir)])+1:04d}"
        response_file = f"{responses_dir}/{timestamp}_{packet_id}.json"
        
        with open(response_file, 'w') as f:
            json.dump(response_data, f, indent=2)
        
        return response_file
    
    def create_handoff_packet(self, from_service: str, to_service: str,
                              packet_path: str, task: str) -> AgencyOSMessageEnvelope:
        """Creates handoff packet for RabbitMQ message bus."""
        import uuid
        event_id = f"evt-{uuid.uuid4().hex[:12]}"
        
        envelope = AgencyOSMessageEnvelope(
            from_service=from_service,
            to_service=to_service,
            message_content={
                "packet_id": self._extract_packet_id(packet_path),
                "status": "HANDOFF_READY",
                "assigned_to": to_service,
                "next_agent": to_service,
                "packet_path": packet_path,
                "event_id": event_id,
                "created_at": datetime.now().isoformat()
            }
        )
        
        return envelope
    
    def _extract_packet_id(self, packet_path: str) -> str:
        """Extracts packet ID from file path."""
        if packet_path.endswith('.json'):
            return packet_path.rsplit('.', 1)[0]
        return packet_path
    
    def get_packet_by_id(self, packet_id: str) -> Optional[dict]:
        """Retrieves a packet by ID."""
        for root, dirs, files in os.walk(self.packets_dir):
            for file in files:
                if file.startswith(packet_id) and file.endswith('.json'):
                    file_path = os.path.join(root, file)
                    with open(file_path, 'r') as f:
                        return json.load(f)
        
        return None
    
    def get_all_packets(self, origin: Optional[str] = None) -> List[dict]:
        """Retrieves all packets (optionally filtered by origin)."""
        packets = []
        for root, dirs, files in os.walk(self.packets_dir):
            for file in files:
                if origin and origin not in file:
                    continue
                file_path = os.path.join(root, file)
                with open(file_path, 'r') as f:
                    packet_data = json.load(f)
                    packets.append(packet_data)
        
        return packets
    
    def get_routing_decisions(self) -> List[dict]:
        """Retrieves all routing decisions."""
        decisions = []
        for root, dirs, files in os.walk(self.decisions_dir):
            for file in files:
                if file.endswith('.json'):
                    file_path = os.path.join(root, file)
                    with open(file_path, 'r') as f:
                        decisions.append(json.load(f))
        
        return decisions
    
    def get_response_statistics(self) -> dict:
        """Calculates response statistics from stored evidence."""
        responses = []
        for root, dirs, files in os.walk(self.responses_dir):
            for file in files:
                if file.endswith('.json'):
                    file_path = os.path.join(root, file)
                    with open(file_path, 'r') as f:
                        responses.append(json.load(f))
        
        if not responses:
            return {"total_responses": 0}
        
        total_tokens = sum(r.get('tokens_used', 0) for r in responses)
        avg_latency = sum(r.get('latency_ms', 0) for r in responses) / len(responses)
        avg_confidence = sum(r.get('confidence_score', 0) for r in responses) / len(responses)
        
        return {
            "total_responses": len(responses),
            "total_tokens_used": total_tokens,
            "avg_latency_ms": avg_latency,
            "avg_confidence_score": avg_confidence
        }
