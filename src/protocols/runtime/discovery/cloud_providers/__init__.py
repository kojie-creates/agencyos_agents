"""
Cloud provider scanner implementations for Shadow AI Agent Discovery.

Each cloud provider implements the CloudProvider ABC, providing concrete
scan() logic for discovering unregistered AI agents in that provider's
infrastructure.

Module layout:
    base.py      -- CloudProvider abstract base class
    aws.py       -- AWS implementation (v1)
    gcp.py       -- GCP implementation (deferred)
    azure.py     -- Azure implementation (deferred)
"""

from .base import CloudProvider
from .aws import AWSProvider
from .gcp import GCPProvider
from .azure import AzureProvider

__all__ = [
    "CloudProvider",
    "AWSProvider",
    "GCPProvider",
    "AzureProvider",
]
