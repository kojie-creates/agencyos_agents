"""
SentinelOne Adapter — WQ-UNI-202
=================================
Governed artifact — do not modify without architectural review.

Pluggable sink adapter for SentinelOne log ingestion API.
Format: JSON (SentinelOne log ingestion API)
Credential: SENTINEL_ONE_API_TOKEN (env var name supplied to configure())
"""

from __future__ import annotations

import json
import logging
import os
import urllib.request
import urllib.error
from typing import Optional

from src.protocols.runtime.compliance.invariant.egress.exceptions import (
    EGRESS_REASON_AUTH_FAILURE,
    EGRESS_REASON_RATE_LIMITED,
    EGRESS_REASON_TIMEOUT,
    EGRESS_REASON_TRANSIENT_ERROR,
)
from src.protocols.runtime.compliance.invariant.egress.format_mapper import FormatMapper
from src.protocols.runtime.compliance.invariant.egress.sink_interface import (
    EgressEvent,
    EgressResult,
    OutputFormat,
    SinkInterface,
)

logger = logging.getLogger(__name__)


class SentinelOneAdapter:
    """
    SentinelOne log ingestion sink adapter.

    Format: JSON (SentinelOne log ingestion API)
    Endpoint: Management API — site-specific URL configured at setup
    Auth: Bearer token (API token)

    The adapter is backpressure-safe: push() returns EgressResult rather
    than raising on transient failures.

    Credentials: NEVER hardcoded. configure() accepts env var name.
    """

    def __init__(self) -> None:
        self._api_token_env: Optional[str] = None
        self._management_url: Optional[str] = None
        self._management_url_env: Optional[str] = None
        self._verify_ssl: bool = True

    @property
    def sink_name(self) -> str:
        return "sentinel_one"

    def configure(
        self,
        credential_refs: dict[str, str],
        management_url: Optional[str] = None,
        verify_ssl: bool = True,
    ) -> None:
        """
        Configure the SentinelOne adapter.

        credential_refs:
          - api_token: env var name containing the SentinelOne API token
          - management_url: env var name containing the management console URL
        management_url:
            Optional direct management URL override (takes precedence over env var)
        verify_ssl:
            Whether to verify TLS certificates (default True)
        """
        self._api_token_env = credential_refs.get("api_token")
        self._management_url_env = credential_refs.get("management_url")
        self._management_url = management_url
        self._verify_ssl = verify_ssl

    def supported_formats(self) -> tuple[OutputFormat, ...]:
        return (OutputFormat.JSON,)

    def _get_api_token(self) -> str:
        """Resolve the SentinelOne API token from the configured env var."""
        if not self._api_token_env:
            raise ValueError(
                "SentinelOne API token env var not configured. "
                "Call configure() with credential_refs first."
            )
        token = os.environ.get(self._api_token_env)
        if not token:
            raise EnvironmentError(
                f"Environment variable {self._api_token_env!r} is not set. "
                f"SENTINEL_ONE_API_TOKEN must be set."
            )
        return token

    def _get_management_url(self) -> str:
        """Resolve the SentinelOne management URL."""
        if self._management_url:
            return self._management_url
        if self._management_url_env:
            url = os.environ.get(self._management_url_env)
            if url:
                return url
        raise ValueError(
            "SentinelOne management URL not configured. "
            "Set SENTINEL_ONE_MGMT_URL env var or pass management_url to configure()."
        )

    def _build_sentinel_payload(self, event: EgressEvent) -> dict:
        """
        Build the SentinelOne log event payload.

        SentinelOne log ingestion accepts a JSON array of event objects.
        We emit one event per call.
        """
        json_event = FormatMapper.map(event, OutputFormat.JSON)
        return {
            "events": [json_event],
        }

    def push(self, event: EgressEvent) -> EgressResult:
        """
        Push one egress event to SentinelOne.

        Returns EgressResult. On transient failures, returns
        EgressResult(acknowledged=False, failure_reason='transient_error').
        """
        mgmt_url = self._get_management_url()
        api_token = self._get_api_token()

        # SentinelOne log ingestion: POST to /api/v1/logs/ingest
        ingest_url = f"{mgmt_url.rstrip('/')}/api/v1/logs/ingest"
        payload = self._build_sentinel_payload(event)
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

        headers = {
            "Authorization": f"Bearer {api_token}",
            "Content-Type": "application/json",
        }

        try:
            request = urllib.request.Request(
                ingest_url,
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
                        sink_response=response_body[:500] if response_body else "OK",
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
            logger.warning("SentinelOne unreachable: %s", url_err)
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
            logger.error("SentinelOne push failed unexpectedly: %s", exc)
            return EgressResult(
                acknowledged=False,
                sink_name=self.sink_name,
                failure_reason=EGRESS_REASON_TRANSIENT_ERROR,
                sink_response=str(exc)[:500],
            )

    def acknowledge(self, event_id: str) -> bool:
        """
        SentinelOne log ingestion API does not support event-level acknowledgement.

        Returns True (best-effort confirmation).
        """
        return True

    def retry(self, event: EgressEvent) -> EgressResult:
        """Retry a previously failed push. Same semantics as push()."""
        return self.push(event)
