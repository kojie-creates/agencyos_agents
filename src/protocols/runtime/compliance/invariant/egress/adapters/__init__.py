"""
SIEM Egress Adapters — WQ-UNI-202
=================================
"""

from runtime.compliance.invariant.egress.adapters.splunk_hec import SplunkHECAdapter
from runtime.compliance.invariant.egress.adapters.datadog_logs import DatadogLogsAdapter
from runtime.compliance.invariant.egress.adapters.sentinel_one import SentinelOneAdapter
from runtime.compliance.invariant.egress.adapters.elastic import ElasticAdapter

__all__ = [
    "SplunkHECAdapter",
    "DatadogLogsAdapter",
    "SentinelOneAdapter",
    "ElasticAdapter",
]
