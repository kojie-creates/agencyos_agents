"""
Datadog Logs Adapter — WQ-UNI-202
=================================
Governed artifact — do not modify without architectural review.

Pluggable sink adapter for Datadog Logs API.
Format: JSON (Datadog log API)
Credential: DATADOG_API_KEY, DATADOG_SITE (env var names supplied to configure())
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


class DatadogLogsAdapter:
    """
    Datadog Logs sink adapter.

    Format: JSON (Datadog Log API — dd-agent style)
    Endpoint: HTTPS POST to https://http-intake.logs.datadoghq.com/v1/input
    Auth: API key in header (DD-API-KEY)

    The adapter is backpressure-safe: push() returns EgressResult rather
    than raising on transient failures.

    Credentials: NEVER hardcoded. configure() accepts env var names.
    """

    DEFAULT_INTAKE_URL = "https://http-intake.logs.datadoghq.com/v1/input"

    def __init__(self) -> None:
        self._api_key_env: Optional[str] = None
        self._site_env: Optional[str] = None
        self._service_name: str = "obexgate"
        self._dd_tags: Optional[str] = None
        self._verify_ssl: bool = True

    @property
    def sink_name(self) -> str:
        return "datadog_logs"

    def configure(
        self,
        credential_refs: dict[str, str],
        service_name: str = "obexgate",
        dd_tags: Optional[str] = None,
        verify_ssl: bool = True,
    ) -> None:
        """
        Configure the Datadog Logs adapter.

        credential_refs:
          - api_key: env var name containing the Datadog API key
          - site: env var name containing the Datadog site
            (e.g. datadoghq.com, datadoghq.eu, us3.datadoghq.com)
        service_name:
            Datadog service name for the logs (default: "obexgate")
        dd_tags:
            Comma-separated Datadog tags to attach to each log (optional)
        verify_ssl:
            Whether to verify TLS certificates (default True)
        """
        self._api_key_env = credential_refs.get("api_key")
        self._site_env = credential_refs.get("site")
        self._service_name = service_name
        self._dd_tags = dd_tags
        self._verify_ssl = verify_ssl

    def supported_formats(self) -> tuple[OutputFormat, ...]:
        return (OutputFormat.JSON,)

    def _get_api_key(self) -> str:
        """Resolve the Datadog API key from the configured env var."""
        if not self._api_key_env:
            raise ValueError(
                "Datadog API key env var not configured. "
                "Call configure() with credential_refs first."
            )
        api_key = os.environ.get(self._api_key_env)
        if not api_key:
            raise EnvironmentError(
                f"Environment variable {self._api_key_env!r} is not set. "
                f"DATADOG_API_KEY must be set to a valid API key."
            )
        return api_key

    def _get_intake_url(self) -> str:
        """Resolve the Datadog intake URL from the configured site."""
        if self._site_env:
            site = os.environ.get(self._site_env)
            if site:
                return f"https://http-intake.logs.{site}/v1/input"
        # Default: US1
        return self.DEFAULT_INTAKE_URL

    def _build_dd_payload(self, event: EgressEvent) -> dict:
        """
        Build the Datadog log event payload.

        Datadog log API accepts JSON with ddtags, service, host, and the log message.
        We embed the full EgressEvent as JSON in the message field.
        """
        json_event = FormatMapper.map(event, OutputFormat.JSON)
        tags = [f"event_type:{event.event_type}", f"trace_id:{event.trace_id}"]
        if self._dd_tags:
            tags.append(self._dd_tags)

        return {
            "message": json.dumps(json_event, ensure_ascii=False),
            "service": self._service_name,
            "host": "InnerLight",
            "ddtags": ",".join(tags),
            "event_id": event.event_id,
        }

    def push(self, event: EgressEvent) -> EgressResult:
        """
        Push one egress event to Datadog Logs.

        Returns EgressResult. On transient failures, returns
        EgressResult(acknowledged=False, failure_reason='transient_error').
        """
        intake_url = self._get_intake_url()
        api_key = self._get_api_key()

        payload = self._build_dd_payload(event)
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

        headers = {
            "DD-API-KEY": api_key,
            "Content-Type": "application/json",
        }

        try:
            request = urllib.request.Request(
                intake_url,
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
                elif status == 403 or status == 401:
                    return EgressResult(
                        acknowledged=False,
                        sink_name=self.sink_name,
                        failure_reason=EGRESS_REASON_AUTH_FAILURE,
                        sink_response=response_body[:500],
                    )
                elif status == 429:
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
            elif http_err.code == 429:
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
            logger.warning("Datadog Logs unreachable: %s", url_err)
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
            logger.error("Datadog Logs push failed unexpectedly: %s", exc)
            return EgressResult(
                acknowledged=False,
                sink_name=self.sink_name,
                failure_reason=EGRESS_REASON_TRANSIENT_ERROR,
                sink_response=str(exc)[:500],
            )

    def acknowledge(self, event_id: str) -> bool:
        """
        Datadog Logs API does not support event-level acknowledgement.

        Returns True (best-effort confirmation).
        """
        return True

    def retry(self, event: EgressEvent) -> EgressResult:
        """Retry a previously failed push. Same semantics as push()."""
        return self.push(event)
