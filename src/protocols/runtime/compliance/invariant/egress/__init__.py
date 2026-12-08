"""
SIEM Egress — WQ-UNI-202
========================
Governed artifact — do not modify without architectural review.

Pluggable sink interface for SIEM egress (Splunk, Datadog, SentinelOne, Elastic).
Downstream of ImmutableEventLog; backpressure-safe; enforces WQ-UNI-194 PII discipline.
"""

from runtime.compliance.invariant.egress.sink_interface import (
    SinkInterface,
    EgressEvent,
    EgressResult,
    OutputFormat,
)
from runtime.compliance.invariant.egress.exceptions import (
    SIEMEgressUnconfirmedError,
)
from runtime.compliance.invariant.egress.egress_layer import EgressLayer
from runtime.compliance.invariant.egress.egress_filter import EgressFilter
from runtime.compliance.invariant.egress.format_mapper import FormatMapper

__all__ = [
    "SinkInterface",
    "EgressEvent",
    "EgressResult",
    "OutputFormat",
    "SIEMEgressUnconfirmedError",
    "EgressLayer",
    "EgressFilter",
    "FormatMapper",
]
