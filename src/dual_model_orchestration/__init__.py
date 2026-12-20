# ==================================================
# Dual-Model Orchestration System
# Integrates Qwen3.5-9B Orchestrator with LFM2.5-1.2B Worker
# Uses AgencyOSMessageEnvelope for all inter-model communication
# ==================================================

# Skip orchestrator import to avoid dependency issues
# Import directly when needed from individual modules

from .routing_protocol import TaskRouter, RoutingDecision
from .evidence_storage import EvidenceStorageManager
from .model_health import ModelHealthMonitor

__version__ = "0.1.0"
__all__ = [
    "TaskRouter",
    "RoutingDecision", 
    "EvidenceStorageManager",
    "ModelHealthMonitor",
]
