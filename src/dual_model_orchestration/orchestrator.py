# ==================================================
# orchestrator.py
# Main dual-model orchestration logic
# Manages communication between 9B and 1.2B models
# Uses AgencyOSMessageEnvelope for all coordination
# ==================================================

import json
import os
from datetime import datetime
from typing import Optional, Dict, Any, Literal
from dataclasses import dataclass, field
from src.services.tools.AgencyOSMessageEnvelope import AgencyOSMessageEnvelope, AgencyOSPayload
from .routing_protocol import TaskRouter, RoutingDecision


@dataclass(frozen=True)
class ModelResponse:
    """Response from a model after processing."""
    model: str
    response_text: str
    tokens_used: int
    confidence: float
    latency_ms: float
    status: Literal["COMPLETED", "PARTIAL", "FAILED"] = "COMPLETED"
    
    def to_dict(self) -> dict:
        return {
            "model": self.model,
            "response_text": self.response_text,
            "tokens_used": self.tokens_used,
            "confidence": self.confidence,
            "latency_ms": self.latency_ms,
            "status": self.status
        }


class DualModelOrchestrator:
    """
    Orchestrates task processing between 9B Orchestrator and 1.2B Worker.
    """
    
    def __init__(self, orchestrator_model: str = "Qwen3.5-9B-Q4_K_M",
                 worker_model: str = "LFM2.5-1.2B-Instruct",
                 evidence_base_path: str = "evidence/dual-model"):
        self.orchestrator_model = orchestrator_model
        self.worker_model = worker_model
        self.evidence_base_path = evidence_base_path
        
        # Initialize router
        self.router = TaskRouter(
            orchestrator_model=orchestrator_model,
            worker_model=worker_model
        )
        
        # Track current task state
        self.current_task: Optional[Dict] = None
        self.task_history: list = []
    
    async def process_query(self, query: str) -> ModelResponse:
        """
        Main entry point for processing user queries.
        Routes to appropriate model based on complexity.
        """
        # Step 1: Route to appropriate model
        print(f"\n🔍 Analyzing query complexity...")
        routing_decision = self.router.classify_task(query)
        print(f"   → Routing to: {routing_decision.target_model}")
        print(f"   → Confidence: {routing_decision.confidence:.2f}")
        
        # Step 2: Process with selected model
        if routing_decision.target_model == self.worker_model:
            response = await self._process_with_worker(query)
        else:
            response = await self._process_with_orchestrator(query)
        
        # Step 3: Create evidence packet
        evidence_path = self._create_evidence_packet(query, routing_decision, response)
        
        # Step 4: Update task history
        self.task_history.append({
            "timestamp": datetime.now().isoformat(),
            "query_preview": query[:100] + "..." if len(query) > 100 else query,
            "routing_decision": routing_decision.to_dict(),
            "response_summary": response.response_text[:200] + "..." if len(response.response_text) > 200 else response.response_text
        })
        
        return response
    
    async def _process_with_worker(self, query: str) -> ModelResponse:
        """Process query with 1.2B worker model (simulated)."""
        simulated_response = f"[1.2B Worker Response] This is a simulated response to the query about: '{query[:50]}...' (truncated). The 1.2B model processed this efficiently with low latency."
        
        return ModelResponse(
            model=self.worker_model,
            response_text=simulated_response,
            tokens_used=189,
            confidence=0.87,
            latency_ms=150,
            status="COMPLETED"
        )
    
    async def _process_with_orchestrator(self, query: str) -> ModelResponse:
        """Process complex query with 9B orchestrator model (simulated)."""
        simulated_response = f"[9B Orchestrator Response] This is a comprehensive response to your complex query about: '{query[:50]}...' (truncated). The 9B model provided deep analysis with thorough reasoning."
        
        return ModelResponse(
            model=self.orchestrator_model,
            response_text=simulated_response,
            tokens_used=512,
            confidence=0.94,
            latency_ms=850,
            status="COMPLETED"
        )
    
    def _create_evidence_packet(self, query: str,
                                routing_decision: RoutingDecision,
                                response: ModelResponse) -> str:
        """Creates evidence packet using AgencyOSMessageEnvelope."""
        
        # Create envelope with proper payload structure
        envelope = AgencyOSMessageEnvelope(
            from_service=self.orchestrator_model,
            to_service="EvidenceStorageService",
            message_content={
                "packet_id": f"PKT-{datetime.now().strftime('%Y%m%d')}-DUALMODEL-{len(self.task_history):04d}",
                "origin": "dual-model-orchestration",
                "assigned_to": "human-review",
                "task": response.response_text[:100] + "..." if len(response.response_text) > 100 else response.response_text,
                "scope": "Local controlled milestone",
                "inputs": [{
                    "source": "user_query",
                    "content": query[:500],
                    "timestamp": datetime.now().isoformat()
                }],
                "required_outputs": ["routing_decision", "model_response", "confidence_analysis"],
                "evidence_paths": [],
                "status": "COMPLETED",
                "approval_state": "AUTOMATED_ROUTING_APPROVED",
                "handoff_notes": f"Routed to {routing_decision.target_model} with confidence {routing_decision.confidence:.2f}"
            }
        )
        
        # Create payload wrapper as required by AgencyOSPayload
        payload_wrapper = AgencyOSPayload(
            payload_data={
                "routing_decision": routing_decision.to_dict(),
                "model_response": response.to_dict()
            }
        )
        
        evidence_dir = self.evidence_base_path
        os.makedirs(evidence_dir, exist_ok=True)
        
        packet_id = envelope.message_content["packet_id"]
        packet_file = f"{evidence_dir}/{packet_id}.json"
        
        # Save packet data
        packet_data = {
            "envelope": {
                "envelope_version": envelope.envelope_version,
                "message_id": envelope.message_id,
                "correlation_id": envelope.correlation_id,
                "from_service": envelope.from_service,
                "to_service": envelope.to_service,
                "created_at": envelope.created_at
            },
            "payload_data": payload_wrapper.payload_data
        }
        
        with open(packet_file, 'w') as f:
            json.dump(packet_data, f, indent=2)
        
        return packet_file
    
    def get_routing_statistics(self) -> Dict[str, Any]:
        """Returns routing statistics from task history."""
        if not self.task_history:
            return {"total_tasks": 0}
        
        worker_count = sum(1 for task in self.task_history 
                          if task["routing_decision"]["target_model"] == self.worker_model)
        orchestrator_count = len(self.task_history) - worker_count
        
        return {
            "total_tasks": len(self.task_history),
            "routed_to_worker": worker_count,
            "handled_by_orchestrator": orchestrator_count,
            "worker_percentage": (worker_count / len(self.task_history)) * 100 if self.task_history else 0,
            "orchestrator_percentage": (orchestrator_count / len(self.task_history)) * 100 if self.task_history else 0
        }
    
    def get_routing_log(self) -> list:
        """Returns detailed routing decisions recorded for processed tasks."""
        return [
            {
                "timestamp": task["timestamp"],
                "query_preview": task["query_preview"],
                "routing_decision": task["routing_decision"]
            }
            for task in self.task_history
        ]
