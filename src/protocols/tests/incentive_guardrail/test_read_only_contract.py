"""WQ-UNI-3371 REQ-3371-5 — Read-only contract static analysis.

Asserts that no file in runtime/governance/incentive_guardrail/ imports
or invokes mutating APIs of EVF, OBEXGATE, or governance stores.

The guardrail is observe-only. It may import schema/types from those
systems but MUST NOT call append/write/update/delete on them.
"""

from __future__ import annotations

import ast
from pathlib import Path

PACKAGE_ROOT = (
    Path(__file__).resolve().parents[2]
    / "runtime"
    / "governance"
    / "incentive_guardrail"
)

# Modules whose mutating APIs must never be touched.
FORBIDDEN_MODULE_PREFIXES = (
    "runtime.evf",
    "runtime.compliance.invariant",
    "runtime.governance.override_store",
    "runtime.governance.override_service",
    "runtime.governance.policy_binding_store",
    "runtime.governance.policy_version_store",
    "runtime.governance.signature_store",
    "runtime.governance.bypass_telemetry",
    "runtime.governance.adversarial_store",
    "runtime.governance.effectiveness_validation_store",
    "runtime.governance.high_risk_log_store",
    "runtime.governance.feedback_loop",
    "runtime.governance.appeal",
    "runtime.governance.contestability",
    "runtime.governance.kill_switch",
    "runtime.governance.failure_handler",
    "runtime.governance.identity_store",
)

# Bare attribute calls that suggest mutation on imported stores.
FORBIDDEN_CALL_NAMES = {
    "append",
    "write",
    "insert",
    "update",
    "delete",
    "remove",
    "save",
    "commit",
    "store",
    "record",
    "emit",
    "publish",
    "send",
    "post",
    "put",
    "patch",
    "mutate",
    "set",
    "add",
    "create",
}

# But: we DO append to our own store. Whitelist the guardrail's own modules.
ALLOWED_SELF_PREFIX = "runtime.governance.incentive_guardrail"


def _iter_package_files() -> list[Path]:
    return sorted(p for p in PACKAGE_ROOT.rglob("*.py"))


def test_package_root_exists() -> None:
    assert PACKAGE_ROOT.is_dir(), f"Missing package: {PACKAGE_ROOT}"
    assert _iter_package_files(), "Expected at least one .py file in package"


def test_no_forbidden_imports() -> None:
    offenders: list[str] = []
    for path in _iter_package_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                for prefix in FORBIDDEN_MODULE_PREFIXES:
                    if mod == prefix or mod.startswith(prefix + "."):
                        offenders.append(f"{path.name}: from {mod}")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    name = alias.name
                    for prefix in FORBIDDEN_MODULE_PREFIXES:
                        if name == prefix or name.startswith(prefix + "."):
                            offenders.append(f"{path.name}: import {name}")
    assert offenders == [], f"Forbidden imports: {offenders}"


def test_no_mutating_calls_on_external_modules() -> None:
    """Heuristic: scan for `<external>.append(...)` style calls.

    The guardrail's own internal `store.append` is allowed because we own
    that store. We detect *external* mutation by re-parsing imports.
    """
    offenders: list[str] = []
    for path in _iter_package_files():
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)

        # Build the set of names imported from FORBIDDEN modules.
        forbidden_local_names: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if any(
                    mod == p or mod.startswith(p + ".")
                    for p in FORBIDDEN_MODULE_PREFIXES
                ):
                    for alias in node.names:
                        forbidden_local_names.add(alias.asname or alias.name)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    name = alias.name
                    if any(
                        name == p or name.startswith(p + ".")
                        for p in FORBIDDEN_MODULE_PREFIXES
                    ):
                        forbidden_local_names.add(
                            alias.asname or name.split(".")[0]
                        )

        if not forbidden_local_names:
            continue  # nothing forbidden in scope -> no calls possible

        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                attr = node.func.attr
                if attr in FORBIDDEN_CALL_NAMES:
                    # Determine root of the attribute chain.
                    base = node.func.value
                    while isinstance(base, ast.Attribute):
                        base = base.value
                    if isinstance(base, ast.Name) and base.id in forbidden_local_names:
                        offenders.append(f"{path.name}: {base.id}.{attr}()")
    assert offenders == [], f"Mutating calls on external modules: {offenders}"


def test_self_store_append_is_allowed_baseline() -> None:
    """Sanity: the guardrail's own store.append exists and is the only
    `append` call expected within the package."""
    # Just confirm that the store file owns an `append` method definition.
    store_src = (PACKAGE_ROOT / "store.py").read_text(encoding="utf-8")
    assert "def append(" in store_src, "Guardrail store must define append"
    # And that we never import from src.protocols.runtime.evf inside store.py.
    assert "runtime.evf" not in store_src
