"""
TestDataGuard — WQ-366: Environment Separation.

Prevents test-flagged data from being written or processed in a
prod-tier deployment.  This is a pure-logic guard — no I/O, no network,
no imports from src.protocols.runtime.snapshot or runtime.state.

Usage::

    guard = TestDataGuard(env_tier="prod")
    guard.check(is_test=record.get("is_test", False))  # raises in prod

    # Or inline:
    TestDataGuard.from_config(config).check(is_test=True)

Design rules:
    - Stateless check — no instance mutable state after construction.
    - Never silently passes test data through in prod; always raises.
    - Safe to call in non-prod tiers — check() is a no-op there.
    - No circular imports.
"""

from __future__ import annotations

from dataclasses import dataclass


# ---------------------------------------------------------------------------
# Exception
# ---------------------------------------------------------------------------

class TestDataInProductionError(RuntimeError):
    """
    Raised when test-flagged data is submitted to a prod-tier deployment.

    Attributes:
        env_tier:  The tier that rejected the data (always 'prod').
        detail:    Human-readable explanation.
    """

    def __init__(self, env_tier: str, detail: str) -> None:
        self.env_tier = env_tier
        self.detail = detail
        super().__init__(
            f"[test_data_guard] env_tier={env_tier!r}: {detail}"
        )


# ---------------------------------------------------------------------------
# Guard
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TestDataGuard:
    """
    Enforces that test-flagged data never reaches a prod-tier environment.

    Fields:
        env_tier:  The active deployment tier ('dev', 'staging', or 'prod').
                   Sourced from INNERLIGHT_ENV_TIER via ConfigSchema.env_tier.
    """

    env_tier: str

    # ------------------------------------------------------------------
    # Factory
    # ------------------------------------------------------------------

    @classmethod
    def from_config(cls, config: object) -> "TestDataGuard":
        """
        Construct from a ConfigSchema (or any object with an ``env_tier``
        attribute).  Returns a TestDataGuard bound to config.env_tier.

        Parameters
        ----------
        config:
            A ConfigSchema instance (or duck-type equivalent with .env_tier).
        """
        tier = getattr(config, "env_tier", "dev") or "dev"
        return cls(env_tier=tier)

    # ------------------------------------------------------------------
    # Guard method
    # ------------------------------------------------------------------

    def check(self, is_test: bool) -> None:
        """
        Raise TestDataInProductionError if ``is_test`` is True and the
        active tier is 'prod'.  No-op for all other tiers.

        Parameters
        ----------
        is_test:
            Whether the data record is flagged as test data.  Callers
            should read this from a record-level ``is_test`` boolean field.

        Raises
        ------
        TestDataInProductionError
            When env_tier == 'prod' and is_test is True.
        """
        if self.env_tier == "prod" and is_test:
            raise TestDataInProductionError(
                env_tier=self.env_tier,
                detail=(
                    "Test-flagged data is not permitted in a prod-tier deployment. "
                    "Set INNERLIGHT_ENV_TIER to 'dev' or 'staging' when running "
                    "test pipelines, or remove the is_test flag before submitting "
                    "to production."
                ),
            )
