"""
Splunk HEC Adapter — WQ-UNI-202
================================
Governed artifact — do not modify without architectural review.

Pluggable sink adapter for Splunk HTTP Event Collector (HEC).
Format: CEF (Common Event Format)
Credential: SPLUNK_HEC_TOKEN (env var name supplied to configure())
"""

from __future__ import annotations

import json
import logging
import os
import time
from typing import Any, Optional

from src.protocols.runtime.compliance.invariant.egress.exceptions import (
    EGRESS_REASON_AUTH_FAILURE,
    EGRESS_REASON_RATE_LIMITED,
    EGRESS_REASON_TIMEOUT,
    EGRESS_REASON_TRANSIENT_ERROR,
    EGRESS_REASON_UNSUPPORTED_FORMAT,
)
from src.protocols.runtime.compliance.invariant.egress.format_mapper import FormatMapper
from src.protocols.runtime.compliance.invariant.egress.sink_interface import (
    EgressEvent,
    EgressResult,
    OutputFormat,
    SinkInterface,
)

logger = logging.getLogger(__name__)


class SplunkHECAdapter:
    """
    Splunk HEC sink adapter.

    Format: CEF (Common Event Format) — via Splunk HEC raw endpoint
    Endpoint: HTTPS POST to /services/collector/event
    Auth: Bearer token (HEC token)

    The adapter is backpressure-safe: push() returns EgressResult rather
    than raising on transient failures.

    Credentials: NEVER hardcoded. configure() accepts env var name for token.
    """

    def __init__(self) -> None:
        self._hec_token_env: Optional[str] = None
        self._hec_url: Optional[str] = None
        self._hec_url_env: Optional[str] = None
        self._verify_ssl: bool = True

    @property
    def sink_name(self) -> str:
        return "splunk_hec"

    def configure(
        self,
        credential_refs: dict[str, str],
        verify_ssl: bool = True,
    ) -> None:
        """
        Configure the Splunk HEC adapter.

        credential_refs:
          - hec_token: env var name containing the HEC bearer token
          - hec_url: env var name containing the full HEC URL
            (e.g. https://localhost:8088/services/collector/event)
        verify_ssl:
            Whether to verify TLS certificates (default True; set False for dev)
        """
        self._hec_token_env = credential_refs.get("hec_token")
        self._hec_url_env = credential_refs.get("hec_url")
        self._verify_ssl = verify_ssl

    def supported_formats(self) -> tuple[OutputFormat, ...]:
        return (OutputFormat.CEF,)

    def _get_hec_token(self) -> str:
        """Resolve the HEC token from the configured env var."""
        if not self._hec_token_env:
            raise ValueError(
                "Splunk HEC token env var not configured. "
                "Call configure() with credential_refs first."
            )
        token = os.environ.get(self._hec_token_env)
        if not token:
            raise EnvironmentError(
                f"Environment variable {self._hec_token_env!r} is not set. "
                f"SPLUNK_HEC_TOKEN must be set to a valid HEC token."
            )
        return token

    def _get_hec_url(self) -> str:
        """Resolve the HEC URL from the configured env var."""
        if self._hec_url_env:
            url = os.environ.get(self._hec_url_env)
            if url:
                return url
        # Default fallback
        return "https://localhost:8088/services/collector/event"

    def _build_hec_payload(self, event: EgressEvent) -> dict[str, Any]:
        """
        Build the Splunk HEC event payload.

        HEC accepts JSON with fields:
          - event: the event data (CEF-structured dict)
          - time: epoch timestamp (optional)
          - host: source host (optional)
          - source: source type (optional)
          - sourcetype: sourcetype (optional — we use "cef")
          - index: index name (optional)
          - meta: metadata (optional)
        """
        cef_event = FormatMapper.map(event, OutputFormat.CEF)
        # Splunk HEC wants "event" key to contain the CEF data
        return {
            "event": cef_event,
            "sourcetype": "cef",
            "source": "InnerLight:OBEXGATE",
            "host": "InnerLight",
        }

    def push(self, event: EgressEvent) -> EgressResult:
        """
        Push one egress event to Splunk HEC.

        Returns EgressResult. On transient failures (timeout, rate limit),
        returns EgressResult(acknowledged=False, failure_reason='transient_error').
        On auth failure, returns EgressResult(acknowledged=False, failure_reason='auth_failure').
        On unsupported format, returns EgressResult(acknowledged=False, failure_reason='unsupported_format').
        """
        import urllib.request
        import urllib.error

        hec_url = self._get_hec_url()
        hec_token = self._get_hec_token()

        payload = self._build_hec_payload(event)
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

        headers = {
            "Authorization": f"Bearer {hec_token}",
            "Content-Type": "application/json",
        }

        try:
            request = urllib.request.Request(
                hec_url,
                data=body,
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(
                request,
                timeout=10,
            ) as response:
                status = response.status
                response_body = response.read().decode("utf-8")

                if 200 <= status < 300:
                    return EgressResult(
                        acknowledged=True,
                        sink_name=self.sink_name,
                        delivery_timestamp=event.timestamp,
                        sink_response=response_body[:500],
                    )
                elif status == 401 or status == 403:
                    return EgressResult(
                        acknowledged=False,
                        sink_name=self.sink_name,
                        failure_reason=EGRESS_REASON_AUTH_FAILURE,
                        sink_response=response_body[:500],
                    )
                elif status == 429 or status == 503:
                    return EgressResult(
                        acknowledged=False,
                        sink_name=self.sink_name,
                        failure_reason=EGRESS_REASON_RATE_LIMITED,
                        sink_response=response_body[:500],
                    )
                else:
                    return EgressResult(
                        acknowledged=False,
                        sink_name=self.sink_name,
                        failure_reason=EGRESS_REASON_TRANSIENT_ERROR,
                        sink_response=response_body[:500],
                    )

        except urllib.error.HTTPError as http_err:
            if http_err.code in (401, 403):
                return EgressResult(
                    acknowledged=False,
                    sink_name=self.sink_name,
                    failure_reason=EGRESS_REASON_AUTH_FAILURE,
                    sink_response=str(http_err)[:500],
                )
            elif http_err.code in (429, 503):
                return EgressResult(
                    acknowledged=False,
                    sink_name=self.sink_name,
                    failure_reason=EGRESS_REASON_RATE_LIMITED,
                    sink_response=str(http_err)[:500],
                )
            else:
                return EgressResult(
                    acknowledged=False,
                    sink_name=self.sink_name,
                    failure_reason=EGRESS_REASON_TRANSIENT_ERROR,
                    sink_response=str(http_err)[:500],
                )
        except urllib.error.URLError as url_err:
            logger.warning("Splunk HEC unreachable: %s", url_err)
            return EgressResult(
                acknowledged=False,
                sink_name=self.sink_name,
                failure_reason=EGRESS_REASON_TIMEOUT,
                sink_response=str(url_err)[:500],
            )
        except TimeoutError:
            return EgressResult(
                acknowledged=False,
                sink_name=self.sink_name,
                failure_reason=EGRESS_REASON_TIMEOUT,
            )
        except Exception as exc:
            logger.error("Splunk HEC push failed unexpectedly: %s", exc)
            return EgressResult(
                acknowledged=False,
                sink_name=self.sink_name,
                failure_reason=EGRESS_REASON_TRANSIENT_ERROR,
                sink_response=str(exc)[:500],
            )

    def acknowledge(self, event_id: str) -> bool:
        """
        Splunk HEC does not support event-level acknowledgement.

        HEC is fire-and-forget with at-least-once delivery semantics.
        This method always returns True (best-effort confirmation).
        """
        return True

    def retry(self, event: EgressEvent) -> EgressResult:
        """Retry a previously failed push. Same semantics as push()."""
        return self.push(event)
