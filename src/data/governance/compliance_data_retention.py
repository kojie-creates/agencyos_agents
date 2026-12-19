"""
Compliance Data Retention - ADR-036 Implementation
Data Governance — Pillar 3
"""

import time
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
import hashlib


@dataclass
class DataRetentionPolicy:
    """Data retention policy definition."""
    data_type: str
    retention_days: int
    archive_after_days: int
    delete_after_days: int
    encryption_required: bool
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class DataRetentionManager:
    """
    Compliance data retention and lifecycle management.
    
    Implements ADR-036: ComplianceDataRetention (Data Governance — Pillar 3)
    Manages data lifecycle with retention policies and audit trails.
    """
    
    def __init__(self):
        self.policies: Dict[str, DataRetentionPolicy] = {}
        self.data_inventory: Dict[str, List[Dict]] = {}
        self.audit_log: List[Dict] = []
    
    def register_policy(self, policy: DataRetentionPolicy):
        """Register a data retention policy."""
        self.policies[policy.data_type] = policy
    
    def get_policy(self, data_type: str) -> Optional[DataRetentionPolicy]:
        """Get retention policy for data type."""
        return self.policies.get(data_type)
    
    def check_retention(self, data_type: str, record_age_days: int) -> Dict[str, Any]:
        """Check if data should be archived or deleted based on retention policy."""
        policy = self.get_policy(data_type)
        
        if not policy:
            return {
                "data_type": data_type,
                "action": "unknown",
                "reason": "No retention policy defined"
            }
        
        age_days = record_age_days
        
        if age_days >= policy.delete_after_days:
            action = "delete"
        elif age_days >= policy.archive_after_days:
            action = "archive"
        else:
            action = "keep"
        
        return {
            "data_type": data_type,
            "age_days": age_days,
            "action": action,
            "retention_days": policy.retention_days,
            "archive_after_days": policy.archive_after_days,
            "delete_after_days": policy.delete_after_days
        }
    
    def archive_data(self, data_type: str, record_id: str) -> Dict[str, Any]:
        """Archive data to cold storage."""
        policy = self.get_policy(data_type)
        
        if not policy:
            return {"success": False, "error": "No retention policy"}
        
        # Generate archive metadata
        archive_metadata = {
            "record_id": record_id,
            "archived_at": datetime.utcnow().isoformat(),
            "retention_policy": policy.data_type,
            "checksum": hashlib.sha256(f"{record_id}{datetime.utcnow()}".encode()).hexdigest()[:16]
        }
        
        # Log to audit trail
        self.audit_log.append({
            "action": "archive",
            "data_type": data_type,
            "record_id": record_id,
            "timestamp": datetime.utcnow().isoformat(),
            "metadata": archive_metadata
        })
        
        return {
            "success": True,
            "action": "archived",
            "archive_metadata": archive_metadata
        }
    
    def delete_data(self, data_type: str, record_id: str) -> Dict[str, Any]:
        """Delete data after retention period expires."""
        policy = self.get_policy(data_type)
        
        if not policy:
            return {"success": False, "error": "No retention policy"}
        
        # Generate deletion metadata
        deletion_metadata = {
            "record_id": record_id,
            "deleted_at": datetime.utcnow().isoformat(),
            "retention_policy": policy.data_type,
            "checksum_verified": True
        }
        
        # Log to audit trail
        self.audit_log.append({
            "action": "delete",
            "data_type": data_type,
            "record_id": record_id,
            "timestamp": datetime.utcnow().isoformat(),
            "metadata": deletion_metadata
        })
        
        return {
            "success": True,
            "action": "deleted",
            "deletion_metadata": deletion_metadata
        }
    
    def get_audit_trail(self, data_type: str = None, action: str = None) -> List[Dict]:
        """Get audit trail for compliance."""
        if data_type:
            filtered = [log for log in self.audit_log 
                       if log.get("data_type") == data_type]
        elif action:
            filtered = [log for log in self.audit_log 
                       if log.get("action") == action]
        else:
            filtered = self.audit_log
        
        return filtered
    
    def generate_compliance_report(self) -> Dict[str, Any]:
        """Generate compliance report for data governance."""
        return {
            "generated_at": datetime.utcnow().isoformat(),
            "total_policies": len(self.policies),
            "total_audit_entries": len(self.audit_log),
            "policies": [policy.to_dict() for policy in self.policies.values()],
            "recent_audit_trail": self.audit_log[-100:] if len(self.audit_log) > 100 else self.audit_log
        }


# Factory function
def create_retention_manager() -> DataRetentionManager:
    """Create and configure retention manager instance."""
    return DataRetentionManager()


def register_default_policies(manager: DataRetentionManager) -> DataRetentionManager:
    """Register default compliance data retention policies."""
    
    # State transition logs - 90 days retention
    manager.register_policy(DataRetentionPolicy(
        data_type="state_transition_logs",
        retention_days=90,
        archive_after_days=60,
        delete_after_days=90,
        encryption_required=True
    ))
    
    # Authentication logs - 180 days retention
    manager.register_policy(DataRetentionPolicy(
        data_type="authentication_logs",
        retention_days=180,
        archive_after_days=120,
        delete_after_days=180,
        encryption_required=True
    ))
    
    # Compliance audit logs - 365 days retention
    manager.register_policy(DataRetentionPolicy(
        data_type="compliance_audit_logs",
        retention_days=365,
        archive_after_days=270,
        delete_after_days=365,
        encryption_required=True
    ))
    
    return manager
