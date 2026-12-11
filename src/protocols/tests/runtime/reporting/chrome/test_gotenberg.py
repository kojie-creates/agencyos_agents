"""Tests for Gotenberg render adapter."""

from unittest.mock import patch

import pytest
import requests

from src.protocols.runtime.reporting.chrome._context import PdfShiftConfig
from src.protocols.runtime.reporting.chrome._gotenberg import _PAPER_SIZES, _render_to_gotenberg


class TestPaperSizes:
    def test_letter(self):
        assert _PAPER_SIZES["Letter"] == (8.5, 11.0)

    def test_a4(self):
        assert _PAPER_SIZES["A4"] == (8.27, 11.69)

    def test_unknown_fallback(self):
        # Unknown format should not crash — dict.get() default
        config = PdfShiftConfig(format="UnknownSize")
        with patch("runtime.reporting.chrome._gotenberg.requests.post") as mock_post:
            mock_post.return_value.ok = True
            mock_post.return_value.content = b"%PDF-1.4 mock"
            pdf = _render_to_gotenberg("<html></html>", config)
            assert pdf == b"%PDF-1.4 mock"
            called_params = mock_post.call_args[1]["params"]
            assert called_params["paperWidth"] == "8.5"
            assert called_params["paperHeight"] == "11.0"


class TestRenderToGotenberg:
    def test_sends_multipart_form(self):
        with patch("runtime.reporting.chrome._gotenberg.requests.post") as mock_post:
            mock_post.return_value.ok = True
            mock_post.return_value.content = b"%PDF-1.4 mock pdf content"

            pdf = _render_to_gotenberg("<html><body>Test</body></html>")

            assert pdf == b"%PDF-1.4 mock pdf content"
            mock_post.assert_called_once()
            call_kwargs = mock_post.call_args[1]
            assert "files" in call_kwargs
            assert call_kwargs["files"]["files"][0] == "index.html"
            assert call_kwargs["files"]["files"][1] == b"<html><body>Test</body></html>"

    def test_passes_config_params(self):
        config = PdfShiftConfig(landscape=True, format="A4")
        with patch("runtime.reporting.chrome._gotenberg.requests.post") as mock_post:
            mock_post.return_value.ok = True
            mock_post.return_value.content = b"%PDF"

            _render_to_gotenberg("<html></html>", config)

            params = mock_post.call_args[1]["params"]
            assert params["landscape"] == "true"
            assert params["paperWidth"] == "8.27"
            assert params["paperHeight"] == "11.69"

    def test_raises_on_http_error(self):
        with patch("runtime.reporting.chrome._gotenberg.requests.post") as mock_post:
            mock_post.return_value.ok = False
            mock_post.return_value.status_code = 500
            mock_post.return_value.text = "Internal Server Error"
            mock_post.return_value.raise_for_status.side_effect = (
                requests.HTTPError("500 Error")
            )

            with pytest.raises(requests.HTTPError):
                _render_to_gotenberg("<html></html>")

    def test_custom_url_from_env(self, monkeypatch):
        monkeypatch.setenv("GOTENBERG_URL", "http://gotenberg:3000")
        with patch("runtime.reporting.chrome._gotenberg.requests.post") as mock_post:
            mock_post.return_value.ok = True
            mock_post.return_value.content = b"%PDF"

            _render_to_gotenberg("<html></html>")

            url = mock_post.call_args[0][0]
            assert url == "http://gotenberg:3000/forms/chromium/convert/html"

    def test_default_url(self):
        with patch("runtime.reporting.chrome._gotenberg.requests.post") as mock_post:
            mock_post.return_value.ok = True
            mock_post.return_value.content = b"%PDF"

            _render_to_gotenberg("<html></html>")

            url = mock_post.call_args[0][0]
            assert url == "http://localhost:3000/forms/chromium/convert/html"
