import os
from typing import Optional, Dict, Any
import datetime
import uuid

class KeyManagementService:
    """
    Handles the full lifecycle management of cryptographic keys, including
    storage, retrieval, rotation, and revocation, adhering to ADR-037 guidelines.

    NOTE: In a production environment, key storage and cryptographic operations
    must be delegated to a dedicated Hardware Security Module (HSM) or
    Cloud Key Management Service (KMS). This implementation uses an in-memory
    dictionary for demonstration purposes.
    """
    def __init__(self, hsm_client=None):
        # Key storage: key_id -> {key_material: bytes, created_at: datetime, status: str, version: int}
        self._key_store: Dict[str, Dict[str, Any]] = {}
        self.hsm_client = hsm_client or self._mock_hsm_client

    def _mock_hsm_client(self):
        """Mock class simulating HSM interactions."""
        print("WARNING: Using Mock HSM Client. Keys are not securely stored.")
        class MockHSM:
            def generate_key(self, key_name: str, key_type: str = "AES-256") -> bytes:
                # Simulate key generation: return a unique mock key bytes
                return os.urandom(32)
            
            def store_key(self, key_id: str, key_material: bytes) -> bool:
                # Simulate storing key material in HSM
                return True
            
            def retrieve_key(self, key_id: str) -> Optional[bytes]:
                # Simulate retrieval
                return None # Always None in mock
            
            def revoke_key(self, key_id: str) -> bool:
                # Simulate revocation
                return True
        return MockHSM()

    def create_key(self, key_name: str, key_type: str = "AES-256") -> str:
        """
        Generates and stores a new key, marking it as ACTIVE.
        Returns the new key ID.
        """
        key_id = str(uuid.uuid4())
        
        # 1. Generate key material (Delegated to HSM)
        key_material = self.hsm_client.generate_key(key_name, key_type)
        
        # 2. Store key material (Delegated to HSM)
        self.hsm_client.store_key(key_id, key_material)

        # 3. Store metadata locally (Mocking persistence)
        self._key_store[key_id] = {
            "key_material": key_material, # In production, this shouldn't be stored here
            "key_name": key_name,
            "created_at": datetime.datetime.now(),
            "status": "ACTIVE",
            "version": 1,
            "owner": "System"
        }
        return key_id

    def get_key(self, key_id: str) -> Optional[Dict[str, Any]]:
        """
        Retrieves key material and metadata if the key is ACTIVE.
        Returns a dictionary containing key info, but key material is masked.
        """
        key_data = self._key_store.get(key_id)
        if not key_data:
            return None

        if key_data["status"] != "ACTIVE":
            print(f"Key {key_id} is not ACTIVE. Status: {key_data['status']}")
            return None
        
        # Return metadata, never the raw key material
        return {
            "key_id": key_id,
            "key_name": key_data["key_name"],
            "status": key_data["status"],
            "version": key_data["version"],
            "created_at": key_data["created_at"].isoformat()
        }

    def rotate_key(self, old_key_id: str, new_key_name: str, key_type: str = "AES-256") -> str:
        """
        Generates a new key, marks it as ACTIVE, and deprecates the old key.
        Returns the new key ID.
        """
        old_key_data = self._key_store.get(old_key_id)
        if not old_key_data or old_key_data["status"] != "ACTIVE":
            raise ValueError(f"Cannot rotate: Old key {old_key_id} is not active or does not exist.")

        # 1. Generate new key material (Delegated to HSM)
        new_key_material = self.hsm_client.generate_key(new_key_name, key_type)
        
        # 2. Store new key material (Delegated to HSM)
        new_key_id = str(uuid.uuid4())
        self.hsm_client.store_key(new_key_id, new_key_material)

        # 3. Update local store: Deprecate old key and add new key
        
        # Mark old key as DEPRECATED
        old_key_data["status"] = "DEPRECATED"
        old_key_data["version"] += 1
        print(f"Key {old_key_id} marked as DEPRECATED (Version {old_key_data['version']}).")
        
        # Add new key
        self._key_store[new_key_id] = {
            "key_material": new_key_material,
            "key_name": new_key_name,
            "created_at": datetime.datetime.now(),
            "status": "ACTIVE",
            "version": 1,
            "owner": "System"
        }
        print(f"New key {new_key_id} created and set as ACTIVE.")
        return new_key_id

    def revoke_key(self, key_id: str) -> bool:
        """
        Irrevocably revokes a key, making it unusable immediately.
        """
        key_data = self._key_store.get(key_id)
        if not key_data:
            return False
        
        if key_data["status"] == "REVOKED":
            print(f"Key {key_id} is already revoked.")
            return False

        # 1. Instruct HSM to revoke
        success = self.hsm_client.revoke_key(key_id)
        
        if success:
            # 2. Update local metadata
            key_data["status"] = "REVOKED"
            print(f"Key {key_id} successfully marked as REVOKED.")
            return True
        
        print(f"Failed to revoke key {key_id} at the HSM level.")
        return False

if __name__ == "__main__":
    # Example usage (not part of the library, but good for testing)
    kms = KeyManagementService()
    
    # 1. Create Key
    initial_key_id = kms.create_key("InitialAppKey")
    print(f"Created Key ID: {initial_key_id}")

    # 2. Get Key
    key_info = kms.get_key(initial_key_id)
    print(f"Retrieved Key Info: {key_info}")

    # 3. Rotate Key
    try:
        new_key_id = kms.rotate_key(initial_key_id, "V2AppKey")
        print(f"Rotated Key ID: {new_key_id}")
    except ValueError as e:
        print(f"Rotation failed: {e}")

    # 4. Revoke Key
    # We'll try to revoke the old key
    kms.revoke_key(initial_key_id)
    
    # Test retrieval after revocation
    key_info_after_revocation = kms.get_key(initial_key_id)
    print(f"Attempted retrieval of revoked key: {key_info_after_revocation}")