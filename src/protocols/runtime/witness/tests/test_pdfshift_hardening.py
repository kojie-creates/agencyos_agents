"""Tests for PDFShift HTML pre-flight validation — WQ-SEC-002 Unit 5."""

from __future__ import annotations

import pytest

from src.protocols.runtime.reporting.chrome._pdfshift import (
    _validate_html,
    _DANGEROUS_PATTERNS,
    HTMLValidationError,
)


class TestHTMLValidationRejectsDangerous:
    """Dangerous HTML patterns are rejected before PDF rendering."""

    def test_rejects_script_tag(self):
        with pytest.raises(HTMLValidationError):
            _validate_html("<script>alert('xss')</script>")

    def test_rejects_iframe_tag(self):
        with pytest.raises(HTMLValidationError):
            _validate_html("<iframe src='https://evil.com'></iframe>")

    def test_rejects_form_tag(self):
        with pytest.raises(HTMLValidationError):
            _validate_html("<form action='https://evil.com'><input name='pw'></form>")

    def test_rejects_javascript_protocol(self):
        with pytest.raises(HTMLValidationError):
            _validate_html("<a href='javascript:alert(1)'>click</a>")

    def test_rejects_inline_event_handler(self):
        with pytest.raises(HTMLValidationError):
            _validate_html("<img onerror='alert(1)' src='x'>")

    def test_rejects_external_link_tag(self):
        with pytest.raises(HTMLValidationError):
            _validate_html("<link rel='stylesheet' href='http://evil.com/style.css'>")

    def test_rejects_external_base_tag(self):
        with pytest.raises(HTMLValidationError):
            _validate_html("<base href='http://evil.com/'>")

    def test_rejects_object_tag(self):
        with pytest.raises(HTMLValidationError):
            _validate_html("<object data='https://evil.com/evil.swf'></object>")

    def test_rejects_embed_tag(self):
        with pytest.raises(HTMLValidationError):
            _validate_html("<embed src='https://evil.com/evil.swf'>")

    def test_rejects_import_tag(self):
        with pytest.raises(HTMLValidationError):
            _validate_html("<import href='https://evil.com/module.html'>")


class TestHTMLValidationAcceptsSafe:
    """Legitimate HTML passes validation."""

    def test_accepts_valid_html(self):
        _validate_html("<html><body><h1>Hello</h1><p>Test paragraph</p></body></html>")

    def test_accepts_inline_styles(self):
        _validate_html("<div style='color:red'>Colored text</div>")

    def test_accepts_local_link_stylesheet(self):
        _validate_html("<link rel='stylesheet' href='local.css'>")

    def test_accepts_relative_imports(self):
        _validate_html("<import href='./module.html'>")

    def test_accepts_standard_html_entities(self):
        _validate_html("<p>Hello &amp; welcome &lt;world&gt;</p>")

    def test_accepts_data_uris(self):
        _validate_html("<img src='data:image/png;base64,iVBORw0KGgo='>")


class TestDangerousPatternCoverage:
    """Verify all dangerous pattern regexes are present and functional."""

    @pytest.mark.parametrize("pattern", _DANGEROUS_PATTERNS)
    def test_pattern_is_compiled(self, pattern):
        assert hasattr(pattern, "search")
        assert hasattr(pattern, "match")

    def test_script_pattern_matches_variations(self):
        script_pattern = next(p for p in _DANGEROUS_PATTERNS if "script" in p.pattern.lower())
        assert script_pattern.search("<SCRIPT>alert(1)</SCRIPT>")
        assert script_pattern.search("<script type='text/js'>")
        assert script_pattern.search("<script\n>")

    def test_iframe_pattern_matches_variations(self):
        iframe_pattern = next(p for p in _DANGEROUS_PATTERNS if "iframe" in p.pattern.lower())
        assert iframe_pattern.search("<IFRAME src='x'>")
        assert iframe_pattern.search("<iframe\nsrc='y'>")

    def test_form_pattern_matches_variations(self):
        form_pattern = next(p for p in _DANGEROUS_PATTERNS if "form" in p.pattern.lower())
        assert form_pattern.search("<FORM action='x'>")
        assert form_pattern.search("<form>")

    def test_event_handler_pattern_matches_variations(self):
        handler_pattern = next(p for p in _DANGEROUS_PATTERNS if r"on\w+" in p.pattern.lower())
        assert handler_pattern.search("onerror='alert(1)'")
        assert handler_pattern.search("onload=doit()")
        assert handler_pattern.search("onclick  =  \"run()\"")