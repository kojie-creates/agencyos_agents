import unittest
import time

# Assume the token service implementation is in service.py
# Since we are writing this in the same conceptual scope, we import the functions
from token_service.service import (
    create_token, validate_token, consume_token, revoke_token, 
    _TOKEN_STORE, initialize_token_store
)

class TestTokenService(unittest.TestCase):
    """
    Tests for the Token Service implemented in service.py.
    We use patching to control time and state for deterministic tests.
    """
    
    @classmethod
    def setUpClass(cls):
        """Setup runs once for the class."""
        # Ensure a clean slate before running any tests
        initialize_token_store()

    def setUp(self):
        """Setup runs before every single test method."""
        # Re-initialize store to ensure test isolation
        initialize_token_store()

    def test_01_token_generation_and_validation_success(self):
        """Tests successful token creation and initial validation."""
        user_id = "test_user_123"
        
        # 1. Generate
        _, token_str = create_token(user_id, expiry_minutes=10)
        self.assertTrue(token_str.startswith("TOKEN-"))
        self.assertIsInstance(token_str[len("TOKEN-"):], str)
        
        # 2. Validate
        claims = validate_token(token_str)
        self.assertIsNotNone(claims)
        self.assertEqual(claims["user_id"], user_id)
        self.assertTrue(claims["is_valid"])

    def test_02_single_use_consumption(self):
        """Tests that a token can only be successfully validated and consumed once."""
        user_id = "single_user"
        _, token_str = create_token(user_id, expiry_minutes=1)
        
        # 1. First validation/consumption (Success)
        consumed_claims = consume_token(token_str)
        self.assertIsNotNone(consumed_claims)
        
        # 2. Second validation (Failure - must be used)
        reused_claims = validate_token(token_str)
        self.assertIsNone(reused_claims)

    def test_03_token_expiration(self):
        """Tests that a token automatically fails validation after its expiration time."""
        user_id = "expired_user"
        
        # Create a token set to expire immediately (0 minutes)
        _, token_str = create_token(user_id, expiry_minutes=0)
        
        # Manually set its expiry time to the past for guaranteed failure
        # We directly manipulate the internal store for testing the expiration logic
        # NOTE: In a real test suite, we might mock the entire _TOKEN_STORE access.
        expired_data = _TOKEN_STORE.get(token_str[len("TOKEN-")::])
        if expired_data:
             # Set expiry time to 1 second ago
            expired_data["expires_at"] = time.time() - 1 
        
        # Validation should fail
        claims = validate_token(token_str)
        self.assertIsNone(claims)

    def test_04_token_revocation(self):
        """Tests explicit revocation mechanism."""
        user_id = "revoked_user"
        _, token_str = create_token(user_id, expiry_minutes=1)
        
        # 1. Initial validation (Success)
        self.assertIsNotNone(validate_token(token_str))
        
        # 2. Revoke
        revoked = revoke_token(token_str)
        self.assertTrue(revoked)
        
        # 3. Post-revocation validation (Failure)
        claims = validate_token(token_str)
        self.assertIsNone(claims)
        
        # Test revoking a non-existent token
        self.assertFalse(revoke_token("TOKEN-nonexistent-uuid"))

    def test_05_edge_cases(self):
        """Tests invalid token formats and required inputs."""
        # Invalid format
        self.assertIsNone(validate_token("INVALID-FORMAT"))
        
        # Empty user ID on creation
        with self.assertRaisesRegex(ValueError, "User ID cannot be empty"):
            create_token("", expiry_minutes=1)

if __name__ == '__main__':
    unittest.main()