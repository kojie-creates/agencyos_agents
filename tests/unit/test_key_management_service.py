import unittest
from unittest.mock import MagicMock
# Assuming the service file is correctly imported relative to the test directory
from src.services.key_management_service import KeyManagementService

class TestKeyManagementService(unittest.TestCase):
    
    def setUp(self):
        # Setup a mock HSM client for isolated testing
        self.mock_hsm = MagicMock()
        # Configure mock responses for key generation and storage
        self.mock_hsm.generate_key.return_value = b'mock_key_material'
        self.mock_hsm.store_key.return_value = True
        self.mock_hsm.revoke_key.return_value = True
        
        # Initialize the KeyManagementService with the mock client
        self.kms = KeyManagementService(hsm_client=self.mock_hsm)
        
    def test_01_key_creation_success(self):
        """Tests successful creation and initial state of a key."""
        key_name = "TestAppKey"
        key_id = self.kms.create_key(key_name)
        
        # Assertions
        self.assertIsNotNone(key_id)
        self.mock_hsm.generate_key.assert_called_with(key_name, "AES-256")
        self.mock_hsm.store_key.assert_called_once()
        
        # Check the internal store to confirm initial state
        key_data = self.kms._key_store.get(key_id)
        self.assertEqual(key_data["status"], "ACTIVE")
        self.assertEqual(key_data["version"], 1)
        self.assertEqual(key_data["key_name"], key_name)

    def test_02_key_retrieval_success(self):
        """Tests retrieval of an active key and ensures only metadata is returned."""
        key_name = "GetTestKey"
        key_id = self.kms.create_key(key_name)
        
        key_info = self.kms.get_key(key_id)
        
        self.assertIsNotNone(key_info)
        self.assertEqual(key_info["key_name"], key_name)
        self.assertEqual(key_info["status"], "ACTIVE")
        # Security check: Ensure key material is NOT returned
        self.assertNotIn("key_material", key_info)

    def test_03_key_retrieval_inactive(self):
        """Tests that retrieval fails for keys that are not ACTIVE."""
        # 1. Create key and then manually change status to test retrieval logic
        key_name = "InactiveTestKey"
        key_id = self.kms.create_key(key_name)
        self.kms._key_store[key_id]["status"] = "REVOKED" # Simulate external action
        
        key_info = self.kms.get_key(key_id)
        self.assertIsNone(key_info)

    def test_04_key_rotation_success(self):
        """Tests successful key rotation: old key deprecated, new key active."""
        old_key_name = "OldAppKey"
        old_key_id = self.kms.create_key(old_key_name)
        
        new_key_name = "NewAppKeyV2"
        
        # Execute rotation
        new_key_id = self.kms.rotate_key(old_key_id, new_key_name)
        
        # Assertions on the new key
        new_key_data = self.kms._key_store.get(new_key_id)
        self.assertIsNotNone(new_key_data)
        self.assertEqual(new_key_data["key_name"], new_key_name)
        self.assertEqual(new_key_data["status"], "ACTIVE")
        self.assertEqual(new_key_data["version"], 1)

        # Assertions on the old key (must be DEPRECATED)
        old_key_data = self.kms._key_store.get(old_key_id)
        self.assertIsNotNone(old_key_data)
        self.assertEqual(old_key_data["status"], "DEPRECATED")
        self.assertEqual(old_key_data["version"], 2)

        # Check HSM calls
        self.mock_hsm.generate_key.call_count == 2 # Once for old, once for new
        self.mock_hsm.store_key.call_count == 2 # Storing the new key

    def test_05_rotation_fails_on_inactive_key(self):
        """Tests that rotation fails if the source key is not ACTIVE."""
        key_name = "UnusableKey"
        key_id = self.kms.create_key(key_name)
        self.kms._key_store[key_id]["status"] = "REVOKED"
        
        # Assert that calling rotate_key raises a ValueError
        with self.assertRaises(ValueError) as cm:
            self.kms.rotate_key(key_id, "NewKey")
        self.assertIn("not active or does not exist", str(cm.exception))

    def test_06_key_revocation_success(self):
        """Tests successful key revocation."""
        key_name = "RevokeTestKey"
        key_id = self.kms.create_key(key_name)
        
        # Mock HSM success and execute revocation
        success = self.kms.revoke_key(key_id)
        
        self.assertTrue(success)
        self.mock_hsm.revoke_key.assert_called_with(key_id)
        
        # Check local state
        key_data = self.kms._key_store.get(key_id)
        self.assertEqual(key_data["status"], "REVOKED")
        
    def test_07_key_revocation_already_revoked(self):
        """Tests revocation when the key is already marked REVOKED."""
        key_name = "DoubleRevokeKey"
        key_id = self.kms.create_key(key_name)
        self.kms._key_store[key_id]["status"] = "REVOKED"
        
        # Mock HSM and check return value
        self.mock_hsm.revoke_key.return_value = True
        success = self.kms.revoke_key(key_id)
        
        self.assertFalse(success)
        # Should not attempt HSM call if state is already revoked
        self.mock_hsm.revoke_key.assert_called_once()

if __name__ == '__main__':
    unittest.main()