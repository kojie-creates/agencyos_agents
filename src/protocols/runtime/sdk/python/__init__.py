"""
runtime/sdk/python -- WQ-UNI-221

Python SDK for the OBEXGATE Public API (WQ-UNI-220).

Public surface:
    OBEXGATEClient          -- main client class
    models.*                -- typed request/response models
    errors.*                -- typed SDK error classes
    OBEXGATEClientConfig    -- client configuration
"""

from src.protocols.runtime.sdk.python.client import OBEXGATEClient, OBEXGATEClientConfig
from src.protocols.runtime.sdk.python import models, errors

__all__ = [
    "OBEXGATEClient",
    "OBEXGATEClientConfig",
    "models",
    "errors",
]
