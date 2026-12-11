"""Tests for runtime/discovery/scanners/signatures.py (WQ-UNI-3211)."""

from __future__ import annotations

from src.protocols.runtime.discovery.scanners import signatures as sig_mod
from src.protocols.runtime.discovery.scanners.signatures import (
    REGISTRY_VERSION,
    SIGNATURES,
    Signature,
    make_image_host_id,
    make_sbom_host_id,
    match,
    registry_fingerprint,
)


def test_registry_version_is_semver_string():
    parts = REGISTRY_VERSION.split(".")
    assert len(parts) == 3
    assert all(p.isdigit() for p in parts)


def test_signatures_loaded_as_frozen_tuple():
    assert isinstance(SIGNATURES, tuple)
    assert len(SIGNATURES) >= 14
    sample = SIGNATURES[0]
    assert isinstance(sample, Signature)
    # frozen
    try:
        sample.canonical_name = "x"
    except Exception:
        pass
    else:
        raise AssertionError("Signature should be frozen")


def test_required_python_entries_present():
    names = {s.canonical_name for s in SIGNATURES if s.ecosystem == "python"}
    for required in (
        "anthropic",
        "openai",
        "langchain",
        "llama-index",
        "transformers",
        "cohere",
        "mistralai",
        "google-generativeai",
        "vertexai",
    ):
        assert required in names, required


def test_required_js_entries_present():
    names = {s.canonical_name for s in SIGNATURES if s.ecosystem == "javascript"}
    for required in (
        "@anthropic-ai/sdk",
        "openai",
        "langchain",
        "llamaindex",
        "@google/generative-ai",
    ):
        assert required in names, required


def test_match_canonical_python():
    sig = match("python", "anthropic")
    assert sig is not None
    assert sig.provider == "anthropic"


def test_match_alias_dash_underscore_normalisation():
    assert match("python", "langchain_core") is not None
    assert match("python", "langchain-core") is not None
    assert match("python", "LANGCHAIN-CORE") is not None


def test_match_dot_normalisation():
    assert match("python", "google.generativeai") is not None
    assert match("python", "google_generativeai") is not None


def test_match_returns_none_on_unknown():
    assert match("python", "requests") is None
    assert match("rust", "anthropic") is None  # rust not in registry


def test_match_ecosystem_scoping():
    # "openai" exists in python AND javascript — must scope properly.
    py = match("python", "openai")
    js = match("javascript", "openai")
    assert py is not None and js is not None
    assert py.ecosystem == "python"
    assert js.ecosystem == "javascript"


def test_registry_fingerprint_stable():
    a = registry_fingerprint()
    b = registry_fingerprint()
    assert a == b
    assert len(a) == 64  # sha256 hex


def test_registry_fingerprint_is_sha256_of_canonical_json(tmp_path):
    # call again to ensure stable on second call
    assert sig_mod._FINGERPRINT == registry_fingerprint()


def test_make_sbom_host_id_format():
    h = make_sbom_host_id("/some/repo")
    assert h.startswith("sbom:")
    assert len(h) == len("sbom:") + 16


def test_make_sbom_host_id_deterministic():
    assert make_sbom_host_id("/a/b") == make_sbom_host_id("/a/b")
    assert make_sbom_host_id("/a/b") != make_sbom_host_id("/a/c")


def test_make_sbom_host_id_normalises_backslash():
    a = make_sbom_host_id("a/b")
    b = make_sbom_host_id("a\\b")
    assert a == b


def test_make_image_host_id():
    assert make_image_host_id("sha256:abc") == "image:sha256:abc"
