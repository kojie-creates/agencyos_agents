"""
Tests for Compliance Data Retention - ADR-036
"""

import pytest
from src.data.governance.compliance_data_retention import (
    DataRetentionManager, 
    DataRetentionPolicy,
    create_retention_manager,
    register_default_policies
)


class TestDataRetentionManager:
    """Test DataRetentionManager functionality."""
    
    def setup_method(self):
        self.manager = create_retention_manager()
    
    def test_register_policy(self):
        """Test policy registration."""
        policy = DataRetentionPolicy(
            data_type="test_data",
            retention_days=30,
            archive_after_days=20,
            delete_after_days=30,
            encryption_required=True
        )
        
        self.manager.register_policy(policy)
        assert "test_data" in self.manager.policies
    
    def test_check_retention_keep(self):
        """Test retention check for recent data."""
        policy = DataRetentionPolicy(
            data_type="test_data",
            retention_days=30,
            archive_after_days=20,
            delete_after_days=30,
            encryption_required=True
        )
        self.manager.register_policy(policy)
        
        result = self.manager.check_retention("test_data", record_age_days=10)
        
        assert result["action"] == "keep"
        assert result["retention_days"] == 30
    
    def test_check_retention_archive(self):
        """Test retention check for data ready for archiving."""
        policy = DataRetentionPolicy(
            data_type="test_data",
            retention_days=30,
            archive_after_days=20,
            delete_after_days=30,
            encryption_required=True
        )
        self.manager.register_policy(policy)
        
        result = self.manager.check_retention("test_data", record_age_days=25)
        
        assert result["action"] == "archive"
    
    def test_check_retention_delete(self):
        """Test retention check for data ready for deletion."""
        policy = DataRetentionPolicy(
            data_type="test_data",
            retention_days=30,
            archive_after_days=20,
            delete_after_days=30,
            encryption_required=True
        )
        self.manager.register_policy(policy)
        
        result = self.manager.check_retention("test_data", record_age_days=35)
        
        assert result["action"] == "delete"


class TestComplianceAuditTrail:
    """Test compliance audit trail functionality."""
    
    def setup_method(self):
        self.manager = create_retention_manager()
    
    def test_archive_logs_audit_trail(self):
        """Test that archiving logs to audit trail."""
        policy = DataRetentionPolicy(
            data_type="audit_data",
            retention_days=90,
            archive_after_days=60,
            delete_after_days=90,
            encryption_required=True
        )
        self.manager.register_policy(policy)
        
        result = self.manager.archive_data("audit_data", "record-123")
        
        assert result["success"] is True
        assert len(self.manager.audit_log) == 1
        assert self.manager.audit_log[0]["action"] == "archive"
    
    def test_delete_logs_audit_trail(self):
        """Test that deletion logs to audit trail."""
        policy = DataRetentionPolicy(
            data_type="audit_data",
            retention_days=90,
            archive_after_days=60,
            delete_after_days=90,
            encryption_required=True
        )
        self.manager.register_policy(policy)
        
        result = self.manager.delete_data("audit_data", "record-456")
        
        assert result["success"] is True
        assert len(self.manager.audit_log) == 1
        assert self.manager.audit_log[0]["action"] == "delete"


class TestComplianceReport:
    """Test compliance report generation."""
    
    def setup_method(self):
        self.manager = create_retention_manager()
    
    def test_generate_compliance_report(self):
        """Test generating compliance report."""
        policy1 = DataRetentionPolicy(
            data_type="logs",
            retention_days=90,
            archive_after_days=60,
            delete_after_days=90,
            encryption_required=True
        )
        policy2 = DataRetentionPolicy(
            data_type="metrics",
            retention_days=30,
            archive_after_days=20,
            delete_after_days=30,
            encryption_required=False
        )
        
        self.manager.register_policy(policy1)
        self.manager.register_policy(policy2)
        
        report = self.manager.generate_compliance_report()
        
        assert "generated_at" in report
        assert report["total_policies"] == 2
        assert "policies" in report


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
