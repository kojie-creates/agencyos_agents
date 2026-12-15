"""Tests for SHA-256 hash computation."""

from __future__ import annotations

from src.protocols.runtime.reporting.chrome._hasher import compute_html_hash


class TestComputeHtmlHash:
    """SHA-256 is deterministic and sensitive to input changes."""

    def test_returns_hex_string(self):
        html = "<html><body>Hello</body></html>"
        result = compute_html_hash(html)
        assert isinstance(result, str)
        assert len(result) == 64  # SHA-256 hex is 64 chars
        all(c in "0123456789abcdef" for c in result)

    def test_deterministic(self):
        html = "<p>Same content</p>"
        assert compute_html_hash(html) == compute_html_hash(html)

    def test_different_input_different_hash(self):
        h1 = compute_html_hash("<p>Content A</p>")
        h2 = compute_html_hash("<p>Content B</p>")
        assert h1 != h2

    def test_empty_input(self):
        result = compute_html_hash("")
        assert len(result) == 64

    def test_unicode_content(self):
        html = "<p>Unicode: é à ü</p>"
        result = compute_html_hash(html)
        assert isinstance(result, str) and len(result) == 64

    def test_known_value(self):
        """Verify against a known SHA-256 hash for reproducibility."""
        html = "hello"
        # SHA-256 of "hello"
        expected = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
        assert compute_html_hash(html) == expected
