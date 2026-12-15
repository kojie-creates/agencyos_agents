"""
SIEM Egress Adapters — WQ-UNI-202
=================================
"""

from src.protocols.runtime.compliance.invariant.egress.adapters.splunk_hec import SplunkHECAdapter
from src.protocols.runtime.compliance.invariant.egress.adapters.datadog_logs import DatadogLogsAdapter
from src.protocols.runtime.compliance.invariant.egress.adapters.sentinel_one import SentinelOneAdapter
from src.protocols.runtime.compliance.invariant.egress.adapters.elastic import ElasticAdapter

__all__ = [
    "SplunkHECAdapter",
    "DatadogLogsAdapter",
    "SentinelOneAdapter",
    "ElasticAdapter",
]
