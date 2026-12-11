"""
WQ-UNI-3174 — Aku/Oku Scope Predicate (Indigenous-Only Activation).

Standalone scope predicate that gates Aku/Oku evaluation to Indigenous-scope
tenants only. Non-Indigenous tenant signals bypass Aku/Oku entirely.

This is a routing gate (dispatch layer), not a compliance evaluation mechanism.
It runs BEFORE the compliance orchestrator and BEFORE AkuOkuBridge.evaluate().

Contract: ``IndigenousScopePredicate = Callable[[str], bool]``
    Takes a ``tenant_id`` string, returns ``True`` if the tenant is in Indigenous
    data scope (enter Aku/Oku pre-gate), ``False`` to bypass.

Pluggable: UNDRIP/CARE/OCAP frameworks attach by injecting a different predicate
    at the composition root. All share the same unary contract.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable, Optional

from src.protocols.runtime.compliance.orchestrator.decision_context import (
    load_tenant_config,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Type alias
# ---------------------------------------------------------------------------

IndigenousScopePredicate = Callable[[str], bool]


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class ScopePredicateError(Exception):
    """Raised when the scope predicate cannot determine scope.

    Triggers fail-closed behavior: the caller treats this as blocked.
    """


# ---------------------------------------------------------------------------
# Default implementation
# ---------------------------------------------------------------------------


def default_indigenous_scope_predicate(
    tenant_id: str,
    *,
    config_dir: Optional[Path] = None,
) -> bool:
    """Default scope predicate: read ``indigenous_data_scope`` from tenant JSON config.

    Decision table (per WQ-UNI-3173 architect design):

    | Condition                               | Returns              |
    |-----------------------------------------|----------------------|
    | Config file missing                     | ``False`` + warning  |
    | Config has ``indigenous_data_scope``     | value from config    |
    | Config load failure / corrupt JSON      | ``ScopePredicateError`` |

    Args:
        tenant_id: The tenant identifier to check.
        config_dir: Optional override for the tenant config directory.
            Defaults to the standard ``DEFAULT_TENANT_CONFIG_DIR``.

    Returns:
        ``True`` if the tenant is in Indigenous data scope.

    Raises:
        ScopePredicateError: If the config file exists but cannot be loaded
            (corrupt JSON, permission error, etc.). This triggers fail-closed.
    """
    config = _load_config_or_none(tenant_id, config_dir)
    if config is None:
        # Config file missing — bypass with warning
        logger.warning(
            "Tenant config file not found for %s; bypassing Aku/Oku pre-gate",
            tenant_id,
        )
        return False

    return config.indigenous_data_scope


def _load_config_or_none(
    tenant_id: str,
    config_dir: Optional[Path] = None,
):
    """Load tenant config, returning None for missing files.

    Raises ScopePredicateError for load failures (corrupt JSON, permission
    errors) — these trigger fail-closed.
    """
    from src.protocols.runtime.compliance.orchestrator.compliance_orchestrator import (
        DEFAULT_TENANT_CONFIG_DIR,
    )

    resolved_dir = Path(config_dir) if config_dir else DEFAULT_TENANT_CONFIG_DIR
    path = resolved_dir / f"{tenant_id}.json"

    if not path.exists():
        return None

    try:
        return load_tenant_config(tenant_id, config_dir=config_dir)
    except Exception as exc:
        raise ScopePredicateError(
            f"Failed to load tenant config for {tenant_id}: {exc}"
        ) from exc
