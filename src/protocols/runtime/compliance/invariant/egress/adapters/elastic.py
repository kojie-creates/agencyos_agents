"""
Elasticsearch Adapter — WQ-UNI-202
===================================
Governed artifact — do not modify without architectural review.

Pluggable sink adapter for Elasticsearch / Elastic Cloud.
Format: JSON (Elasticsearch bulk API) or OCSF if configured
Credential: ELASTIC_API_KEY (env var name supplied to configure())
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


class ElasticAdapter:
    """
    Elasticsearch / Elastic Cloud sink adapter.

    Format: JSON (Elasticsearch bulk API)
    Endpoint: HTTPS POST to https://{host}:{port}/_bulk
    Auth: API key (Base64-encoded)

    The adapter is backpressure-safe: push() returns EgressResult rather
    than raising on transient failures.

    Credentials: NEVER hardcoded. configure() accepts env var name.

    The WQ-UNI-191 signature envelope is preserved verbatim in the document
    so receivers can verify the Ed25519 chain signature independently.
    """

    def __init__(self) -> None:
        self._api_key_env: Optional[str] = None
        self._host: Optional[str] = None
        self._host_env: Optional[str] = None
        self._port: int = 9243
        self._index: str = "obexgate-events"
        self._use_ocsf: bool = False
        self._verify_ssl: bool = True

    @property
    def sink_name(self) -> str:
        return "elastic"

    def configure(
        self,
        credential_refs: dict[str, str],
        host: Optional[str] = None,
        port: int = 9243,
        index: str = "obexgate-events",
        use_ocsf: bool = False,
        verify_ssl: bool = True,
    ) -> None:
        """
        Configure the Elastic adapter.

        credential_refs:
          - api_key: env var name containing the Elasticsearch API key
          - host: env var name containing the Elasticsearch host
        host:
            Optional direct host override
        port:
            Elasticsearch port (default 9243 for Elastic Cloud)
        index:
            Target index name (default "obexgate-events")
        use_ocsf:
            If True, emit OCSF format instead of generic JSON
        verify_ssl:
            Whether to verify TLS certificates (default True)
        """
        self._api_key_env = credential_refs.get("api_key")
        self._host_env = credential_refs.get("host")
        self._host = host
        self._port = port
        self._index = index
        self._use_ocsf = use_ocsf
        self._verify_ssl = verify_ssl

    def supported_formats(self) -> tuple[OutputFormat, ...]:
        if self._use_ocsf:
            return (OutputFormat.OCSF,)
        return (OutputFormat.JSON, OutputFormat.OCSF)

    def _get_api_key(self) -> str:
        """Resolve the Elasticsearch API key from the configured env var."""
        if not self._api_key_env:
            raise ValueError(
                "Elasticsearch API key env var not configured. "
                "Call configure() with credential_refs first."
            )
        api_key = os.environ.get(self._api_key_env)
        if not api_key:
            raise EnvironmentError(
                f"Environment variable {self._api_key_env!r} is not set. "
                f"ELASTIC_API_KEY must be set to a valid API key."
            )
        return api_key

    def _get_endpoint(self) -> str:
        """Build the Elasticsearch bulk API endpoint URL."""
        if self._host:
            host = self._host
        elif self._host_env:
            host = os.environ.get(self._host_env) or "localhost"
        else:
            host = "localhost"
        return f"https://{host}:{self._port}/_bulk"

    def _build_bulk_payload(self, event: EgressEvent) -> tuple[str, dict]:
        """
        Build the Elasticsearch bulk API payload.

        The bulk API uses NDJSON format: action line followed by document line.
        We return both as a string (the caller handles encoding).
        """
        target_format = OutputFormat.OCSF if self._use_ocsf else OutputFormat.JSON
        doc = FormatMapper.map(event, target_format)

        # Elasticsearch bulk action line
        action = json.dumps(
            {"index": {"_index": self._index}},
            ensure_ascii=False,
        )
        # Document line
        doc_line = json.dumps(doc, ensure_ascii=False)
        return f"{action}\n{doc_line}\n"

    def push(self, event: EgressEvent) -> EgressResult:
        """
        Push one egress event to Elasticsearch via bulk API.

        Returns EgressResult. On transient failures, returns
        EgressResult(acknowledged=False, failure_reason='transient_error').
        """
        bulk_url = self._get_endpoint()
        api_key = self._get_api_key()

        bulk_payload = self._build_bulk_payload(event)
        body = bulk_payload.encode("utf-8")

        headers = {
            "Authorization": f"ApiKey {api_key}",
            "Content-Type": "application/x-ndjson",
        }

        try:
            request = urllib.request.Request(
                bulk_url,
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
                    # Elasticsearch bulk API returns errors array — check for errors
                    try:
                        resp_data = json.loads(response_body)
                        if resp_data.get("errors") is True:
                            # Partial failure — at least one item had an error
                            error_items = [
                                item for item in resp_data.get("items", [])
                                if "error" in item.get("index", {})
                            ]
                            error_msg = json.dumps(error_items[:3])[:500]
                            return EgressResult(
                                acknowledged=False,
                                sink_name=self.sink_name,
                                failure_reason=EGRESS_REASON_TRANSIENT_ERROR,
                                sink_response=error_msg,
                            )
                    except json.JSONDecodeError:
                        pass  # non-JSON response — treat as success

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
            logger.warning("Elasticsearch unreachable: %s", url_err)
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
            logger.error("Elasticsearch push failed unexpectedly: %s", exc)
            return EgressResult(
                acknowledged=False,
                sink_name=self.sink_name,
                failure_reason=EGRESS_REASON_TRANSIENT_ERROR,
                sink_response=str(exc)[:500],
            )

    def acknowledge(self, event_id: str) -> bool:
        """
        Elasticsearch bulk API does not support per-event acknowledgement
        in the same request-response cycle.

        Returns True (best-effort confirmation via bulk API response).
        """
        return True

    def retry(self, event: EgressEvent) -> EgressResult:
        """Retry a previously failed push. Same semantics as push()."""
        return self.push(event)
