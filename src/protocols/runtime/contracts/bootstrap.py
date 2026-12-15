"""WQ-UNI-3126 Step 0a — contracts bootstrap module (Kojie-owned).

Single entry point that wires Niti concrete implementations into the
contract registry exactly once per process. Idempotent and thread-safe.

Per architect plan §3 Q5: this module lives at ``runtime/contracts/bootstrap.py``
(NOT ``runtime/bootstrap.py``). It is invoked once near the top of
``runtime/entry/runtime_entrypoint_wired.py`` (after logger setup, before
any compliance import) and may also be called directly from test contexts
via :func:`ensure_bootstrapped` without caring whether the entrypoint
already ran.

Niti packages are imported lazily inside the bootstrap call so that
removing the Niti packages keeps Kojie code import-clean. If the Niti
registration entry point is absent (e.g. open-source distribution shipping
without Niti), bootstrap degrades to a no-op rather than raising — per
architect plan §9 test plan ("missing-Niti-package degrades to no-op
without raising").
"""
from __future__ import annotations

import logging
import threading

from src.protocols.runtime.contracts.errors import ContractViolation

logger = logging.getLogger(__name__)


class ContractsBootstrapError(RuntimeError):
    """Raised when Niti registration is reachable but fails to execute."""


_bootstrapped: bool = False
_outcome: bool = False
_lock = threading.Lock()


def ensure_bootstrapped() -> bool:
    """Run the Niti contract registration exactly once per process.

    Returns ``True`` if registration was performed (or had already been
    performed) and the registry is now wired; ``False`` if the Niti
    package is absent and bootstrap degraded to a no-op.

    Raises :class:`ContractsBootstrapError` if the Niti registration entry
    point exists but raises during execution. ``ContractViolation`` from
    the registry is wrapped into ``ContractsBootstrapError``.

    Idempotent: subsequent calls return immediately without re-running.
    Thread-safe: concurrent first-time callers serialize on a module lock
    and exactly one of them performs the registration.
    """
    global _bootstrapped, _outcome
    if _bootstrapped:
        return _outcome

    with _lock:
        if _bootstrapped:
            return _outcome

        try:
            from src.protocols.runtime.evf import _contract_registration as _niti_registration
        except ImportError:
            logger.debug(
                "ensure_bootstrapped: Niti _contract_registration not importable; "
                "bootstrap is a no-op."
            )
            _bootstrapped = True
            _outcome = False
            return False

        register_fn = getattr(_niti_registration, "register", None)
        if register_fn is None:
            logger.debug(
                "ensure_bootstrapped: Niti _contract_registration has no register(); "
                "bootstrap is a no-op."
            )
            _bootstrapped = True
            _outcome = False
            return False

        try:
            register_fn()
        except ContractViolation as exc:
            raise ContractsBootstrapError(
                f"Niti contract registration failed: {exc}"
            ) from exc
        except Exception as exc:  # pragma: no cover - defensive
            raise ContractsBootstrapError(
                f"Niti contract registration raised: {exc!r}"
            ) from exc

        _bootstrapped = True
        _outcome = True
        return True


def _reset_for_tests() -> None:
    """Test-only hook to reset the bootstrap latch.

    Not part of the public API. Tests that need to exercise both the
    bootstrapped and non-bootstrapped paths must call this between cases.
    """
    global _bootstrapped, _outcome
    with _lock:
        _bootstrapped = False
        _outcome = False
