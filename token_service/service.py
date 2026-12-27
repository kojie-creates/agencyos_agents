import time
import uuid
from typing import Optional, Tuple, Dict

# --- Mock Storage/Database ---
# In a real application, this would interface with Redis or a persistent database.
# Structure: {token_id: {"user_id": str, "expires_at": float, "is_revoked": bool, "is_used": bool}}
_TOKEN_STORE: Dict[str, Dict] = {}

def initialize_token_store():
    """Clears the mock token store for testing or re-initialization."""
    global _TOKEN_STORE
    _TOKEN_STORE.clear()

def _generate_token_id() -> str:
    """Generates a unique, secure token ID."""
    return str(uuid.uuid4()).replace('-', '')

def create_token(user_id: str, expiry_minutes: int = 60) -> Tuple[str, str]:
    """
    Generates a new single-use token and stores its metadata.

    :param user_id: The ID of the user associated with the token.
    :param expiry_minutes: How long the token is valid for in minutes.
    :return: A tuple (token_id, token_string).
    :raises ValueError: If user_id is empty.
    """
    if not user_id:
        raise ValueError("User ID cannot be empty.")

    token_id = _generate_token_id()
    expiry_seconds = time.time() + (expiry_minutes * 60)

    token_data = {
        "user_id": user_id,
        "expires_at": expiry_seconds,
        "is_revoked": False,
        "is_used": False,
        "created_at": time.time(),
        "token_id": token_id
    }

    _TOKEN_STORE[token_id] = token_data
    # The token string is usually a combination of the UUID and a secret key/prefix
    token_string = f"TOKEN-{token_id}"
    return token_id, token_string

def validate_token(token_string: str) -> Optional[Dict]:
    """
    Validates a token string against stored criteria.
    Checks for existence, expiration, usage, and revocation.
    :return: A dictionary of token claims if valid, otherwise None.
    """
    try:
        # Expecting format like "TOKEN-UUID"
        if not token_string.startswith("TOKEN-"):
            return None

        token_id = token_string[len("TOKEN-"):]
        token_data = _TOKEN_STORE.get(token_id)

        if not token_data:
            return None # Token never existed

        current_time = time.time()

        # 1. Check Expiration
        if current_time > token_data.get("expires_at", 0):
            print(f"Token {token_id} expired.")
            return None

        # 2. Check Usage (Single-use requirement)
        if token_data.get("is_used", True):
            print(f"Token {token_id} already used.")
            return None

        # 3. Check Revocation
        if token_data.get("is_revoked", False):
            print(f"Token {token_id} has been explicitly revoked.")
            return None

        # If all checks pass, the token is valid.
        return {
            "token_id": token_id,
            "user_id": token_data["user_id"],
            "is_valid": True,
            "expires_at": token_data["expires_at"]
        }

    except Exception as e:
        print(f"Error during token validation: {e}")
        return None

def consume_token(token_string: str) -> Optional[Dict]:
    """
    Consumes (marks as used) a token, validating it first.
    This enforces the single-use requirement.
    :param token_string: The token to consume.
    :return: The token claims if successfully consumed, otherwise None.
    """
    validation_result = validate_token(token_string)
    if validation_result:
        # Mark as used and update the store
        token_id = validation_result['token_id']
        _TOKEN_STORE[token_id]["is_used"] = True
        print(f"Token {token_id} successfully consumed/used.")
        return validation_result
    return None

def revoke_token(token_string: str) -> bool:
    """
    Explicitly revokes a token, immediately marking it as invalid.
    :param token_string: The token to revoke.
    :return: True if revocation was successful, False otherwise.
    """
    try:
        if not token_string.startswith("TOKEN-"):
            return False

        token_id = token_string[len("TOKEN-"):]
        if token_id not in _TOKEN_STORE:
            return False # Token does not exist

        # Check if it was already revoked to prevent unnecessary writes
        if _TOKEN_STORE[token_id]["is_revoked"]:
            return True # Already revoked

        _TOKEN_STORE[token_id]["is_revoked"] = True
        return True
    except Exception:
        return False

# Initialize the store on module load
initialize_token_store()

if __name__ == '__main__':
    print("--- Token Service Demonstration ---")
    try:
        # 1. Generation
        user = "user-abc-123"
        _, token_str = create_token(user, expiry_minutes=1)
        print(f"\n[SUCCESS] Created Token: {token_str}")

        # 2. Successful Validation
        valid_claims = validate_token(token_str)
        print(f"\n[SUCCESS] Validation Check: {valid_claims['user_id'] if valid_claims else 'Failed'}")

        # 3. Consumption (Single-use test)
        consumed_claims = consume_token(token_str)
        if consumed_claims:
            print("[SUCCESS] Consumption Check: Token marked used.")

        # 4. Attempting to reuse (Edge Case)
        reused_claims = validate_token(token_str)
        if not reused_claims:
            print("[SUCCESS] Re-use check passed: Token correctly rejected as used.")

        # 5. Revocation
        token_to_revoke = create_token("user-xyz", expiry_minutes=1)
        _, token_str_revoke = token_to_revoke
        print(f"\n[INFO] Created Token for Revocation: {token_str_revoke}")

        if revoke_token(token_str_revoke):
            print("[SUCCESS] Token successfully revoked.")

        # 6. Attempting to validate revoked token
        revoked_claims = validate_token(token_str_revoke)
        if not revoked_claims:
            print("[SUCCESS] Revocation check passed: Token correctly rejected.")

    except ValueError as e:
        print(f"Error: {e}")
    except Exception as e:
        print(f"An unexpected error occurred: {e}")