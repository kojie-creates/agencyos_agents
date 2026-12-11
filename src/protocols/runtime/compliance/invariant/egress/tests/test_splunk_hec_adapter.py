"""
Tests: Splunk HEC Adapter — WQ-UNI-202
======================================
"""

import pytest
from unittest.mock import patch, MagicMock
from src.protocols.runtime.compliance.invariant.egress.adapters.splunk_hec import SplunkHECAdapter
from src.protocols.runtime.compliance.invariant.egress.sink_interface import (
    EgressEvent,
    OutputFormat,
)


@pytest.fixture
def sample_event():
    return EgressEvent(
        event_id="evt-hec-test",
        trace_id="trace-hec",
        timestamp="2026-04-16T00:00:00Z",
        event_type="ucl_control_violation",
        payload={"control_id": "UCL-001", "severity": "high"},
        entry_signature="sig123",
        public_key="pk456",
        prev_hash="ph789",
    )


class TestSplunkHECAdapter:
    def test_sink_name(self):
        adapter = SplunkHECAdapter()
        assert adapter.sink_name == "splunk_hec"

    def test_supported_formats(self):
        adapter = SplunkHECAdapter()
        assert adapter.supported_formats() == (OutputFormat.CEF,)

    def test_configure_sets_env_refs(self):
        adapter = SplunkHECAdapter()
        adapter.configure(
            credential_refs={"hec_token": "SPLUNK_HEC_TOKEN", "hec_url": "SPLUNK_HEC_URL"},
            verify_ssl=False,
        )
        assert adapter._hec_token_env == "SPLUNK_HEC_TOKEN"
        assert adapter._hec_url_env == "SPLUNK_HEC_URL"

    def test_push_raises_without_configure(self, sample_event):
        adapter = SplunkHECAdapter()
        # No configure() called — should raise ValueError
        with pytest.raises(ValueError, match="configure"):
            adapter.push(sample_event)

    def test_push_success_with_mock(self, sample_event):
        adapter = SplunkHECAdapter()
        adapter.configure(
            credential_refs={"hec_token": "SPLUNK_HEC_TOKEN", "hec_url": "SPLUNK_HEC_URL"},
        )
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.read.return_value = b'{"text":"Success"}'
        mock_response.__enter__ = MagicMock(return_value=mock_response)
        mock_response.__exit__ = MagicMock(return_value=False)

        with patch("urllib.request.urlopen", return_value=mock_response):
            with patch.dict("os.environ", {"SPLUNK_HEC_TOKEN": "test-token"}):
                result = adapter.push(sample_event)

        assert result.acknowledged is True
        assert result.sink_name == "splunk_hec"
        assert result.failure_reason is None

    def test_push_auth_failure(self, sample_event):
        import urllib.error
        adapter = SplunkHECAdapter()
        adapter.configure(
            credential_refs={"hec_token": "SPLUNK_HEC_TOKEN"},
        )

        with patch("urllib.request.urlopen") as mock_urlopen:
            mock_urlopen.side_effect = urllib.error.HTTPError(
                url="http://test",
                code=401,
                msg="Unauthorized",
                hdrs={},
                fp=None,
            )
            with patch.dict("os.environ", {"SPLUNK_HEC_TOKEN": "bad-token"}):
                result = adapter.push(sample_event)

        assert result.acknowledged is False
        assert result.failure_reason == "auth_failure"

    def test_push_timeout(self, sample_event):
        import urllib.error
        adapter = SplunkHECAdapter()
        adapter.configure(
            credential_refs={"hec_token": "SPLUNK_HEC_TOKEN"},
        )

        with patch("urllib.request.urlopen") as mock_urlopen:
            mock_urlopen.side_effect = urllib.error.URLError("connection refused")
            with patch.dict("os.environ", {"SPLUNK_HEC_TOKEN": "test-token"}):
                result = adapter.push(sample_event)

        assert result.acknowledged is False
        assert result.failure_reason == "timeout"

    def test_push_rate_limited(self, sample_event):
        import urllib.error
        adapter = SplunkHECAdapter()
        adapter.configure(
            credential_refs={"hec_token": "SPLUNK_HEC_TOKEN"},
        )

        with patch("urllib.request.urlopen") as mock_urlopen:
            mock_response = MagicMock()
            mock_response.status = 429
            mock_response.read.return_value = b'{"message":"Rate limited"}'
            mock_response.__enter__ = MagicMock(return_value=mock_response)
            mock_response.__exit__ = MagicMock(return_value=False)
            mock_urlopen.return_value = mock_response

            with patch.dict("os.environ", {"SPLUNK_HEC_TOKEN": "test-token"}):
                result = adapter.push(sample_event)

        assert result.acknowledged is False
        assert result.failure_reason == "rate_limited"

    def test_acknowledge_always_true(self):
        """Splunk HEC is fire-and-forget; acknowledge() always returns True."""
        adapter = SplunkHECAdapter()
        assert adapter.acknowledge("evt-123") is True

    def test_retry_calls_push(self, sample_event):
        adapter = SplunkHECAdapter()
        adapter.configure(
            credential_refs={"hec_token": "SPLUNK_HEC_TOKEN"},
        )
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.read.return_value = b'{"text":"OK"}'
        mock_response.__enter__ = MagicMock(return_value=mock_response)
        mock_response.__exit__ = MagicMock(return_value=False)

        with patch("urllib.request.urlopen", return_value=mock_response):
            with patch.dict("os.environ", {"SPLUNK_HEC_TOKEN": "test-token"}):
                result = adapter.retry(sample_event)

        assert result.acknowledged is True
