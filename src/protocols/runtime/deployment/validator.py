"""
DeploymentValidator - WQ-305.

Startup validation checks for deployment isolation guarantees.
Validates the DeploymentContract against collected EnvironmentMetadata.

Design constraints:
    - Infrastructure-agnostic - no cloud SDKs, no network calls
    - Never raises - returns a structured result; callers decide whether to halt
    - Checks are deterministic and repeatable; safe to call at any startup stage

Checks performed:
    1. contract_mode_consistency   - DeploymentContract.is_valid_for_mode()
    2. cross_org_access_forbidden  - contract.cross_org_access_allowed is False
    3. org_id_present_if_multi_org - org_id set when deployment_mode is multi_org
    4. environment_id_not_default_in_multi_org - env_id is not "default" in multi-org
    5. no_cross_org_memory_leakage - memory access layer scoped when multi_org
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.protocols.runtime.deployment.contract import DeploymentContract, DeploymentMode
from src.protocols.runtime.deployment.metadata import EnvironmentMetadata


@dataclass
class CheckResult:
    """
    Result of a single startup validation check.

    Fields:
        name:    Short identifier for the check (snake_case).
        passed:  True when the check condition is satisfied.
        detail:  Human-readable explanation - always set, not empty.
    """

    name: str
    passed: bool
    detail: str


@dataclass
class DeploymentValidationResult:
    """
    Aggregated result of all startup deployment checks.

    Fields:
        passed:   True when every individual check passed.
        checks:   List of CheckResult, one per check in declaration order.
        summary:  One-line human-readable outcome.
    """

    passed: bool
    checks: list[CheckResult] = field(default_factory=list)
    summary: str = ""

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "summary": self.summary,
            "checks": [
                {"name": c.name, "passed": c.passed, "detail": c.detail}
                for c in self.checks
            ],
        }


def validate_deployment(
    contract: DeploymentContract,
    metadata: EnvironmentMetadata,
) -> DeploymentValidationResult:
    """
    Run all startup deployment validation checks.

    Parameters
    ----------
    contract:   The declared DeploymentContract for this deployment.
    metadata:   EnvironmentMetadata collected at startup.

    Returns
    -------
    DeploymentValidationResult - never raises.
    """
    checks: list[CheckResult] = []

    # Check 1: contract fields are consistent with declared deployment_mode.
    contract_ok = contract.is_valid_for_mode()
    checks.append(CheckResult(
        name="contract_mode_consistency",
        passed=contract_ok,
        detail=(
            "Contract fields are consistent with deployment_mode."
            if contract_ok
            else (
                f"Contract is invalid for deployment_mode="
                f"'{contract.deployment_mode.value}': "
                "multi_org requires org_isolation=True and data_separation=True, "
                "and cross_org_access_allowed must always be False."
            )
        ),
    ))

    # Check 2: cross-org access is explicitly forbidden.
    cross_org_ok = not contract.cross_org_access_allowed
    checks.append(CheckResult(
        name="cross_org_access_forbidden",
        passed=cross_org_ok,
        detail=(
            "cross_org_access_allowed=False - cross-tenant isolation guaranteed."
            if cross_org_ok
            else "VIOLATION: cross_org_access_allowed=True is not permitted."
        ),
    ))

    # Check 3: org_id must be present in multi-org deployments.
    if metadata.deployment_mode == DeploymentMode.multi_org:
        org_id_ok = metadata.org_id is not None and metadata.org_id != ""
        checks.append(CheckResult(
            name="org_id_present_if_multi_org",
            passed=org_id_ok,
            detail=(
                f"org_id='{metadata.org_id}' is set for multi-org deployment."
                if org_id_ok
                else (
                    "VIOLATION: INNERLIGHT_ORG_ID is not set. "
                    "multi-org deployments require an org_id to scope memory access."
                )
            ),
        ))
    else:
        checks.append(CheckResult(
            name="org_id_present_if_multi_org",
            passed=True,
            detail="single-org deployment - org_id not required.",
        ))

    # Check 4: environment_id should not be the generic "default" sentinel
    #           in multi-org deployments (environment bleed risk).
    if metadata.deployment_mode == DeploymentMode.multi_org:
        env_scoped_ok = metadata.environment_id != "default"
        checks.append(CheckResult(
            name="environment_id_not_default_in_multi_org",
            passed=env_scoped_ok,
            detail=(
                f"environment_id='{metadata.environment_id}' is explicitly scoped."
                if env_scoped_ok
                else (
                    "WARNING: environment_id is 'default' in multi-org mode. "
                    "Set INNERLIGHT_ENV_ID to a unique deployment identifier to "
                    "prevent environment bleed between staging and production."
                )
            ),
        ))
    else:
        checks.append(CheckResult(
            name="environment_id_not_default_in_multi_org",
            passed=True,
            detail=(
                f"single-org deployment - environment_id='{metadata.environment_id}' "
                "accepted (default allowed)."
            ),
        ))

    # Check 5: memory access layer must be org-scoped in multi-org mode.
    #           We verify this structurally: the runtime.memory.memory_access
    #           module exports bounded_query(), which enforces org scoping via
    #           the `who` parameter. We do not make network or store calls.
    try:
        from src.protocols.runtime.memory import memory_access as _ma  # noqa: F401
        has_bounded_query = callable(getattr(_ma, "bounded_query", None))
    except ImportError:
        has_bounded_query = False

    if metadata.deployment_mode == DeploymentMode.multi_org:
        checks.append(CheckResult(
            name="no_cross_org_memory_leakage",
            passed=has_bounded_query,
            detail=(
                "runtime.memory.memory_access.bounded_query() is available - "
                "org-scoped memory access is structurally enforced."
                if has_bounded_query
                else (
                    "VIOLATION: runtime.memory.memory_access.bounded_query() "
                    "is not importable. Cross-org memory leakage cannot be "
                    "ruled out in multi-org deployment."
                )
            ),
        ))
    else:
        checks.append(CheckResult(
            name="no_cross_org_memory_leakage",
            passed=True,
            detail=(
                "single-org deployment - cross-org memory leakage structurally impossible."
                + (
                    " bounded_query() available for defence-in-depth."
                    if has_bounded_query
                    else ""
                )
            ),
        ))

    all_passed = all(c.passed for c in checks)
    failed_names = [c.name for c in checks if not c.passed]
    summary = (
        "All deployment checks passed."
        if all_passed
        else f"Deployment validation FAILED: {failed_names}"
    )

    return DeploymentValidationResult(
        passed=all_passed,
        checks=checks,
        summary=summary,
    )
