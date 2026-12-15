"""
WQ-187 — Test Coverage: Runpack app_state.py Sync Verification

Confirms both runpack app_state.py files exist, match the source copy,
and that each runpack host_router.py imports from app_state.
"""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RUNPACKS = PROJECT_ROOT / "distributions" / "runpacks"
SOURCE_APP_STATE = PROJECT_ROOT / "runtime" / "router" / "app_state.py"


def test_claude_runpack_app_state_exists():
    target = RUNPACKS / "v1_claude_runpack" / "runtime" / "router" / "app_state.py"
    assert target.exists(), f"Missing: {target}"


def test_gpt_runpack_app_state_exists():
    target = RUNPACKS / "v1_gpt_runpack" / "runtime" / "router" / "app_state.py"
    assert target.exists(), f"Missing: {target}"


def test_claude_runpack_app_state_matches_source():
    target = RUNPACKS / "v1_claude_runpack" / "runtime" / "router" / "app_state.py"
    assert target.read_bytes() == SOURCE_APP_STATE.read_bytes(), (
        "v1_claude_runpack app_state.py diverges from source"
    )


def test_gpt_runpack_app_state_matches_source():
    target = RUNPACKS / "v1_gpt_runpack" / "runtime" / "router" / "app_state.py"
    assert target.read_bytes() == SOURCE_APP_STATE.read_bytes(), (
        "v1_gpt_runpack app_state.py diverges from source"
    )


def test_claude_host_router_imports_app_state():
    router = RUNPACKS / "v1_claude_runpack" / "runtime" / "router" / "host_router.py"
    text = router.read_text(encoding="utf-8")
    assert "from .app_state import" in text, (
        "v1_claude_runpack host_router.py missing 'from .app_state import' line"
    )


def test_gpt_host_router_imports_app_state():
    router = RUNPACKS / "v1_gpt_runpack" / "runtime" / "router" / "host_router.py"
    text = router.read_text(encoding="utf-8")
    assert "from .app_state import" in text, (
        "v1_gpt_runpack host_router.py missing 'from .app_state import' line"
    )
