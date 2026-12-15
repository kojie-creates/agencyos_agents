from __future__ import annotations

import os
from pathlib import Path
from typing import Any

JSONDict = dict[str, Any]

_ENV_TRUE = {"1", "true", "yes", "on"}
_DELIVERY_MODES = {"none", "visible_path", "host_attachment", "download_link"}
_DELIVERY_PRECEDENCE = ["download_link", "host_attachment", "visible_path", "none"]


def _env_flag(name: str) -> bool:
    return str(os.getenv(name, "")).strip().lower() in _ENV_TRUE


def _env_text(name: str) -> str:
    return str(os.getenv(name, "")).strip()


def _detect_staging_root(runtime_root: Path) -> tuple[Path, str]:
    explicit = _env_text("INNERLIGHT_STAGING_ROOT")
    if explicit:
        path = Path(explicit).expanduser().resolve()
        return path, "environment_override"

    working_dir = runtime_root / "Working"
    if working_dir.exists() and working_dir.is_dir():
        return working_dir.resolve(), "workspace_directory"

    if runtime_root.exists() and os.access(runtime_root, os.W_OK):
        return runtime_root.resolve(), "runtime_root"

    sandbox_root = Path("/mnt/data")
    if sandbox_root.exists() and os.access(sandbox_root, os.W_OK):
        return sandbox_root.resolve(), "sandbox_filesystem"

    return runtime_root.resolve(), "runtime_root"


def _normalize_delivery_mode(value: str) -> str:
    mode = str(value or "").strip().lower()
    return mode if mode in _DELIVERY_MODES else "none"


def _choose_delivery_mode(*candidates: str) -> str:
    normalized = {_normalize_delivery_mode(item) for item in candidates if item}
    for mode in _DELIVERY_PRECEDENCE:
        if mode in normalized:
            return mode
    return "none"


def _visible_path_is_user_visible(
    *,
    runtime_root: Path,
    staging_root: Path,
    prior_probe: JSONDict,
) -> bool:
    """
    Honest visible-path gate.

    visible_path should only be promoted when the operator / host explicitly
    confirms that paths under the staging root are actually user-visible in
    the current environment.

    Supported signals:
    - INNERLIGHT_VISIBLE_PATH_IS_USER_VISIBLE=1
    - prior probe already confirmed visible_path
    """
    if _env_flag("INNERLIGHT_VISIBLE_PATH_IS_USER_VISIBLE"):
        return True

    prior_mode = _normalize_delivery_mode(prior_probe.get("delivery_mode", ""))
    if (
        prior_mode == "visible_path"
        and prior_probe.get("supports_user_visible_paths") is True
        and prior_probe.get("staged_artifact_access") is True
    ):
        return True

    return False


def _derive_delivery_mode(
    explicit_mode: str,
    *,
    runtime_root: Path,
    staging_root: Path,
    prior_probe: JSONDict,
) -> str:
    candidates: list[str] = []

    explicit = _normalize_delivery_mode(explicit_mode)
    if explicit != "none":
        candidates.append(explicit)

    prior_mode = _normalize_delivery_mode(prior_probe.get("delivery_mode", ""))
    if prior_mode != "none":
        candidates.append(prior_mode)

    if prior_probe.get("downloadable_artifact_handoff") is True:
        candidates.append("host_attachment")

    if _visible_path_is_user_visible(
        runtime_root=runtime_root,
        staging_root=staging_root,
        prior_probe=prior_probe,
    ):
        candidates.append("visible_path")

    return _choose_delivery_mode(*candidates)


def _delivery_capabilities_for_mode(delivery_mode: str) -> JSONDict:
    mode = _normalize_delivery_mode(delivery_mode)
    return {
        "delivery_mode": mode,
        "supports_user_visible_paths": mode
        in {
            "visible_path",
            "host_attachment",
            "download_link",
        },
        "downloadable_artifact_handoff": mode
        in {
            "host_attachment",
            "download_link",
        },
        "delivery_access_confirmed": mode != "none",
    }


def resolve_host_environment(
    runtime_root: str | Path,
    *,
    prior_probe: JSONDict | None = None,
) -> JSONDict:
    root = Path(runtime_root).resolve()
    prior_probe = dict(prior_probe or {})

    staging_root, staging_mode = _detect_staging_root(root)
    delivery_mode = _derive_delivery_mode(
        _env_text("INNERLIGHT_DELIVERY_MODE"),
        runtime_root=root,
        staging_root=staging_root,
        prior_probe=prior_probe,
    )
    delivery_capabilities = _delivery_capabilities_for_mode(delivery_mode)
    staged_artifact_access = bool(staging_root.exists())

    return {
        "staging_root": str(staging_root),
        "staging_mode": staging_mode,
        "staged_artifact_access": staged_artifact_access,
        **delivery_capabilities,
    }
