"""
Tests: Datadog Logs Adapter — WQ-UNI-202
=========================================
"""

import pytest
from unittest.mock import patch, MagicMock
from src.protocols.runtime.compliance.invariant.egress.adapters.datadog_logs import DatadogLogsAdapter
from src.protocols.runtime.compliance.invariant.egress.sink_interface import (
    EgressEvent,
    OutputFormat,
)


@pytest.fixture
def sample_event():
    return EgressEvent(
        event_id="evt-dd-test",
        trace_id="trace-dd",
        timestamp="2026-04-16T00:00:00Z",
        event_type="ucl_control_violation",
        payload={"control_id": "UCL-002", "severity": "medium"},
        entry_signature="sig",
        public_key="pk",
        prev_hash="ph",
    )


class TestDatadogLogsAdapter:
    def test_sink_name(self):
        adapter = DatadogLogsAdapter()
        assert adapter.sink_name == "datadog_logs"

    def test_supported_formats(self):
        adapter = DatadogLogsAdapter()
        assert adapter.supported_formats() == (OutputFormat.JSON,)

    def test_configure_sets_api_key_ref(self):
        adapter = DatadogLogsAdapter()
        adapter.configure(
            credential_refs={"api_key": "DATADOG_API_KEY", "site": "DATADOG_SITE"},
            service_name="obexgate-test",
        )
        assert adapter._api_key_env == "DATADOG_API_KEY"
        assert adapter._site_env == "DATADOG_SITE"
        assert adapter._service_name == "obexgate-test"

    def test_push_raises_without_configure(self, sample_event):
        adapter = DatadogLogsAdapter()
        with pytest.raises(ValueError, match="configure"):
            adapter.push(sample_event)

    def test_push_success_with_mock(self, sample_event):
        adapter = DatadogLogsAdapter()
        adapter.configure(
            credential_refs={"api_key": "DATADOG_API_KEY"},
        )
        mock_response = MagicMock()
        mock_response.status = 202
        mock_response.read.return_value = b"{\"status\":\"ok\"}"
        mock_response.__enter__ = MagicMock(return_value=mock_response)
        mock_response.__exit__ = MagicMock(return_value=False)

        with patch("urllib.request.urlopen", return_value=mock_response):
            with patch.dict("os.environ", {"DATADOG_API_KEY": "test-api-key"}):
                result = adapter.push(sample_event)

        assert result.acknowledged is True
        assert result.sink_name == "datadog_logs"
        assert result.failure_reason is None

    def test_push_auth_failure(self, sample_event):
        import urllib.error
        adapter = DatadogLogsAdapter()
        adapter.configure(credential_refs={"api_key": "DATADOG_API_KEY"})

        with patch("urllib.request.urlopen") as mock_urlopen:
            mock_urlopen.side_effect = urllib.error.HTTPError(
                url="http://test",
                code=403,
                msg="Forbidden",
                hdrs={},
                fp=None,
            )
            with patch.dict("os.environ", {"DATADOG_API_KEY": "bad-key"}):
                result = adapter.push(sample_event)

        assert result.acknowledged is False
        assert result.failure_reason == "auth_failure"

    def test_push_rate_limited(self, sample_event):
        import urllib.error
        adapter = DatadogLogsAdapter()
        adapter.configure(credential_refs={"api_key": "DATADOG_API_KEY"})

        with patch("urllib.request.urlopen") as mock_urlopen:
            mock_response = MagicMock()
            mock_response.status = 429
            mock_response.read.return_value = b""
            mock_response.__enter__ = MagicMock(return_value=mock_response)
            mock_response.__exit__ = MagicMock(return_value=False)
            mock_urlopen.return_value = mock_response

            with patch.dict("os.environ", {"DATADOG_API_KEY": "test-key"}):
                result = adapter.push(sample_event)

        assert result.acknowledged is False
        assert result.failure_reason == "rate_limited"

    def test_acknowledge_always_true(self):
        adapter = DatadogLogsAdapter()
        assert adapter.acknowledge("evt-123") is True

    def test_retry_calls_push(self, sample_event):
        adapter = DatadogLogsAdapter()
        adapter.configure(credential_refs={"api_key": "DATADOG_API_KEY"})
        mock_response = MagicMock()
        mock_response.status = 202
        mock_response.read.return_value = b"OK"
        mock_response.__enter__ = MagicMock(return_value=mock_response)
        mock_response.__exit__ = MagicMock(return_value=False)

        with patch("urllib.request.urlopen", return_value=mock_response):
            with patch.dict("os.environ", {"DATADOG_API_KEY": "test-key"}):
                result = adapter.retry(sample_event)

        assert result.acknowledged is True
