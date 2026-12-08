# innerlight_agencyos/src/services/state_service.py

import os
import time  # Added time library for retry logic
import uuid
from typing import Optional, Dict, Any
from pydantic import BaseModel  # Use Pydantic for strict input validation


def _build_client() -> Any:
    """
    Builds the Supabase client from environment variables.
    Fails fast (KeyError naming the variable) if config is missing.
    Never put keys in source. Set SUPABASE_URL and SUPABASE_KEY in the environment.
    """
    url = os.environ["SUPABASE_URL"]
    key = os.environ["SUPABASE_KEY"]
    from supabase import (
        create_client,
    )  # Lazy: importing this module has no side effects

    return create_client(url, key)


class TransitionInput(BaseModel):
    """Defines the strict schema for all incoming state transition requests."""

    entity_type: str  # e.g., 'ComplianceRecord', 'AssemblyPlan'
    entity_uuid: uuid.UUID  # The unique ID of the entity instance
    source_module: (
        str  # Which component triggered the action (e.g., 'compliance_engine')
    )
    current_state: str  # State before this transition attempt
    proposed_event: str  # The event that occurred (e.g., 'VALIDATED', 'FAILED_CHECK')
    payload: Optional[Dict[str, Any]] = (
        None  # Data payload associated with the transition
    )


class StateService:
    """
    The Canonical State Machine Service (CSMM).
    Acts as the single gatekeeper for all state transitions.
    """

    def __init__(self, client: Optional[Any] = None):
        # Tests pass a mock client. Production builds one from the environment.
        self.client = client if client is not None else _build_client()

    def validate_transition(self, input_data: TransitionInput) -> bool:
        """
        Step 1: Checks the proposed transition against the CSMM rules.
        Returns True if transition is valid, False otherwise, and logs reasons.
        """
        print(
            f"[StateService] Validating transition for {input_data.entity_type}/{input_data.entity_uuid}..."
        )
        # TODO: Implement actual logic to check the CSMM against state history in Supabase/local rules.

        # Example Rule Check (Placeholder):
        if (
            input_data.current_state == "ARCHIVED"
            and input_data.proposed_event != "RESTORE"
        ):
            print(
                "Validation Failed: Cannot transition from ARCHIVED state unless event is RESTORE."
            )
            return False

        print("[StateService] Validation successful.")
        return True

    def _write_transition(self, input_data: TransitionInput) -> None:
        """
        Persists the transition. Must raise on any failure. Must be atomic.

        TODO: implement as ONE Postgres function called via self.client.rpc(...).
        Two separate client calls (insert, then update) are not atomic.
        The function should:
          1. Insert the event row into canonical_state_machine.
          2. Update the entity's primary state to the NEW state.
             (Not input_data.current_state. That is the state BEFORE the transition.)
        """
        raise NotImplementedError("State write is not implemented.")

    def commit_transition(self, input_data: TransitionInput) -> bool:
        """
        Step 2 & 3: Writes the new state record to Supabase and updates the entity's primary state field.
        This operation MUST be wrapped in a database transaction for atomicity with retry logic.
        """
        MAX_RETRIES = 5
        initial_delay = 1  # seconds

        for attempt in range(MAX_RETRIES):
            try:
                print(
                    f"[StateService] Attempting commit (Attempt {attempt + 1}/{MAX_RETRIES})..."
                )
                self._write_transition(input_data)

                print("[StateService] Transaction committed successfully.")
                return True  # Success! Exit loop.
            except Exception as e:
                error = str(e)
                # Check if the error is transient (connection, deadlock, etc.)
                if (
                    "transient" in error.lower()
                    or "deadlock" in error.lower()
                    or "network" in error.lower()
                ):
                    if attempt < MAX_RETRIES - 1:
                        delay = initial_delay * (
                            2**attempt
                        )  # Exponential backoff calculation
                        print(
                            f"[StateService] Transient DB Error detected. Retrying in {delay} seconds..."
                        )
                        time.sleep(delay)
                        continue  # Loop continues to the next retry attempt
                    else:
                        # Max retries reached for a transient error
                        print("[StateService] CRITICAL ERROR: Exceeded max retries.")
                        return False
                else:
                    # Non-transient, fatal error (e.g., bad schema, permissions)
                    print(
                        f"[StateService] FATAL NON-TRANSIENT ERROR during commit: {e}"
                    )
                    return False  # Immediately fail on non-recoverable errors

        return False  # Should only be reached if all retries failed due to transient issues
