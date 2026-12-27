import unittest
from unittest.mock import patch
import sys
import os

# Add the parent directory to sys path to allow importing services
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

try:
    from src.services.disaster_recovery_service import DisasterRecoveryService
except ImportError:
    print("Could not import DisasterRecoveryService. Check project structure.")
    sys.exit(1)

class TestDisasterRecoveryService(unittest.TestCase):
    """
    Tests for the DisasterRecoveryService, covering Backup, Restore, and Failover.
    """
    
    def setUp(self):
        """Setup method runs before each test."""
        self.config = {"primary_region": "us-east-1", "secondary_region": "us-west-2"}
        self.dr_service = DisasterRecoveryService(self.config)

    # --- Backup Tests ---

    @patch('time.sleep')
    @patch('builtins.print')
    def test_backup_data_success(self, mock_print, mock_sleep):
        """Tests successful data backup initiation."""
        source = "production_database"
        target = "s3://my-backup-bucket/daily"
        retention = 30
        
        # Execution
        result = self.dr_service.backup_data(source, target, retention)
        
        # Assertions
        self.assertTrue(result)
        mock_print.assert_any_call(f"Backup successfully created snapshot for {source}. Retention set to {retention} days.")

    @patch('time.sleep')
    @patch('builtins.print')
    def test_backup_data_failure(self, mock_print, mock_sleep):
        """Tests failure during data backup."""
        source = "non_existent_source"
        target = "s3://my-backup-bucket/daily"
        
        # Temporarily mock the service to raise an error for testing failure path
        with patch.object(self.dr_service, 'backup_data', side_effect=Exception("Simulated IO Error")):
            result = self.dr_service.backup_data(source, target)
            
        # Assertions
        self.assertFalse(result)
        mock_print.assert_any_call("Error during backup: Simulated IO Error")

    # --- Restore Tests ---

    @patch('time.sleep')
    @patch('builtins.print')
    def test_restore_data_success(self, mock_print, mock_sleep):
        """Tests successful data restoration."""
        snapshot_id = "snapshot-20231223"
        target = "staging_database"
        
        # Execution
        result = self.dr_service.restore_data(snapshot_id, target)
        
        # Assertions
        self.assertTrue(result)
        mock_print.assert_any_call(f"Restore operation completed successfully for {target}.")

    @patch('time.sleep')
    @patch('builtins.print')
    def test_restore_data_failure(self, mock_print, mock_sleep):
        """Tests failed restore due to missing parameters."""
        snapshot_id = None
        target = "staging_database"
        
        # Execution
        result = self.dr_service.restore_data(snapshot_id, target)
        
        # Assertions
        self.assertFalse(result)
        mock_print.assert_any_call("Error: Snapshot ID and target are required for restore.")

    # --- Failover Tests ---

    @patch('time.sleep')
    @patch('builtins.print')
    def test_perform_failover_success(self, mock_print, mock_sleep):
        """Tests successful failover from primary to secondary region."""
        from_region = "us-east-1"
        to_region = "us-west-2"
        
        # Execution
        result = self.dr_service.perform_failover(from_region, to_region)
        
        # Assertions
        self.assertTrue(result)
        mock_print.assert_any_call("Service health checks passed in the target region.")

    @patch('time.sleep')
    @patch('builtins.print')
    def test_perform_failover_same_region_failure(self, mock_print, mock_sleep):
        """Tests failover attempt when source and target regions are identical."""
        from_region = "us-east-1"
        to_region = "us-east-1"
        
        # Execution
        result = self.dr_service.perform_failover(from_region, to_region)
        
        # Assertions
        self.assertFalse(result)
        mock_print.assert_any_call("Error: Source and target regions cannot be the same.")

if __name__ == '__main__':
    unittest.main()